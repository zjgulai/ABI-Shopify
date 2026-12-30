"""精修与数据清洗算子引擎：分面统计、双轨聚类、可逆配方与离线母婴类目对齐。"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
else:
    from base import ContractViolationError, validate_operator_input

_NON_ALNUM_RE = re.compile(r"[^0-9a-zA-Z]+")
_UNIT_VALUE_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*(fl\.?\s*oz|mm|cm|in(?:ch(?:es)?)?|ml|oz|g)\s*$",
    re.IGNORECASE,
)

# 精确换算系数（统一基准：长度->mm，体积->ml，质量->g）
_LENGTH_TO_MM: dict[str, Decimal] = {
    "mm": Decimal("1"),
    "cm": Decimal("10"),
    "in": Decimal("25.4"),
    "inch": Decimal("25.4"),
    "inches": Decimal("25.4"),
}
_VOLUME_TO_ML: dict[str, Decimal] = {
    "ml": Decimal("1"),
    "floz": Decimal("29.5735"),
    "oz": Decimal("29.5735"),
}
_MASS_TO_G: dict[str, Decimal] = {
    "g": Decimal("1"),
    "oz": Decimal("28.3495"),
}


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def _ascii_fold_casefold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold()


def fingerprint_key(text: str) -> str:
    """OpenRefine 标准 Key Collision Fingerprint。"""
    folded = _ascii_fold_casefold(text)
    cleaned = _NON_ALNUM_RE.sub(" ", folded).strip()
    if not cleaned:
        return ""
    tokens = sorted(set(cleaned.split()))
    return " ".join(tokens)


def ngram_fingerprint_key(text: str, n: int = 2) -> str:
    """OpenRefine 标准字符 N-gram Fingerprint。"""
    if n < 1:
        raise ContractViolationError("ngram size n must be >= 1")
    folded = _ascii_fold_casefold(text)
    compact = _NON_ALNUM_RE.sub("", folded)
    if not compact:
        return ""
    if len(compact) < n:
        return compact
    grams = {compact[idx : idx + n] for idx in range(len(compact) - n + 1)}
    return "".join(sorted(grams))


def levenshtein_distance(left: str, right: str) -> int:
    """确定性纯 Python Levenshtein 编辑距离（O(min(m, n)) 空间）。"""
    if left == right:
        return 0
    if len(left) < len(right):
        left, right = right, left
    if not right:
        return len(left)
    prev = list(range(len(right) + 1))
    for i, ch_l in enumerate(left, start=1):
        curr = [i] + [0] * len(right)
        for j, ch_r in enumerate(right, start=1):
            cost = 0 if ch_l == ch_r else 1
            curr[j] = min(
                prev[j] + 1,
                curr[j - 1] + 1,
                prev[j - 1] + cost,
            )
        prev = curr
    return prev[-1]


def _canonical_facet_key(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _canonical_identity_key(value: Any) -> str:
    """区分 bool/int/str 类型的严格去重键。"""
    if value is None:
        return "null:"
    if isinstance(value, bool):
        return f"bool:{value}"
    if isinstance(value, (int, float, Decimal)):
        return f"num:{Decimal(str(value))}"
    if isinstance(value, str):
        return f"str:{value}"
    return "json:" + json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _is_null_or_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


# ---------------------------------------------------------------------------
# 1) Multi-field Facet Summary
# ---------------------------------------------------------------------------


class FacetSummaryRequest(_StrictModel):
    rows: list[dict[str, Any]]
    fields: tuple[str, ...] = Field(min_length=1)

    @field_validator("fields")
    @classmethod
    def _validate_fields(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned: list[str] = []
        for field_name in value:
            stripped = field_name.strip()
            if not stripped:
                raise ValueError("fields entries must not be blank")
            if stripped not in cleaned:
                cleaned.append(stripped)
        return tuple(cleaned)


class FieldFacetStats(_StrictModel):
    total_rows: int
    non_null_count: int
    null_or_blank_count: int
    unique_count: int
    value_counts: dict[str, int]


class FacetSummaryOutput(_StrictModel):
    row_count: int
    facets: dict[str, FieldFacetStats]


def facet_summary(raw_request: FacetSummaryRequest | dict[str, Any]) -> FacetSummaryOutput:
    """精确多字段分面频率、空值/空白数与唯一值统计。"""
    req = validate_operator_input(FacetSummaryRequest, raw_request)
    facets: dict[str, FieldFacetStats] = {}
    total_rows = len(req.rows)

    for field_name in req.fields:
        null_or_blank = 0
        typed_counts: Counter[str] = Counter()
        display_by_typed: dict[str, str] = {}
        display_counts: Counter[str] = Counter()

        for row in req.rows:
            if field_name not in row or _is_null_or_blank(row[field_name]):
                null_or_blank += 1
                continue
            val = row[field_name]
            tkey = _canonical_identity_key(val)
            dkey = _canonical_facet_key(val)
            typed_counts[tkey] += 1
            display_by_typed[tkey] = dkey
            display_counts[dkey] += 1

        ordered = dict(sorted(display_counts.items(), key=lambda item: (-item[1], item[0])))
        facets[field_name] = FieldFacetStats(
            total_rows=total_rows,
            non_null_count=total_rows - null_or_blank,
            null_or_blank_count=null_or_blank,
            unique_count=len(typed_counts),
            value_counts=ordered,
        )

    return FacetSummaryOutput(row_count=total_rows, facets=facets)


# ---------------------------------------------------------------------------
# 2) Dual-Track Clustering
# ---------------------------------------------------------------------------


class ClusterValuesRequest(_StrictModel):
    values: list[str] = Field(min_length=1)
    method: Literal["fingerprint", "ngram_fingerprint", "nearest_neighbor"] = "fingerprint"
    ngram_size: int = Field(default=2, ge=1, le=5)
    radius: int = Field(default=2, ge=0, le=10)


class ValueCluster(_StrictModel):
    cluster_key: str
    canonical_value: str
    total_count: int
    members: dict[str, int]
    method: Literal["fingerprint", "ngram_fingerprint", "nearest_neighbor"]


class ClusterValuesOutput(_StrictModel):
    method: Literal["fingerprint", "ngram_fingerprint", "nearest_neighbor"]
    total_values: int
    total_unique_values: int
    singleton_count: int
    clusters: list[ValueCluster]


def cluster_values(raw_request: ClusterValuesRequest | dict[str, Any]) -> ClusterValuesOutput:
    """双轨值聚类：Key Collision (fingerprint / ngram_fingerprint) 与 Nearest Neighbor (Levenshtein)。"""
    req = validate_operator_input(ClusterValuesRequest, raw_request)
    counts: Counter[str] = Counter(req.values)
    unique_values = sorted(counts.keys(), key=lambda val: (-counts[val], val))

    raw_groups: dict[str, list[str]] = {}
    if req.method == "fingerprint":
        for val in unique_values:
            key = fingerprint_key(val)
            raw_groups.setdefault(key or f"__empty__:{val}", []).append(val)
    elif req.method == "ngram_fingerprint":
        for val in unique_values:
            key = ngram_fingerprint_key(val, n=req.ngram_size)
            raw_groups.setdefault(key or f"__empty__:{val}", []).append(val)
    else:
        # 顺序无关 Union-Find 单链连通分量聚类
        normalized = {val: _NON_ALNUM_RE.sub(" ", _ascii_fold_casefold(val)).strip() for val in unique_values}
        parent = {val: val for val in unique_values}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                if (counts[ra], ra) >= (counts[rb], rb):
                    parent[rb] = ra
                else:
                    parent[ra] = rb

        for idx, val_a in enumerate(unique_values):
            norm_a = normalized[val_a]
            for val_b in unique_values[idx + 1 :]:
                norm_b = normalized[val_b]
                if abs(len(norm_a) - len(norm_b)) > req.radius:
                    continue
                if levenshtein_distance(norm_a, norm_b) <= req.radius:
                    union(val_a, val_b)

        for val in unique_values:
            root = find(val)
            raw_groups.setdefault(normalized[root] or root, []).append(val)

    clusters: list[ValueCluster] = []
    singleton_count = 0
    for key, members in raw_groups.items():
        if len(members) < 2:
            singleton_count += 1
            continue
        ordered_members = sorted(members, key=lambda val: (-counts[val], val))
        member_map = {val: counts[val] for val in ordered_members}
        clusters.append(
            ValueCluster(
                cluster_key=key,
                canonical_value=ordered_members[0],
                total_count=sum(member_map.values()),
                members=member_map,
                method=req.method,
            )
        )

    clusters.sort(key=lambda item: (-item.total_count, item.canonical_value, item.cluster_key))
    return ClusterValuesOutput(
        method=req.method,
        total_values=len(req.values),
        total_unique_values=len(unique_values),
        singleton_count=singleton_count,
        clusters=clusters,
    )


# ---------------------------------------------------------------------------
# 3) Reversible CleaningRecipe
# ---------------------------------------------------------------------------


class TrimWhitespaceOp(_StrictModel):
    op: Literal["trim_whitespace"]
    fields: tuple[str, ...] = Field(min_length=1)
    collapse_internal: bool = False


class MapValuesOp(_StrictModel):
    op: Literal["map_values"]
    field: str = Field(min_length=1)
    mapping: dict[str, Any] = Field(min_length=1)
    case_insensitive: bool = False


class NormalizeUnitOp(_StrictModel):
    op: Literal["normalize_unit"]
    field: str = Field(min_length=1)
    target_unit: Literal["mm", "cm", "in", "ml", "g", "oz"]
    precision: int = Field(default=2, ge=0, le=6)


class DeduplicateRecordsOp(_StrictModel):
    op: Literal["deduplicate_records"]
    key_fields: tuple[str, ...] = Field(min_length=1)
    keep: Literal["first", "last"] = "first"


RecipeOperation = Annotated[
    TrimWhitespaceOp | MapValuesOp | NormalizeUnitOp | DeduplicateRecordsOp,
    Field(discriminator="op"),
]


class CleaningRecipe(_StrictModel):
    recipe_id: str = Field(min_length=1)
    version: str = Field(default="1.0", min_length=1)
    operations: tuple[RecipeOperation, ...] = Field(min_length=1)


class RecipeExecutionBundle(_StrictModel):
    recipe_id: str
    recipe_json: str
    before_snapshot_json: str
    before_sha256: str
    after_rows: list[dict[str, Any]]
    after_snapshot_json: str
    after_sha256: str
    operations_applied: int
    rows_before: int
    rows_after: int
    removed_duplicate_count: int
    changed_cell_count: int


def _snapshot_json_and_sha256(rows: list[dict[str, Any]]) -> tuple[str, str]:
    try:
        serialized = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ContractViolationError(f"Rows must be JSON-serializable: {exc}") from exc
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return serialized, digest


def _format_decimal(value: Decimal, precision: int) -> str:
    quant = Decimal("1") if precision == 0 else Decimal("1." + "0" * precision)
    rounded = value.quantize(quant, rounding=ROUND_HALF_UP)
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _convert_unit_string(raw: str, target_unit: str, precision: int) -> str:
    match = _UNIT_VALUE_RE.match(raw)
    if not match:
        return raw
    try:
        magnitude = Decimal(match.group(1))
    except InvalidOperation:
        return raw
    unit_token = re.sub(r"[\s.]+", "", match.group(2).casefold())

    if target_unit in _LENGTH_TO_MM:
        if unit_token not in _LENGTH_TO_MM:
            return raw
        converted = magnitude * _LENGTH_TO_MM[unit_token] / _LENGTH_TO_MM[target_unit]
    elif target_unit == "ml":
        if unit_token not in _VOLUME_TO_ML:
            return raw
        converted = magnitude * _VOLUME_TO_ML[unit_token]
    elif target_unit == "g":
        if unit_token not in _MASS_TO_G:
            return raw
        converted = magnitude * _MASS_TO_G[unit_token]
    elif target_unit == "oz":
        if unit_token in _MASS_TO_G:
            converted = magnitude * _MASS_TO_G[unit_token] / _MASS_TO_G["oz"]
        elif unit_token in _VOLUME_TO_ML:
            converted = magnitude * _VOLUME_TO_ML[unit_token] / _VOLUME_TO_ML["oz"]
        else:
            return raw
    else:
        return raw

    return f"{_format_decimal(converted, precision)} {target_unit}"


def apply_recipe(
    rows: list[dict[str, Any]],
    raw_recipe: CleaningRecipe | dict[str, Any],
) -> RecipeExecutionBundle:
    """应用 JSON 可序列化 CleaningRecipe 并生成含 SHA-256 校验和的完整可逆快照。"""
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ContractViolationError("rows must be a list of dicts")
    recipe = validate_operator_input(CleaningRecipe, raw_recipe)

    before_json, before_sha = _snapshot_json_and_sha256(rows)
    working: list[dict[str, Any]] = json.loads(before_json)
    changed_cells = 0
    removed_duplicates = 0

    for op in recipe.operations:
        if isinstance(op, TrimWhitespaceOp):
            for row in working:
                for field_name in op.fields:
                    if field_name in row and isinstance(row[field_name], str):
                        updated = row[field_name].strip()
                        if op.collapse_internal:
                            updated = re.sub(r"\s+", " ", updated)
                        if updated != row[field_name]:
                            row[field_name] = updated
                            changed_cells += 1
        elif isinstance(op, MapValuesOp):
            lookup = (
                {k.casefold(): v for k, v in op.mapping.items()}
                if op.case_insensitive
                else op.mapping
            )
            for row in working:
                if op.field in row and isinstance(row[op.field], str):
                    key = row[op.field].casefold() if op.case_insensitive else row[op.field]
                    if key in lookup:
                        new_val = lookup[key]
                        if new_val != row[op.field]:
                            row[op.field] = new_val
                            changed_cells += 1
        elif isinstance(op, NormalizeUnitOp):
            for row in working:
                if op.field in row and isinstance(row[op.field], str):
                    updated = _convert_unit_string(row[op.field], op.target_unit, op.precision)
                    if updated != row[op.field]:
                        row[op.field] = updated
                        changed_cells += 1
        elif isinstance(op, DeduplicateRecordsOp):
            if op.keep == "first":
                seen: set[tuple[str, ...]] = set()
                deduped: list[dict[str, Any]] = []
                for row in working:
                    key = tuple(_canonical_identity_key(row.get(f)) for f in op.key_fields)
                    if key in seen:
                        removed_duplicates += 1
                        continue
                    seen.add(key)
                    deduped.append(row)
                working = deduped
            else:
                seen_rev: set[tuple[str, ...]] = set()
                deduped_rev: list[dict[str, Any]] = []
                for row in reversed(working):
                    key = tuple(_canonical_identity_key(row.get(f)) for f in op.key_fields)
                    if key in seen_rev:
                        removed_duplicates += 1
                        continue
                    seen_rev.add(key)
                    deduped_rev.append(row)
                working = list(reversed(deduped_rev))

    after_json, after_sha = _snapshot_json_and_sha256(working)
    recipe_json = recipe.model_dump_json()

    return RecipeExecutionBundle(
        recipe_id=recipe.recipe_id,
        recipe_json=recipe_json,
        before_snapshot_json=before_json,
        before_sha256=before_sha,
        after_rows=working,
        after_snapshot_json=after_json,
        after_sha256=after_sha,
        operations_applied=len(recipe.operations),
        rows_before=len(rows),
        rows_after=len(working),
        removed_duplicate_count=removed_duplicates,
        changed_cell_count=changed_cells,
    )


def revert_recipe(bundle: RecipeExecutionBundle | dict[str, Any] | str) -> list[dict[str, Any]]:
    """校验 SHA-256 完整性后零误差逐字节还原清洗前记录。"""
    if isinstance(bundle, str):
        try:
            parsed = RecipeExecutionBundle.model_validate_json(bundle)
        except Exception as exc:
            raise ContractViolationError(f"Invalid RecipeExecutionBundle JSON: {exc}") from exc
    else:
        parsed = validate_operator_input(RecipeExecutionBundle, bundle)

    actual_sha = hashlib.sha256(parsed.before_snapshot_json.encode("utf-8")).hexdigest()
    if actual_sha != parsed.before_sha256:
        raise ContractViolationError(
            f"Before-snapshot SHA-256 mismatch: expected {parsed.before_sha256}, got {actual_sha}"
        )
    restored = json.loads(parsed.before_snapshot_json)
    if not isinstance(restored, list) or not all(isinstance(row, dict) for row in restored):
        raise ContractViolationError("Restored snapshot is not a list of dicts")
    return restored


# ---------------------------------------------------------------------------
# 4) Offline Mom/Baby Taxonomy Reconciliation
# ---------------------------------------------------------------------------


class TaxonomyEntry(_StrictModel):
    taxonomy_key: str
    shopify_taxonomy_id: str
    shopify_taxonomy_path: str
    google_product_category_id: str
    google_product_category_path: str
    aliases: tuple[str, ...]


MOM_BABY_TAXONOMY: tuple[TaxonomyEntry, ...] = (
    TaxonomyEntry(
        taxonomy_key="wearable breast pump",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-2",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Breast Pumps",
        google_product_category_id="560",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Breast Pumps",
        aliases=(
            "breast pump",
            "hands free breast pump",
            "hands-free breast pump",
            "portable electric breast pump",
            "electric breast pump",
            "wearable pump",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="breast pump parts",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-2-1",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Breast Pump Accessories",
        google_product_category_id="560",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Breast Pumps > Breast Pump Accessories",
        aliases=(
            "breast pump flanges",
            "flange kit",
            "flange",
            "duckbill valve",
            "silicone flange insert",
            "pump replacement parts",
            "breast pump accessories",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="nursing bra",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/aa-1-20-6",
        shopify_taxonomy_path="Apparel & Accessories > Clothing > Underwear & Socks > Nursing Bras",
        google_product_category_id="214",
        google_product_category_path="Apparel & Accessories > Clothing > Underwear & Socks > Bras > Maternity & Nursing Bras",
        aliases=(
            "maternity bra",
            "pumping bra",
            "hands-free pumping bra",
            "breastfeeding bra",
            "sleep nursing bra",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="pregnancy pillow",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/hg-11-5-1",
        shopify_taxonomy_path="Home & Garden > Linens & Bedding > Bedding > Pillows > Pregnancy & Maternity Pillows",
        google_product_category_id="505355",
        google_product_category_path="Home & Garden > Linens & Bedding > Bedding > Pillows > Body Pillows",
        aliases=(
            "maternity pillow",
            "u-shaped pregnancy pillow",
            "j-shaped maternity pillow",
            "pregnancy support pillow",
            "maternity body pillow",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="bottle warmer",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-4",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Baby Bottle Warmers & Sterilizers",
        google_product_category_id="558",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Baby Bottle Warmers & Sterilizers",
        aliases=(
            "baby bottle warmer",
            "portable bottle warmer",
            "milk warmer",
            "breast milk warmer",
            "travel bottle warmer",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="bottle sterilizer",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-4-2",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Baby Bottle Warmers & Sterilizers > Bottle Sterilizers",
        google_product_category_id="558",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Baby Bottle Warmers & Sterilizers",
        aliases=(
            "baby bottle sterilizer",
            "uv bottle sterilizer",
            "steam sterilizer and dryer",
            "bottle washer",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="baby monitor",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-3-1",
        shopify_taxonomy_path="Baby & Toddler > Baby Safety > Baby Monitors",
        google_product_category_id="543",
        google_product_category_path="Baby & Toddler > Baby Safety > Baby Monitors",
        aliases=(
            "video baby monitor",
            "wifi baby monitor",
            "baby camera monitor",
            "smart baby monitor",
            "audio baby monitor",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="baby carrier",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-5-2",
        shopify_taxonomy_path="Baby & Toddler > Baby Transport > Baby Carriers",
        google_product_category_id="551",
        google_product_category_path="Baby & Toddler > Baby Transport > Baby Carriers",
        aliases=(
            "infant carrier",
            "ergonomic baby carrier",
            "baby wrap carrier",
            "hip seat baby carrier",
            "newborn carrier",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="nursing pads",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-3",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Nursing Pads & Shields",
        google_product_category_id="562",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Nursing Pads & Shields",
        aliases=(
            "disposable nursing pads",
            "washable nursing pads",
            "breast pads",
            "nipple shields",
            "lactation pads",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="breastmilk storage bags",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-2-2",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Breast Milk Storage Bags",
        google_product_category_id="561",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Breast Pump Accessories > Breast Milk Storage Containers",
        aliases=(
            "milk storage bags",
            "breast milk storage bags",
            "freezer breastmilk bags",
            "milk storage container",
            "breastmilk freezer bags",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="baby bottle",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-8-1",
        shopify_taxonomy_path="Baby & Toddler > Nursing & Feeding > Baby Bottles",
        google_product_category_id="557",
        google_product_category_path="Baby & Toddler > Nursing & Feeding > Baby Bottles",
        aliases=(
            "anti-colic baby bottle",
            "silicone baby bottle",
            "newborn feeding bottle",
            "feeding bottle",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="baby sound machine",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-1-5",
        shopify_taxonomy_path="Baby & Toddler > Baby Health > White Noise & Sound Machines",
        google_product_category_id="499950",
        google_product_category_path="Health & Beauty > Personal Care > Sleeping Aids > White Noise Machines",
        aliases=(
            "white noise machine",
            "portable sound machine",
            "baby sleep sound machine",
            "sound machine",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="diaper bag",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/bt-6-2",
        shopify_taxonomy_path="Baby & Toddler > Diapering > Diaper Bags",
        google_product_category_id="548",
        google_product_category_path="Baby & Toddler > Diapering > Diaper Bags",
        aliases=(
            "diaper backpack",
            "baby diaper bag",
            "insulated pump bag",
            "maternity tote bag",
        ),
    ),
    TaxonomyEntry(
        taxonomy_key="postpartum belly band",
        shopify_taxonomy_id="gid://shopify/TaxonomyCategory/aa-1-20-9",
        shopify_taxonomy_path="Apparel & Accessories > Clothing > Maternity & Postpartum Support Bands",
        google_product_category_id="5338",
        google_product_category_path="Apparel & Accessories > Clothing > Maternity Clothing > Maternity Belts & Support Bands",
        aliases=(
            "postpartum wrap",
            "maternity belly band",
            "postpartum recovery belt",
            "pregnancy support belt",
        ),
    ),
)


class ReconcileTaxonomyRequest(_StrictModel):
    queries: list[str] = Field(min_length=1)
    min_confidence: float = Field(default=0.55, ge=0.0, le=1.0)

    @field_validator("queries")
    @classmethod
    def _validate_queries(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            stripped = item.strip()
            if not stripped:
                raise ValueError("queries entries must not be blank")
            cleaned.append(stripped)
        return cleaned


class TaxonomyMatch(_StrictModel):
    query: str
    matched: bool
    match_type: Literal["exact", "fingerprint", "fuzzy", "unmatched"]
    confidence: float
    taxonomy_key: str | None = None
    shopify_taxonomy_id: str | None = None
    shopify_taxonomy_path: str | None = None
    google_product_category_id: str | None = None
    google_product_category_path: str | None = None


class ReconcileTaxonomyOutput(_StrictModel):
    total_queries: int
    matched_count: int
    matches: list[TaxonomyMatch]


def _normalize_phrase(text: str) -> str:
    return _NON_ALNUM_RE.sub(" ", _ascii_fold_casefold(text)).strip()


def _similarity_score(query_norm: str, candidate_norm: str) -> float:
    q_tokens = set(query_norm.split())
    c_tokens = set(candidate_norm.split())
    if not q_tokens or not c_tokens:
        return 0.0
    jaccard = len(q_tokens & c_tokens) / len(q_tokens | c_tokens)
    max_len = max(len(query_norm), len(candidate_norm))
    lev_sim = 1.0 - (levenshtein_distance(query_norm, candidate_norm) / max_len) if max_len else 1.0
    # 完整短语包含关系小幅加权，便于 "Momcozy S12 Wearable Breast Pump" 命中
    containment = 0.0
    if len(c_tokens) >= 2 and c_tokens.issubset(q_tokens):
        containment = 0.85
    elif len(q_tokens) >= 2 and q_tokens.issubset(c_tokens):
        containment = 0.78
    return max(0.55 * jaccard + 0.45 * lev_sim, containment)


def reconcile_taxonomy(
    raw_request: ReconcileTaxonomyRequest | dict[str, Any],
) -> ReconcileTaxonomyOutput:
    """将商品类目/标题词对齐到内置离线母婴 Shopify / Google 类目词典。"""
    req = validate_operator_input(ReconcileTaxonomyRequest, raw_request)
    matches: list[TaxonomyMatch] = []

    exact_index: dict[str, TaxonomyEntry] = {}
    fp_index: dict[str, TaxonomyEntry] = {}
    candidates: list[tuple[str, TaxonomyEntry]] = []
    for entry in MOM_BABY_TAXONOMY:
        for phrase in (entry.taxonomy_key, *entry.aliases):
            norm = _normalize_phrase(phrase)
            exact_index.setdefault(norm, entry)
            fp = fingerprint_key(phrase)
            if fp:
                fp_index.setdefault(fp, entry)
            candidates.append((norm, entry))

    for query in req.queries:
        norm_q = _normalize_phrase(query)
        fp_q = fingerprint_key(query)

        if norm_q in exact_index:
            entry = exact_index[norm_q]
            matches.append(
                TaxonomyMatch(
                    query=query,
                    matched=True,
                    match_type="exact",
                    confidence=1.0,
                    taxonomy_key=entry.taxonomy_key,
                    shopify_taxonomy_id=entry.shopify_taxonomy_id,
                    shopify_taxonomy_path=entry.shopify_taxonomy_path,
                    google_product_category_id=entry.google_product_category_id,
                    google_product_category_path=entry.google_product_category_path,
                )
            )
            continue

        if fp_q in fp_index:
            entry = fp_index[fp_q]
            matches.append(
                TaxonomyMatch(
                    query=query,
                    matched=True,
                    match_type="fingerprint",
                    confidence=0.95,
                    taxonomy_key=entry.taxonomy_key,
                    shopify_taxonomy_id=entry.shopify_taxonomy_id,
                    shopify_taxonomy_path=entry.shopify_taxonomy_path,
                    google_product_category_id=entry.google_product_category_id,
                    google_product_category_path=entry.google_product_category_path,
                )
            )
            continue

        best_entry: TaxonomyEntry | None = None
        best_score = -1.0
        for cand_norm, entry in candidates:
            score = _similarity_score(norm_q, cand_norm)
            if score > best_score or (
                score == best_score
                and best_entry is not None
                and entry.taxonomy_key < best_entry.taxonomy_key
            ):
                best_score = score
                best_entry = entry

        rounded = round(min(best_score, 0.94), 4)
        if best_entry is not None and rounded >= req.min_confidence:
            matches.append(
                TaxonomyMatch(
                    query=query,
                    matched=True,
                    match_type="fuzzy",
                    confidence=rounded,
                    taxonomy_key=best_entry.taxonomy_key,
                    shopify_taxonomy_id=best_entry.shopify_taxonomy_id,
                    shopify_taxonomy_path=best_entry.shopify_taxonomy_path,
                    google_product_category_id=best_entry.google_product_category_id,
                    google_product_category_path=best_entry.google_product_category_path,
                )
            )
        else:
            matches.append(
                TaxonomyMatch(
                    query=query,
                    matched=False,
                    match_type="unmatched",
                    confidence=0.0,
                )
            )

    matched_count = sum(1 for item in matches if item.matched)
    return ReconcileTaxonomyOutput(
        total_queries=len(req.queries),
        matched_count=matched_count,
        matches=matches,
    )


# ---------------------------------------------------------------------------
# Operator Dispatch Requests
# ---------------------------------------------------------------------------


class FacetSummaryAction(_StrictModel):
    action: Literal["facet_summary"]
    rows: list[dict[str, Any]]
    fields: tuple[str, ...] = Field(min_length=1)


class ClusterValuesAction(_StrictModel):
    action: Literal["cluster_values"]
    values: list[str] = Field(min_length=1)
    method: Literal["fingerprint", "ngram_fingerprint", "nearest_neighbor"] = "fingerprint"
    ngram_size: int = Field(default=2, ge=1, le=5)
    radius: int = Field(default=2, ge=0, le=10)


class ApplyRecipeAction(_StrictModel):
    action: Literal["apply_recipe"]
    rows: list[dict[str, Any]]
    recipe: CleaningRecipe


class RevertRecipeAction(_StrictModel):
    action: Literal["revert_recipe"]
    bundle: RecipeExecutionBundle


class ReconcileTaxonomyAction(_StrictModel):
    action: Literal["reconcile_taxonomy"]
    queries: list[str] = Field(min_length=1)
    min_confidence: float = Field(default=0.55, ge=0.0, le=1.0)


class RefineActionEnvelope(_StrictModel):
    """精修算子统一分发信封。"""

    request: Annotated[
        FacetSummaryAction
        | ClusterValuesAction
        | ApplyRecipeAction
        | RevertRecipeAction
        | ReconcileTaxonomyAction,
        Field(discriminator="action"),
    ]

    @model_validator(mode="before")
    @classmethod
    def _wrap_flat_payload(cls, data: Any) -> Any:
        if isinstance(data, dict) and "request" not in data:
            return {"request": data}
        return data
