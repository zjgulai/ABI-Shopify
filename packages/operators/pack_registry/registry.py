"""Three-layer PackRegistry: loads VerticalPack & BrandPack JSONs and enforces affiliation."""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import ValidationError


def _ensure_repo_root_on_path() -> Path:
    repo_root = Path(__file__).resolve().parents[3]
    text = str(repo_root)
    if text not in sys.path:
        sys.path.insert(0, text)
    return repo_root


_REPO_ROOT = _ensure_repo_root_on_path()

if __package__ and "." in __package__:
    from ..base import ContractViolationError
else:
    from base import ContractViolationError

from schemas.contracts.packs import BrandPack, BrandStoreSpec, VerticalPack  # noqa: E402

ENV_PACKS_DIR = "ABI_PACKS_DIR"


class PackAffiliationError(ContractViolationError):
    """Fail-closed error raised when tenant, brand, and store affiliation conflicts."""


def _default_packs_dir() -> Path:
    env_override = os.environ.get(ENV_PACKS_DIR, "").strip()
    if env_override:
        return Path(env_override).expanduser().resolve()
    return (_REPO_ROOT / "packs").resolve()


def _assert_no_symlink(path: Path, *, root: Path) -> None:
    """Reject symlinks anywhere under packs/ to prevent directory traversal."""
    current = path
    while True:
        if current.is_symlink():
            raise ContractViolationError(
                f"Symlink is forbidden inside packs directory: {current}"
            )
        if current == root or current.parent == current:
            break
        current = current.parent


def _load_json_object(path: Path, *, root: Path) -> dict[str, Any]:
    _assert_no_symlink(path, root=root)
    if not path.is_file():
        raise ContractViolationError(f"Expected JSON file not found: {path}")
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractViolationError(f"Failed to read pack JSON {path}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ContractViolationError(
            f"Pack JSON {path} must contain a JSON object, got {type(parsed).__name__}"
        )
    return parsed


def _require_non_blank(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PackAffiliationError(f"{field_name} must be a non-blank string")
    return value.strip()


class PackRegistry:
    """Read-only registry for Layer-2 VerticalPacks and Layer-3 BrandPacks."""

    def __init__(self, packs_dir: Path | str | None = None) -> None:
        resolved_dir = (
            Path(packs_dir).expanduser().resolve()
            if packs_dir is not None
            else _default_packs_dir()
        )
        if not resolved_dir.is_dir():
            raise ContractViolationError(f"Packs directory does not exist: {resolved_dir}")
        self._packs_dir = resolved_dir

        verticals_dir = resolved_dir / "verticals"
        brands_dir = resolved_dir / "brands"
        if not verticals_dir.is_dir():
            raise ContractViolationError(f"Missing verticals directory: {verticals_dir}")
        if not brands_dir.is_dir():
            raise ContractViolationError(f"Missing brands directory: {brands_dir}")
        _assert_no_symlink(verticals_dir, root=resolved_dir)
        _assert_no_symlink(brands_dir, root=resolved_dir)

        self._verticals: dict[str, VerticalPack] = {}
        self._brands: dict[str, BrandPack] = {}
        self._brand_aliases: dict[str, BrandPack] = {}
        self._brands_by_tenant: dict[str, BrandPack] = {}
        self._stores_by_id: dict[str, tuple[BrandPack, BrandStoreSpec]] = {}
        self._stores_by_slug: dict[str, tuple[BrandPack, BrandStoreSpec]] = {}
        self._domains_seen: set[str] = set()

        self._load_verticals(verticals_dir)
        self._load_brands(brands_dir)

    @property
    def packs_dir(self) -> Path:
        return self._packs_dir

    def _load_verticals(self, verticals_dir: Path) -> None:
        entries = sorted(verticals_dir.iterdir(), key=lambda p: p.name)
        for child in entries:
            if child.name.startswith("."):
                continue
            _assert_no_symlink(child, root=self._packs_dir)
            if not child.is_dir():
                continue
            json_path = child / "vertical.json"
            raw = _load_json_object(json_path, root=self._packs_dir)
            try:
                pack = VerticalPack.model_validate(raw)
            except ValidationError as exc:
                raise ContractViolationError(
                    f"Invalid VerticalPack contract in {json_path}: {exc}"
                ) from exc
            if pack.vertical_id != child.name:
                raise ContractViolationError(
                    f"Vertical directory '{child.name}' does not match vertical_id '{pack.vertical_id}'"
                )
            if pack.vertical_id in self._verticals:
                raise ContractViolationError(f"Duplicate vertical_id: {pack.vertical_id}")
            self._verticals[pack.vertical_id] = pack

        if not self._verticals:
            raise ContractViolationError(f"No VerticalPack JSON found in {verticals_dir}")

    def _load_brands(self, brands_dir: Path) -> None:
        entries = sorted(brands_dir.iterdir(), key=lambda p: p.name)
        for child in entries:
            if child.name.startswith("."):
                continue
            _assert_no_symlink(child, root=self._packs_dir)
            if not child.is_dir():
                continue
            json_path = child / "brand.json"
            raw = _load_json_object(json_path, root=self._packs_dir)
            try:
                pack = BrandPack.model_validate(raw)
            except ValidationError as exc:
                raise ContractViolationError(
                    f"Invalid BrandPack contract in {json_path}: {exc}"
                ) from exc
            if pack.brand_id != child.name:
                raise ContractViolationError(
                    f"Brand directory '{child.name}' does not match brand_id '{pack.brand_id}'"
                )
            if pack.vertical_id not in self._verticals:
                raise ContractViolationError(
                    f"BrandPack '{pack.brand_id}' references unknown vertical_id '{pack.vertical_id}'"
                )
            if pack.brand_id in self._brands or pack.brand_id in self._brand_aliases:
                raise ContractViolationError(f"Duplicate brand_id: {pack.brand_id}")
            if pack.tenant_id in self._brands_by_tenant:
                raise ContractViolationError(
                    f"Duplicate tenant_id '{pack.tenant_id}' across brand packs"
                )

            self._brands[pack.brand_id] = pack
            self._brand_aliases[pack.brand_id] = pack
            self._brands_by_tenant[pack.tenant_id] = pack

            for legacy_id in pack.legacy_brand_ids:
                if legacy_id in self._brand_aliases:
                    raise ContractViolationError(
                        f"Duplicate legacy_brand_id '{legacy_id}' in BrandPack '{pack.brand_id}'"
                    )
                self._brand_aliases[legacy_id] = pack

            for store in pack.stores:
                if store.store_id in self._stores_by_id:
                    raise ContractViolationError(
                        f"Duplicate store_id '{store.store_id}' across brand packs"
                    )
                slug_key = store.slug.lower()
                if slug_key in self._stores_by_slug:
                    raise ContractViolationError(
                        f"Duplicate store slug '{store.slug}' across brand packs"
                    )
                if store.myshopify_domain in self._domains_seen:
                    raise ContractViolationError(
                        f"Duplicate myshopify_domain '{store.myshopify_domain}' across brand packs"
                    )
                self._stores_by_id[store.store_id] = (pack, store)
                self._stores_by_slug[slug_key] = (pack, store)
                self._domains_seen.add(store.myshopify_domain)

        if not self._brands:
            raise ContractViolationError(f"No BrandPack JSON found in {brands_dir}")

    def list_vertical_packs(self) -> tuple[VerticalPack, ...]:
        """Return all registered VerticalPacks sorted by vertical_id."""
        return tuple(self._verticals[key] for key in sorted(self._verticals))

    def list_brand_packs(self) -> tuple[BrandPack, ...]:
        """Return all registered BrandPacks sorted by brand_id."""
        return tuple(self._brands[key] for key in sorted(self._brands))

    def get_vertical_pack(self, vertical_id: str) -> VerticalPack:
        """Return VerticalPack by exact vertical_id or raise KeyError."""
        cleaned = vertical_id.strip() if isinstance(vertical_id, str) else ""
        if cleaned not in self._verticals:
            raise KeyError(f"Unknown vertical_id: {vertical_id!r}")
        return self._verticals[cleaned]

    def find_brand_pack(self, brand_id: str | None) -> BrandPack | None:
        """Return BrandPack by canonical brand_id or legacy_brand_ids, else None."""
        if not isinstance(brand_id, str):
            return None
        cleaned = brand_id.strip()
        if not cleaned:
            return None
        return self._brand_aliases.get(cleaned)

    def get_brand_pack(self, brand_id: str) -> BrandPack:
        """Return BrandPack by brand_id or legacy_brand_ids, or raise KeyError."""
        found = self.find_brand_pack(brand_id)
        if found is None:
            raise KeyError(f"Unknown brand_id: {brand_id!r}")
        return found

    def get_vertical_for_brand(self, brand_id: str) -> VerticalPack:
        """Return the VerticalPack bound to the given brand_id."""
        brand = self.get_brand_pack(brand_id)
        return self._verticals[brand.vertical_id]

    def get_brand_by_tenant(self, tenant_id: str) -> BrandPack | None:
        """Return BrandPack owning tenant_id, else None."""
        if not isinstance(tenant_id, str):
            return None
        cleaned = tenant_id.strip()
        if not cleaned:
            return None
        return self._brands_by_tenant.get(cleaned)

    def normalize_store_slug(self, tenant_id: str, store_id: str) -> str:
        """Normalize a brand's store slug ONLY when paired with that brand's tenant_id."""
        cleaned_tenant = tenant_id.strip() if isinstance(tenant_id, str) else ""
        cleaned_store = store_id.strip() if isinstance(store_id, str) else ""
        if not cleaned_tenant or not cleaned_store:
            return cleaned_store
        brand = self._brands_by_tenant.get(cleaned_tenant)
        if brand is None:
            return cleaned_store
        lowered = cleaned_store.lower()
        for store in brand.stores:
            if store.store_id == cleaned_store or store.slug.lower() == lowered:
                return store.store_id
        return cleaned_store

    def resolve_by_tenant_store(
        self,
        tenant_id: str,
        store_id: str,
    ) -> tuple[BrandPack, VerticalPack, BrandStoreSpec] | None:
        """Resolve (BrandPack, VerticalPack, BrandStoreSpec) when tenant_id & store_id match."""
        cleaned_tenant = tenant_id.strip() if isinstance(tenant_id, str) else ""
        cleaned_store = store_id.strip() if isinstance(store_id, str) else ""
        if not cleaned_tenant or not cleaned_store:
            return None
        brand = self._brands_by_tenant.get(cleaned_tenant)
        if brand is None:
            return None
        normalized_store = self.normalize_store_slug(cleaned_tenant, cleaned_store)
        store_spec = brand.store_by_id(normalized_store)
        if store_spec is None:
            return None
        return (brand, self._verticals[brand.vertical_id], store_spec)

    def validate_affiliation(
        self,
        tenant_id: str,
        store_id: str,
        brand_id: str | None = None,
        *,
        strict_brand_header: bool = False,
    ) -> tuple[BrandPack | None, VerticalPack | None, BrandStoreSpec | None]:
        """Fail-closed brand/tenant/store affiliation validator.

        - Any cross-brand or cross-tenant mixing raises PackAffiliationError.
        - Explicit brand_id (with strict_brand_header=True) requires registered brand,
          exact owning tenant_id, and exact store belonging to that brand.
        - Without brand_id:
          * Unregistered tenant paired with a non-canonical store identifier (e.g. a slug
            from another tenant's legacy test fixture) returns (None, None, None).
          * Registered tenant paired with an unregistered unknown store_id returns
            (None, None, None) so downstream handlers return 404/empty as expected.
          * Any canonical store_id belonging to brand B paired with tenant A (or a registered
            tenant A paired with brand B's store slug) raises PackAffiliationError.
        """
        t = _require_non_blank(tenant_id, "tenant_id")
        s_raw = _require_non_blank(store_id, "store_id")
        b: str | None = None
        if brand_id is not None:
            b = _require_non_blank(brand_id, "brand_id")

        s = self.normalize_store_slug(t, s_raw)
        brand_by_tenant = self._brands_by_tenant.get(t)
        store_owner_by_id = self._stores_by_id.get(s)
        store_owner_by_slug = self._stores_by_slug.get(s.lower())

        if b is not None:
            brand_by_header = self.find_brand_pack(b)
            if brand_by_header is None:
                if strict_brand_header or brand_by_tenant is not None or store_owner_by_id is not None:
                    raise PackAffiliationError(
                        f"Unknown brand_id '{b}' for tenant '{t}' and store '{s_raw}'"
                    )
                return (None, None, None)

            if t != brand_by_header.tenant_id:
                raise PackAffiliationError(
                    f"Cross-brand affiliation violation: brand '{brand_by_header.brand_id}' "
                    f"requires tenant '{brand_by_header.tenant_id}', got '{t}'"
                )
            store_spec = brand_by_header.store_by_id(s)
            if store_spec is None:
                raise PackAffiliationError(
                    f"Cross-brand affiliation violation: store '{s_raw}' does not belong "
                    f"to brand '{brand_by_header.brand_id}'"
                )
            return (brand_by_header, self._verticals[brand_by_header.vertical_id], store_spec)

        # No explicit brand_id header:
        # 1) Canonical store_id owned by a registered brand MUST match that brand's tenant.
        if store_owner_by_id is not None:
            owner_brand, store_spec = store_owner_by_id
            if owner_brand.tenant_id != t:
                raise PackAffiliationError(
                    f"Cross-tenant store violation: store '{s}' belongs to tenant "
                    f"'{owner_brand.tenant_id}', not '{t}'"
                )
            return (owner_brand, self._verticals[owner_brand.vertical_id], store_spec)

        # 2) Registered tenant passing another registered brand's store slug is cross-brand mixing.
        if brand_by_tenant is not None and store_owner_by_slug is not None:
            slug_owner, _ = store_owner_by_slug
            if slug_owner.tenant_id != t:
                raise PackAffiliationError(
                    f"Cross-brand store slug violation: slug '{s_raw}' belongs to brand "
                    f"'{slug_owner.brand_id}', not tenant '{t}'"
                )

        # 3) Unregistered tenant with raw slug, or registered tenant with unknown store_id:
        #    allow downstream route handlers to return empty/404 for Wave 4 compatibility.
        return (None, None, None)


@lru_cache(maxsize=8)
def _cached_pack_registry(resolved_path: str) -> PackRegistry:
    return PackRegistry(packs_dir=Path(resolved_path))


def get_default_pack_registry(packs_dir: Path | str | None = None) -> PackRegistry:
    """Return cached PackRegistry for packs_dir (or default repo/env packs directory)."""
    target = (
        Path(packs_dir).expanduser().resolve()
        if packs_dir is not None
        else _default_packs_dir()
    )
    return _cached_pack_registry(str(target))


def clear_pack_registry_cache() -> None:
    """Clear cached PackRegistry instances (useful in tests)."""
    _cached_pack_registry.cache_clear()


__all__ = [
    "ENV_PACKS_DIR",
    "PackAffiliationError",
    "PackRegistry",
    "clear_pack_registry_cache",
    "get_default_pack_registry",
]
