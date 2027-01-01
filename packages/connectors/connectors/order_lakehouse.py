"""Silver-layer order & line-item lakehouse with honest engine auto-detection.

Physical partition layout (strictly separating headers and line items):
    <root_dir>/lake/{tenant_id}/{store_id}/silver/orders/ym=YYYY-MM/
        silver_orders.<jsonl|parquet>
        silver_order_lines.<jsonl|parquet>

Engine selection is strictly honest:
- Uses ``duckdb_parquet`` when ``duckdb`` is importable in the runtime.
- Falls back to deterministic ``stdlib_jsonl_archive`` with atomic temp-write +
  ``os.fsync`` + ``os.replace`` guarded by module-level ``DB_WRITE_LOCK``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import tempfile
import threading
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

DB_WRITE_LOCK = threading.RLock()

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_YM_DIR_RE = re.compile(r"^ym=(\d{4})-(\d{2})$")
_TWO_DP = Decimal("0.01")


def detect_lake_engine() -> str:
    """Honestly detect whether DuckDB is installed for Parquet storage."""
    if importlib.util.find_spec("duckdb") is not None:
        return "duckdb_parquet"
    return "stdlib_jsonl_archive"


def _to_utc_datetime(value: datetime | str) -> datetime:
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("Timestamp string must not be blank")
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    elif isinstance(value, datetime):
        dt = value
    else:
        raise TypeError(f"Expected datetime or ISO string, got {type(value).__name__}")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ym_partition_for(ts: datetime | str) -> str:
    """Return UTC monthly partition key ``YYYY-MM``."""
    dt = _to_utc_datetime(ts)
    return f"{dt.year:04d}-{dt.month:02d}"


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def _validate_safe_segment(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned or not _SAFE_SEGMENT_RE.match(cleaned) or ".." in cleaned:
        raise ValueError(f"Invalid {field_name}: must match ^[A-Za-z0-9][A-Za-z0-9._-]*$ without '..'")
    return cleaned


def _validate_finite_decimal(value: Decimal) -> Decimal:
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Decimal amount must be finite")
    return dec


def _iter_ym_keys(start_dt: datetime, end_dt: datetime) -> list[str]:
    """Return sorted ``YYYY-MM`` partition keys overlapping ``[start_dt, end_dt]``."""
    cur_year, cur_month = start_dt.year, start_dt.month
    end_year, end_month = end_dt.year, end_dt.month
    keys: list[str] = []
    while (cur_year, cur_month) <= (end_year, end_month):
        keys.append(f"{cur_year:04d}-{cur_month:02d}")
        if cur_month == 12:
            cur_year += 1
            cur_month = 1
        else:
            cur_month += 1
    return keys


class SilverOrderHeader(BaseModel):
    """Order-level header grain (1 row per order_id)."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    created_at: datetime
    currency: str = Field(min_length=3, max_length=3)
    subtotal_amount: Decimal
    discount_amount: Decimal
    shipping_amount: Decimal
    tax_amount: Decimal
    refund_amount: Decimal
    net_revenue: Decimal
    financial_status: str = Field(min_length=1)

    @field_validator("tenant_id")
    @classmethod
    def _check_tenant_id(cls, value: str) -> str:
        return _validate_safe_segment(value, "tenant_id")

    @field_validator("store_id")
    @classmethod
    def _check_store_id(cls, value: str) -> str:
        return _validate_safe_segment(value, "store_id")

    @field_validator("created_at", mode="after")
    @classmethod
    def _normalize_created_at(cls, value: datetime) -> datetime:
        return _to_utc_datetime(value)

    @field_validator("currency", mode="before")
    @classmethod
    def _normalize_currency(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("currency must be a 3-letter ISO string")
        code = value.strip().upper()
        if not _CURRENCY_RE.match(code):
            raise ValueError("currency must be a 3-letter uppercase ISO code")
        return code

    @field_validator(
        "subtotal_amount",
        "discount_amount",
        "shipping_amount",
        "tax_amount",
        "refund_amount",
        "net_revenue",
        mode="before",
    )
    @classmethod
    def _check_amounts(cls, value: Any) -> Decimal:
        return _validate_finite_decimal(value)

    @property
    def ym(self) -> str:
        return ym_partition_for(self.created_at)

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "store_id": self.store_id,
            "order_id": self.order_id,
            "customer_id": self.customer_id,
            "created_at": self.created_at.isoformat(),
            "currency": self.currency,
            "subtotal_amount": str(_q2(self.subtotal_amount)),
            "discount_amount": str(_q2(self.discount_amount)),
            "shipping_amount": str(_q2(self.shipping_amount)),
            "tax_amount": str(_q2(self.tax_amount)),
            "refund_amount": str(_q2(self.refund_amount)),
            "net_revenue": str(_q2(self.net_revenue)),
            "financial_status": self.financial_status,
        }


class SilverOrderLine(BaseModel):
    """Order line-item grain (1 row per (order_id, line_id))."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    line_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    quantity: int = Field(ge=1)
    unit_price: Decimal
    line_discount: Decimal
    custom_attributes_json: str = "{}"

    @field_validator("tenant_id")
    @classmethod
    def _check_tenant_id(cls, value: str) -> str:
        return _validate_safe_segment(value, "tenant_id")

    @field_validator("store_id")
    @classmethod
    def _check_store_id(cls, value: str) -> str:
        return _validate_safe_segment(value, "store_id")

    @field_validator("unit_price", "line_discount", mode="before")
    @classmethod
    def _check_amounts(cls, value: Any) -> Decimal:
        return _validate_finite_decimal(value)

    @field_validator("custom_attributes_json")
    @classmethod
    def _check_json_payload(cls, value: str) -> str:
        parsed = json.loads(value)
        if not isinstance(parsed, (dict, list)):
            raise ValueError("custom_attributes_json must decode to a JSON object or array")
        return json.dumps(parsed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "store_id": self.store_id,
            "order_id": self.order_id,
            "line_id": self.line_id,
            "sku": self.sku,
            "title": self.title,
            "quantity": self.quantity,
            "unit_price": str(_q2(self.unit_price)),
            "line_discount": str(_q2(self.line_discount)),
            "custom_attributes_json": self.custom_attributes_json,
        }


def _extract_custom_attributes(raw_json: str) -> dict[str, str]:
    parsed = json.loads(raw_json)
    result: dict[str, str] = {}
    if isinstance(parsed, dict):
        for k, v in parsed.items():
            result[str(k)] = "" if v is None else str(v)
    elif isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict) and "key" in item:
                result[str(item["key"])] = "" if item.get("value") is None else str(item.get("value"))
    return result


class OrderLakehouse:
    """Partitioned local silver lakehouse separating headers and line items."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir)
        self.lake_engine = detect_lake_engine()
        self.engine_note = (
            "DuckDB detected; Parquet partitions active."
            if self.lake_engine == "duckdb_parquet"
            else "DuckDB not installed; using deterministic stdlib JSONL archive with atomic os.replace."
        )

    def _orders_base_dir(self, tenant_id: str, store_id: str) -> Path:
        safe_tenant = _validate_safe_segment(tenant_id, "tenant_id")
        safe_store = _validate_safe_segment(store_id, "store_id")
        return self.root_dir / "lake" / safe_tenant / safe_store / "silver" / "orders"

    def partition_dir(self, tenant_id: str, store_id: str, ym: str) -> Path:
        if not re.match(r"^\d{4}-\d{2}$", ym):
            raise ValueError(f"Invalid ym partition key: {ym!r}")
        return self._orders_base_dir(tenant_id, store_id) / f"ym={ym}"

    def _table_file(self, part_dir: Path, table_name: str) -> Path:
        ext = "parquet" if self.lake_engine == "duckdb_parquet" else "jsonl"
        return part_dir / f"{table_name}.{ext}"

    def _read_table_rows(self, path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        if self.lake_engine == "duckdb_parquet":
            conn = self._connect_duckdb()
            try:
                rel = conn.execute("SELECT * FROM read_parquet(?, hive_partitioning=false)", [str(path)])
                cols = [desc[0] for desc in rel.description]
                out: list[dict[str, Any]] = []
                for row in rel.fetchall():
                    item: dict[str, Any] = {}
                    for col, val in zip(cols, row, strict=True):
                        item[col] = _to_utc_datetime(val).isoformat() if isinstance(val, datetime) else val
                    out.append(item)
                return out
            finally:
                conn.close()
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    rows.append(json.loads(stripped))
        return rows

    def _write_table_rows_atomic(self, path: Path, rows: list[dict[str, Any]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        suffix = ".parquet" if self.lake_engine == "duckdb_parquet" else ".jsonl"
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=f"{suffix}.tmp", dir=path.parent)
        tmp_path = Path(tmp_name)
        try:
            if self.lake_engine == "duckdb_parquet":
                os.close(fd)
                jsonl_fd, jsonl_name = tempfile.mkstemp(prefix=f".{path.stem}.src.", suffix=".jsonl.tmp", dir=path.parent)
                jsonl_tmp = Path(jsonl_name)
                try:
                    with os.fdopen(jsonl_fd, "w", encoding="utf-8") as jfh:
                        for row in rows:
                            jfh.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
                        jfh.flush()
                        os.fsync(jfh.fileno())
                    conn = self._connect_duckdb()
                    try:
                        conn.from_query(
                            "SELECT * FROM read_json_auto(?, hive_partitioning=false)",
                            params=[str(jsonl_tmp)],
                        ).write_parquet(str(tmp_path))
                    finally:
                        conn.close()
                finally:
                    jsonl_tmp.unlink(missing_ok=True)
            else:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    for row in rows:
                        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
            os.replace(tmp_path, path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _connect_duckdb() -> Any:
        import duckdb  # type: ignore[import-not-found]

        conn = duckdb.connect(":memory:")
        conn.execute("SET TimeZone = 'UTC'")
        return conn

    def _discover_order_parquet_files(
        self,
        tenant_id: str,
        store_id: str,
        *,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
    ) -> tuple[list[str], list[str]]:
        allowed_yms = set(_iter_ym_keys(start_dt, end_dt)) if (start_dt is not None and end_dt is not None) else None
        files: list[str] = []
        scanned: list[str] = []
        for ym, part_dir in self._discover_partitions(tenant_id, store_id, allowed_yms=allowed_yms):
            orders_path = self._table_file(part_dir, "silver_orders")
            if orders_path.is_file():
                files.append(str(orders_path))
                scanned.append(f"ym={ym}")
        return files, scanned

    @staticmethod
    def _orders_duckdb_cte(
        parquet_files: list[str], *, tenant_id: str, store_id: str,
        start_dt: datetime | None = None, end_dt: datetime | None = None,
        currency_filter: str | None = None,
    ) -> tuple[str, list[Any]]:
        params: list[Any] = [parquet_files, tenant_id, store_id]
        post = ["rn = 1"]
        if start_dt is not None:
            post.append("created_ts >= CAST(? AS TIMESTAMPTZ)")
            params.append(start_dt.isoformat())
        if end_dt is not None:
            post.append("created_ts <= CAST(? AS TIMESTAMPTZ)")
            params.append(end_dt.isoformat())
        if currency_filter:
            post.append("currency = ?")
            params.append(currency_filter)
        cte = (
            "WITH deduped AS (SELECT tenant_id, store_id, order_id, customer_id,"
            " CAST(created_at AS TIMESTAMPTZ) AS created_ts, UPPER(TRIM(currency)) AS currency,"
            " CAST(subtotal_amount AS DECIMAL(18, 2)) AS subtotal_amount,"
            " CAST(discount_amount AS DECIMAL(18, 2)) AS discount_amount,"
            " CAST(shipping_amount AS DECIMAL(18, 2)) AS shipping_amount,"
            " CAST(tax_amount AS DECIMAL(18, 2)) AS tax_amount,"
            " CAST(refund_amount AS DECIMAL(18, 2)) AS refund_amount,"
            " CAST(net_revenue AS DECIMAL(18, 2)) AS net_revenue, financial_status,"
            " ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CAST(created_at AS TIMESTAMPTZ) DESC) AS rn"
            " FROM read_parquet(?, hive_partitioning=false) WHERE tenant_id = ? AND store_id = ?),"
            f" filtered AS (SELECT * FROM deduped WHERE {' AND '.join(post)}) "
        )
        return cte, params

    def _discover_partitions(
        self,
        tenant_id: str,
        store_id: str,
        *,
        allowed_yms: set[str] | None = None,
    ) -> list[tuple[str, Path]]:
        base = self._orders_base_dir(tenant_id, store_id)
        if not base.is_dir():
            return []
        found: list[tuple[str, Path]] = []
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            match = _YM_DIR_RE.match(entry.name)
            if not match:
                continue
            ym = f"{match.group(1)}-{match.group(2)}"
            if allowed_yms is not None and ym not in allowed_yms:
                continue
            found.append((ym, entry))
        return found

    def _index_existing_order_ym(self, tenant_id: str, store_id: str) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for ym, part_dir in self._discover_partitions(tenant_id, store_id):
            orders_path = self._table_file(part_dir, "silver_orders")
            for row in self._read_table_rows(orders_path):
                oid = row.get("order_id")
                if isinstance(oid, str) and oid:
                    mapping[oid] = ym
        return mapping

    def upsert_orders(
        self,
        orders: Sequence[SilverOrderHeader],
        lines: Sequence[SilverOrderLine] = (),
        *,
        line_ym_by_order: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Atomically upsert headers and line items into physically separated tables."""
        validated_orders = [
            item if isinstance(item, SilverOrderHeader) else SilverOrderHeader.model_validate(item)
            for item in orders
        ]
        validated_lines = [
            item if isinstance(item, SilverOrderLine) else SilverOrderLine.model_validate(item)
            for item in lines
        ]

        if not validated_orders and not validated_lines:
            return {
                "lake_engine": self.lake_engine,
                "orders_upserted": 0,
                "lines_upserted": 0,
                "partitions_touched": [],
            }

        with DB_WRITE_LOCK:
            orders_by_part: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
            order_ym_lookup: dict[tuple[str, str, str], str] = {}
            store_scopes: set[tuple[str, str]] = set()

            for header in validated_orders:
                ym = header.ym
                store_scopes.add((header.tenant_id, header.store_id))
                orders_by_part[(header.tenant_id, header.store_id, ym)][header.order_id] = header.to_storage_dict()
                order_ym_lookup[(header.tenant_id, header.store_id, header.order_id)] = ym

            for line in validated_lines:
                store_scopes.add((line.tenant_id, line.store_id))

            # Load existing order -> ym mapping only for stores receiving lines without incoming header.
            stores_needing_lookup = {
                (line.tenant_id, line.store_id)
                for line in validated_lines
                if (line.tenant_id, line.store_id, line.order_id) not in order_ym_lookup
                and not (line_ym_by_order and line.order_id in line_ym_by_order)
            }
            for tenant_id, store_id in stores_needing_lookup:
                for oid, ym in self._index_existing_order_ym(tenant_id, store_id).items():
                    order_ym_lookup.setdefault((tenant_id, store_id, oid), ym)

            lines_by_part: dict[tuple[str, str, str], dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
            for line in validated_lines:
                ym = (line_ym_by_order or {}).get(line.order_id) or order_ym_lookup.get(
                    (line.tenant_id, line.store_id, line.order_id)
                )
                if not ym:
                    raise ValueError(
                        f"Cannot resolve ym partition for order line ({line.order_id}, {line.line_id}): "
                        "parent SilverOrderHeader not found"
                    )
                lines_by_part[(line.tenant_id, line.store_id, ym)][(line.order_id, line.line_id)] = (
                    line.to_storage_dict()
                )

            touched_partitions: set[str] = set()

            for (tenant_id, store_id, ym), incoming in sorted(orders_by_part.items()):
                part_dir = self.partition_dir(tenant_id, store_id, ym)
                path = self._table_file(part_dir, "silver_orders")
                merged: dict[str, dict[str, Any]] = {}
                for row in self._read_table_rows(path):
                    oid = row.get("order_id")
                    if isinstance(oid, str):
                        merged[oid] = row
                merged.update(incoming)
                ordered_rows = [merged[k] for k in sorted(merged.keys())]
                self._write_table_rows_atomic(path, ordered_rows)
                touched_partitions.add(f"{tenant_id}/{store_id}/ym={ym}")

            for (tenant_id, store_id, ym), incoming_lines in sorted(lines_by_part.items()):
                part_dir = self.partition_dir(tenant_id, store_id, ym)
                path = self._table_file(part_dir, "silver_order_lines")
                merged_lines: dict[tuple[str, str], dict[str, Any]] = {}
                for row in self._read_table_rows(path):
                    oid, lid = row.get("order_id"), row.get("line_id")
                    if isinstance(oid, str) and isinstance(lid, str):
                        merged_lines[(oid, lid)] = row
                merged_lines.update(incoming_lines)
                ordered_lines = [merged_lines[k] for k in sorted(merged_lines.keys())]
                self._write_table_rows_atomic(path, ordered_lines)
                touched_partitions.add(f"{tenant_id}/{store_id}/ym={ym}")

        return {
            "lake_engine": self.lake_engine,
            "orders_upserted": len(validated_orders),
            "lines_upserted": len(validated_lines),
            "partitions_touched": sorted(touched_partitions),
        }

    def read_orders(
        self,
        *,
        tenant_id: str,
        store_id: str,
        start_at: datetime | str | None = None,
        end_at: datetime | str | None = None,
    ) -> tuple[list[SilverOrderHeader], list[str]]:
        """Read deduplicated ``silver_orders`` headers for one store."""
        start_dt = _to_utc_datetime(start_at) if start_at is not None else None
        end_dt = _to_utc_datetime(end_at) if end_at is not None else None
        allowed_yms: set[str] | None = None
        if start_dt is not None and end_dt is not None:
            allowed_yms = set(_iter_ym_keys(start_dt, end_dt))

        deduped: dict[str, SilverOrderHeader] = {}
        scanned: list[str] = []
        for ym, part_dir in self._discover_partitions(tenant_id, store_id, allowed_yms=allowed_yms):
            orders_path = self._table_file(part_dir, "silver_orders")
            if not orders_path.is_file():
                continue
            scanned.append(f"ym={ym}")
            for raw in self._read_table_rows(orders_path):
                header = SilverOrderHeader.model_validate(raw)
                if header.tenant_id != tenant_id or header.store_id != store_id:
                    continue
                if start_dt is not None and header.created_at < start_dt:
                    continue
                if end_dt is not None and header.created_at > end_dt:
                    continue
                deduped[header.order_id] = header

        ordered = sorted(deduped.values(), key=lambda h: (h.created_at, h.order_id))
        return ordered, scanned

    def read_order_lines(
        self,
        *,
        tenant_id: str,
        store_id: str,
        allowed_order_ids: set[str] | None = None,
        allowed_yms: set[str] | None = None,
    ) -> tuple[list[SilverOrderLine], list[str]]:
        """Read deduplicated ``silver_order_lines`` rows for one store."""
        deduped: dict[tuple[str, str], SilverOrderLine] = {}
        scanned: list[str] = []
        for ym, part_dir in self._discover_partitions(tenant_id, store_id, allowed_yms=allowed_yms):
            lines_path = self._table_file(part_dir, "silver_order_lines")
            if not lines_path.is_file():
                continue
            scanned.append(f"ym={ym}")
            for raw in self._read_table_rows(lines_path):
                line = SilverOrderLine.model_validate(raw)
                if line.tenant_id != tenant_id or line.store_id != store_id:
                    continue
                if allowed_order_ids is not None and line.order_id not in allowed_order_ids:
                    continue
                deduped[(line.order_id, line.line_id)] = line

        ordered = sorted(deduped.values(), key=lambda item: (item.order_id, item.line_id))
        return ordered, scanned

    def aggregate_net_revenue(
        self,
        *,
        tenant_id: str,
        store_id: str,
        start_at: datetime | str | None = None,
        end_at: datetime | str | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        """Aggregate revenue strictly from ``silver_orders`` headers (never joins lines)."""
        currency_filter = currency.strip().upper() if currency else None
        start_dt = _to_utc_datetime(start_at) if start_at is not None else None
        end_dt = _to_utc_datetime(end_at) if end_at is not None else None
        subtotal = discount = shipping = tax = refund = net_rev = Decimal("0.00")
        by_currency: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        order_count = 0

        if self.lake_engine == "duckdb_parquet":
            files, scanned = self._discover_order_parquet_files(
                tenant_id, store_id, start_dt=start_dt, end_dt=end_dt
            )
            if files:
                cte, params = self._orders_duckdb_cte(
                    files, tenant_id=tenant_id, store_id=store_id,
                    start_dt=start_dt, end_dt=end_dt, currency_filter=currency_filter,
                )
                conn = self._connect_duckdb()
                try:
                    totals = conn.execute(
                        cte + "SELECT COUNT(*)::BIGINT,"
                        " COALESCE(SUM(subtotal_amount), CAST(0 AS DECIMAL(18, 2))),"
                        " COALESCE(SUM(discount_amount), CAST(0 AS DECIMAL(18, 2))),"
                        " COALESCE(SUM(shipping_amount), CAST(0 AS DECIMAL(18, 2))),"
                        " COALESCE(SUM(tax_amount), CAST(0 AS DECIMAL(18, 2))),"
                        " COALESCE(SUM(refund_amount), CAST(0 AS DECIMAL(18, 2))),"
                        " COALESCE(SUM(net_revenue), CAST(0 AS DECIMAL(18, 2))) FROM filtered",
                        params,
                    ).fetchone()
                    if totals is not None:
                        order_count = int(totals[0])
                        subtotal, discount, shipping, tax, refund, net_rev = (_q2(Decimal(str(v))) for v in totals[1:7])
                    for curr, curr_sum in conn.execute(
                        cte + "SELECT currency, COALESCE(SUM(net_revenue), CAST(0 AS DECIMAL(18, 2)))"
                        " FROM filtered GROUP BY currency ORDER BY currency",
                        params,
                    ).fetchall():
                        by_currency[str(curr)] = _q2(Decimal(str(curr_sum)))
                finally:
                    conn.close()
        else:
            headers, scanned = self.read_orders(
                tenant_id=tenant_id, store_id=store_id, start_at=start_dt, end_at=end_dt
            )
            if currency_filter:
                headers = [h for h in headers if h.currency == currency_filter]
            order_count = len(headers)
            for header in headers:
                subtotal += header.subtotal_amount
                discount += header.discount_amount
                shipping += header.shipping_amount
                tax += header.tax_amount
                refund += header.refund_amount
                net_rev += header.net_revenue
                by_currency[header.currency] += header.net_revenue

        return {
            "lake_engine": self.lake_engine,
            "source_table": "silver_orders",
            "tenant_id": tenant_id,
            "store_id": store_id,
            "order_count": order_count,
            "subtotal_amount": _q2(subtotal),
            "discount_amount": _q2(discount),
            "shipping_amount": _q2(shipping),
            "tax_amount": _q2(tax),
            "refund_amount": _q2(refund),
            "net_revenue": _q2(net_rev),
            "net_revenue_str": f"{_q2(net_rev):.2f}",
            "currency": currency_filter or (next(iter(by_currency)) if len(by_currency) == 1 else "MIXED"),
            "currencies": {k: str(_q2(v)) for k, v in sorted(by_currency.items())},
            "partitions_scanned": scanned,
        }

    def query_line_attribute_breakdown(
        self,
        *,
        tenant_id: str,
        store_id: str,
        attribute_key: str,
        start_at: datetime | str | None = None,
        end_at: datetime | str | None = None,
    ) -> dict[str, Any]:
        """Breakdown line items by a ``custom_attributes_json`` key from ``silver_order_lines``."""
        key = attribute_key.strip()
        if not key:
            raise ValueError("attribute_key must not be blank")

        allowed_yms: set[str] | None = None
        allowed_order_ids: set[str] | None = None
        if start_at is not None or end_at is not None:
            headers, _ = self.read_orders(
                tenant_id=tenant_id,
                store_id=store_id,
                start_at=start_at,
                end_at=end_at,
            )
            allowed_order_ids = {h.order_id for h in headers}
            allowed_yms = {h.ym for h in headers}

        lines, scanned = self.read_order_lines(
            tenant_id=tenant_id,
            store_id=store_id,
            allowed_order_ids=allowed_order_ids,
            allowed_yms=allowed_yms,
        )

        groups: dict[str, dict[str, Any]] = {}
        for line in lines:
            attrs = _extract_custom_attributes(line.custom_attributes_json)
            bucket_key = attrs.get(key, "__MISSING__")
            bucket = groups.setdefault(
                bucket_key,
                {
                    "attribute_value": bucket_key,
                    "line_count": 0,
                    "order_ids": set(),
                    "total_quantity": 0,
                    "gross_line_amount": Decimal("0.00"),
                    "skus": set(),
                },
            )
            bucket["line_count"] += 1
            bucket["order_ids"].add(line.order_id)
            bucket["total_quantity"] += line.quantity
            bucket["gross_line_amount"] += line.unit_price * line.quantity - line.line_discount
            bucket["skus"].add(line.sku)

        buckets = [
            {
                "attribute_value": data["attribute_value"],
                "line_count": data["line_count"],
                "distinct_orders": len(data["order_ids"]),
                "total_quantity": data["total_quantity"],
                "gross_line_amount": _q2(data["gross_line_amount"]),
                "skus": sorted(data["skus"]),
            }
            for data in groups.values()
        ]
        buckets.sort(key=lambda item: (-item["total_quantity"], item["attribute_value"]))

        return {
            "lake_engine": self.lake_engine,
            "source_table": "silver_order_lines",
            "tenant_id": tenant_id,
            "store_id": store_id,
            "attribute_key": key,
            "line_count": len(lines),
            "partitions_scanned": scanned,
            "buckets": buckets,
        }

    def query_orders_window(
        self,
        *,
        tenant_id: str,
        store_id: str,
        window_days: int = 180,
        as_of: datetime | str | None = None,
        include_lines: bool = False,
    ) -> dict[str, Any]:
        """Query orders across monthly partitions (supports >60-day Shopify API window)."""
        if window_days < 1:
            raise ValueError("window_days must be >= 1")
        end_dt = _to_utc_datetime(as_of) if as_of is not None else datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(days=window_days)
        order_dicts: list[dict[str, Any]] = []
        order_ids: set[str] = set()
        yms: set[str] = set()
        net_rev = Decimal("0.00")

        if self.lake_engine == "duckdb_parquet":
            files, scanned = self._discover_order_parquet_files(
                tenant_id, store_id, start_dt=start_dt, end_dt=end_dt
            )
            if files:
                cte, params = self._orders_duckdb_cte(
                    files, tenant_id=tenant_id, store_id=store_id, start_dt=start_dt, end_dt=end_dt
                )
                conn = self._connect_duckdb()
                try:
                    sum_row = conn.execute(
                        cte + "SELECT COALESCE(SUM(net_revenue), CAST(0 AS DECIMAL(18, 2))) FROM filtered",
                        params,
                    ).fetchone()
                    if sum_row is not None:
                        net_rev = _q2(Decimal(str(sum_row[0])))
                    rows = conn.execute(
                        cte + "SELECT tenant_id, store_id, order_id, customer_id, (created_ts AT TIME ZONE 'UTC'), currency,"
                        " subtotal_amount, discount_amount, shipping_amount, tax_amount, refund_amount,"
                        " net_revenue, financial_status FROM filtered ORDER BY created_ts ASC, order_id ASC",
                        params,
                    ).fetchall()
                    for row in rows:
                        created_utc = _to_utc_datetime(row[4])
                        order_ids.add(str(row[2]))
                        yms.add(ym_partition_for(created_utc))
                        amts = [str(_q2(Decimal(str(v)))) for v in row[6:12]]
                        order_dicts.append({
                            "tenant_id": str(row[0]), "store_id": str(row[1]),
                            "order_id": str(row[2]), "customer_id": str(row[3]),
                            "created_at": created_utc.isoformat(), "currency": str(row[5]),
                            "subtotal_amount": amts[0], "discount_amount": amts[1],
                            "shipping_amount": amts[2], "tax_amount": amts[3],
                            "refund_amount": amts[4], "net_revenue": amts[5],
                            "financial_status": str(row[12]),
                        })
                finally:
                    conn.close()
        else:
            headers, scanned = self.read_orders(
                tenant_id=tenant_id, store_id=store_id, start_at=start_dt, end_at=end_dt
            )
            net_rev = _q2(sum((h.net_revenue for h in headers), Decimal("0.00")))
            order_dicts = [h.to_storage_dict() for h in headers]
            order_ids = {h.order_id for h in headers}
            yms = {h.ym for h in headers}

        payload: dict[str, Any] = {
            "lake_engine": self.lake_engine,
            "tenant_id": tenant_id,
            "store_id": store_id,
            "window_days": window_days,
            "exceeds_shopify_60d_api_cap": window_days > 60,
            "window_start": start_dt.isoformat(),
            "window_end": end_dt.isoformat(),
            "partitions_scanned": scanned,
            "partition_count": len(scanned),
            "order_count": len(order_dicts),
            "net_revenue": net_rev,
            "orders": order_dicts,
        }
        if include_lines:
            lines, _ = self.read_order_lines(
                tenant_id=tenant_id, store_id=store_id, allowed_order_ids=order_ids, allowed_yms=yms
            )
            payload["lines"] = [line.to_storage_dict() for line in lines]
        return payload

    def analyze_180d_repeat_cohorts(
        self,
        *,
        tenant_id: str,
        store_id: str,
        window_days: int = 180,
        as_of: datetime | str | None = None,
    ) -> dict[str, Any]:
        """Compute monthly acquisition & repeat cohorts strictly from ``silver_orders``."""
        if window_days < 1:
            raise ValueError("window_days must be >= 1")
        end_dt = _to_utc_datetime(as_of) if as_of is not None else datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(days=window_days)
        cohorts: list[dict[str, Any]] = []
        total_orders = total_customers = repeat_customers_total = 0
        total_net_revenue = Decimal("0.00")

        if self.lake_engine == "duckdb_parquet":
            files, scanned = self._discover_order_parquet_files(
                tenant_id, store_id, start_dt=start_dt, end_dt=end_dt
            )
            if files:
                cte, params = self._orders_duckdb_cte(
                    files, tenant_id=tenant_id, store_id=store_id, start_dt=start_dt, end_dt=end_dt
                )
                cust_cte = (
                    ", cust_first AS ("
                    " SELECT customer_id, STRFTIME(MIN(created_ts), '%Y-%m') AS cohort_ym,"
                    " EXTRACT(YEAR FROM MIN(created_ts))::INT AS cohort_year,"
                    " EXTRACT(MONTH FROM MIN(created_ts))::INT AS cohort_month,"
                    " COUNT(*)::BIGINT AS cust_orders, SUM(net_revenue) AS cust_net_revenue"
                    " FROM filtered GROUP BY customer_id)"
                )
                conn = self._connect_duckdb()
                try:
                    cohort_rows = conn.execute(
                        cte[:-1] + cust_cte
                        + " SELECT cohort_ym, COUNT(*)::BIGINT,"
                        " SUM(CASE WHEN cust_orders >= 2 THEN 1 ELSE 0 END)::BIGINT,"
                        " SUM(cust_orders)::BIGINT,"
                        " COALESCE(SUM(cust_net_revenue), CAST(0 AS DECIMAL(18, 2)))"
                        " FROM cust_first GROUP BY cohort_ym ORDER BY cohort_ym",
                        params,
                    ).fetchall()
                    retention_map: dict[str, dict[str, int]] = defaultdict(dict)
                    for c_ym, offset_m, retained in conn.execute(
                        cte[:-1] + cust_cte
                        + " SELECT cf.cohort_ym,"
                        " ((EXTRACT(YEAR FROM f.created_ts)::INT - cf.cohort_year) * 12"
                        " + (EXTRACT(MONTH FROM f.created_ts)::INT - cf.cohort_month)) AS m_off,"
                        " COUNT(DISTINCT f.customer_id)::BIGINT"
                        " FROM filtered f JOIN cust_first cf ON f.customer_id = cf.customer_id"
                        " GROUP BY cf.cohort_ym, m_off ORDER BY cf.cohort_ym, m_off",
                        params,
                    ).fetchall():
                        retention_map[str(c_ym)][f"M{int(offset_m)}"] = int(retained)
                    for c_ym, size, rep, ord_cnt, rev_sum in cohort_rows:
                        c_key, size_i, rep_i, ord_i = str(c_ym), int(size), int(rep), int(ord_cnt)
                        rev_dec = _q2(Decimal(str(rev_sum)))
                        total_customers += size_i
                        repeat_customers_total += rep_i
                        total_orders += ord_i
                        total_net_revenue += rev_dec
                        cohorts.append({
                            "cohort_ym": c_key, "cohort_size": size_i, "repeat_customers": rep_i,
                            "repeat_rate": round(rep_i / size_i, 4) if size_i else 0.0,
                            "order_count": ord_i, "total_net_revenue": rev_dec,
                            "retention_by_month_offset": retention_map.get(c_key, {}),
                        })
                finally:
                    conn.close()
        else:
            headers, scanned = self.read_orders(
                tenant_id=tenant_id, store_id=store_id, start_at=start_dt, end_at=end_dt
            )
            by_customer: dict[str, list[SilverOrderHeader]] = defaultdict(list)
            for header in headers:
                by_customer[header.customer_id].append(header)
            cohort_buckets: dict[str, dict[str, Any]] = {}
            for customer_orders in by_customer.values():
                customer_orders.sort(key=lambda h: (h.created_at, h.order_id))
                first = customer_orders[0]
                cohort_ym, cohort_year, cohort_month = first.ym, first.created_at.year, first.created_at.month
                bucket = cohort_buckets.setdefault(cohort_ym, {
                    "cohort_size": 0, "repeat_customers": 0, "order_count": 0,
                    "total_net_revenue": Decimal("0.00"), "month_offset_customers": defaultdict(set),
                })
                bucket["cohort_size"] += 1
                bucket["order_count"] += len(customer_orders)
                bucket["total_net_revenue"] += sum((o.net_revenue for o in customer_orders), Decimal("0.00"))
                if len(customer_orders) >= 2:
                    bucket["repeat_customers"] += 1
                    repeat_customers_total += 1
                for order in customer_orders:
                    offset = (order.created_at.year - cohort_year) * 12 + (order.created_at.month - cohort_month)
                    bucket["month_offset_customers"][f"M{offset}"].add(first.customer_id)
            for cohort_ym in sorted(cohort_buckets.keys()):
                b = cohort_buckets[cohort_ym]
                size, rep = b["cohort_size"], b["repeat_customers"]
                retention = {
                    lbl: len(cs)
                    for lbl, cs in sorted(b["month_offset_customers"].items(), key=lambda it: int(it[0][1:]))
                }
                cohorts.append({
                    "cohort_ym": cohort_ym, "cohort_size": size, "repeat_customers": rep,
                    "repeat_rate": round(rep / size, 4) if size else 0.0,
                    "order_count": b["order_count"], "total_net_revenue": _q2(b["total_net_revenue"]),
                    "retention_by_month_offset": retention,
                })
            total_orders, total_customers = len(headers), len(by_customer)
            total_net_revenue = _q2(sum((h.net_revenue for h in headers), Decimal("0.00")))

        return {
            "lake_engine": self.lake_engine,
            "source_table": "silver_orders",
            "tenant_id": tenant_id,
            "store_id": store_id,
            "window_days": window_days,
            "exceeds_shopify_60d_api_cap": window_days > 60,
            "window_start": start_dt.isoformat(),
            "window_end": end_dt.isoformat(),
            "partitions_scanned": scanned,
            "partition_count": len(scanned),
            "total_orders": total_orders,
            "total_customers": total_customers,
            "repeat_customers": repeat_customers_total,
            "repeat_rate": round(repeat_customers_total / total_customers, 4) if total_customers else 0.0,
            "total_net_revenue": _q2(total_net_revenue),
            "cohorts": cohorts,
        }


__all__ = [
    "DB_WRITE_LOCK",
    "OrderLakehouse",
    "SilverOrderHeader",
    "SilverOrderLine",
    "detect_lake_engine",
    "ym_partition_for",
]
