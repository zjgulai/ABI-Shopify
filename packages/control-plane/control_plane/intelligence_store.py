"""Wave 11 dual InMemory + PG16 0003 store for AI call traces and empirical knowledge."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import threading
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any


def _ensure_store_paths() -> None:
    root = Path(__file__).resolve().parents[3]
    for cand in (root, root / "packages/operators"):
        if cand.exists() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))


_ensure_store_paths()

from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402
from .context import RequestTenantStoreContext  # noqa: E402
from .db import tenant_store_transaction  # noqa: E402

_SIX_DP, _ZERO = Decimal("0.000001"), Decimal("0")
_TRACE_COLS = (
    "trace_id, tenant_id, store_id, brand_id, run_id, waitpoint_id, proposal_id, "
    "module_id, provider, model, prompt_version, locale, input_tokens, output_tokens, "
    "cost_usd, latency_ms, evidence_grades_json, cited_empirical_ids_json, "
    "guardrail_verdict, human_override_status, human_override_reason, created_at"
)
_ENTRY_COLS = (
    "entry_id, tenant_id, store_id, brand_id, vertical_id, module_id, entry_type, "
    "evidence_grade, source_proposal_id, source_mutation_id, source_trace_id, "
    "ab_verdict, lift_pct, p_value, title_zh, actionable_rule, avoid_rule, "
    "tags_json, created_at"
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_str(val: Any) -> str:
    if isinstance(val, datetime):
        return (val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
    return val.strip() if isinstance(val, str) and val.strip() else _utc_now().isoformat()


def _parse_iso(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
    raw = str(val or "").strip()
    if not raw:
        return _utc_now()
    try:
        dt = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return _utc_now()


def _to_str_list(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, str):
        raw = val.strip()
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            return [raw]
    return [str(x) for x in val] if isinstance(val, (list, tuple, set)) else [str(val)]


def _to_dec(val: Any, default: Decimal = _ZERO) -> Decimal:
    return default if (val is None or val == "") else (val if isinstance(val, Decimal) else Decimal(str(val)))


def _opt_str(val: Any) -> str | None:
    s = str(val).strip() if val is not None else ""
    return s or None


def _opt_dec_str(val: Any) -> str | None:
    return None if (val is None or val == "") else str(Decimal(str(val)))


def _model_to_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, Mapping):
        return dict(obj)
    if hasattr(obj, "to_storage_dict") and callable(obj.to_storage_dict):
        return dict(obj.to_storage_dict())
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return dict(obj.model_dump(mode="json"))
    raise TypeError(f"Unsupported record payload type: {type(obj).__name__}")


def _normalize_trace(ctx: RequestTenantStoreContext, raw_obj: Any) -> dict[str, Any]:
    raw = _model_to_dict(raw_obj)
    grades = _to_str_list(raw.get("evidence_grades") if "evidence_grades" in raw else raw.get("evidence_grades_json"))
    cited = _to_str_list(raw.get("cited_empirical_ids") if "cited_empirical_ids" in raw else raw.get("cited_empirical_ids_json"))
    return {
        "trace_id": str(raw["trace_id"]).strip(), "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "brand_id": str(raw.get("brand_id") or ctx.brand_id or ctx.tenant_id).strip(),
        "run_id": _opt_str(raw.get("run_id")), "waitpoint_id": _opt_str(raw.get("waitpoint_id")),
        "proposal_id": _opt_str(raw.get("proposal_id")), "module_id": str(raw.get("module_id") or "m90").strip(),
        "provider": str(raw.get("provider") or "offline-deterministic").strip(),
        "model": str(raw.get("model") or "abi-deterministic-v2.11").strip(),
        "prompt_version": str(raw.get("prompt_version") or "2.11.0").strip(),
        "locale": str(raw.get("locale") or "en-US").strip(),
        "input_tokens": max(0, int(raw.get("input_tokens") or 0)),
        "output_tokens": max(0, int(raw.get("output_tokens") or 0)),
        "cost_usd": str(_to_dec(raw.get("cost_usd")).quantize(_SIX_DP)),
        "latency_ms": max(0, int(raw.get("latency_ms") or 0)),
        "evidence_grades": grades, "cited_empirical_ids": cited,
        "guardrail_verdict": str(raw["guardrail_verdict"]).strip(),
        "human_override_status": str(raw.get("human_override_status") or "NONE").strip(),
        "human_override_reason": str(raw.get("human_override_reason") or ""),
        "created_at": _iso_str(raw.get("created_at")),
    }


def _normalize_entry(ctx: RequestTenantStoreContext, raw_obj: Any) -> dict[str, Any]:
    raw = _model_to_dict(raw_obj)
    tags = _to_str_list(raw.get("tags") if "tags" in raw else raw.get("tags_json"))
    return {
        "entry_id": str(raw["entry_id"]).strip(), "tenant_id": ctx.tenant_id, "store_id": ctx.store_id,
        "brand_id": str(raw.get("brand_id") or ctx.brand_id or ctx.tenant_id).strip(),
        "vertical_id": str(raw.get("vertical_id") or "general").strip(),
        "module_id": str(raw.get("module_id") or "m03").strip(),
        "entry_type": str(raw["entry_type"]).strip(),
        "evidence_grade": str(raw.get("evidence_grade") or "E").strip(),
        "source_proposal_id": _opt_str(raw.get("source_proposal_id")),
        "source_mutation_id": _opt_str(raw.get("source_mutation_id")),
        "source_trace_id": _opt_str(raw.get("source_trace_id")),
        "ab_verdict": _opt_str(raw.get("ab_verdict")),
        "lift_pct": _opt_dec_str(raw.get("lift_pct")), "p_value": _opt_dec_str(raw.get("p_value")),
        "title_zh": str(raw["title_zh"]).strip(), "actionable_rule": str(raw.get("actionable_rule") or ""),
        "avoid_rule": str(raw.get("avoid_rule") or ""), "tags": tags, "created_at": _iso_str(raw.get("created_at")),
    }


def _pg_tables_ready(cur: Any) -> bool:
    cur.execute("SELECT to_regclass('public.ai_call_traces'), to_regclass('public.empirical_knowledge_entries')")
    row = cur.fetchone()
    return bool(row and row[0] is not None and row[1] is not None)


def _row_to_trace(r: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "trace_id": str(r[0]), "tenant_id": str(r[1]), "store_id": str(r[2]), "brand_id": str(r[3]),
        "run_id": _opt_str(r[4]), "waitpoint_id": _opt_str(r[5]), "proposal_id": _opt_str(r[6]),
        "module_id": str(r[7]), "provider": str(r[8]), "model": str(r[9]), "prompt_version": str(r[10]),
        "locale": str(r[11]), "input_tokens": int(r[12]), "output_tokens": int(r[13]),
        "cost_usd": str(_to_dec(r[14]).quantize(_SIX_DP)), "latency_ms": int(r[15]),
        "evidence_grades": _to_str_list(r[16]), "cited_empirical_ids": _to_str_list(r[17]),
        "guardrail_verdict": str(r[18]), "human_override_status": str(r[19]),
        "human_override_reason": str(r[20] or ""), "created_at": _iso_str(r[21]),
    }


def _row_to_entry(r: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "entry_id": str(r[0]), "tenant_id": str(r[1]), "store_id": str(r[2]), "brand_id": str(r[3]),
        "vertical_id": str(r[4]), "module_id": str(r[5]), "entry_type": str(r[6]), "evidence_grade": str(r[7]),
        "source_proposal_id": _opt_str(r[8]), "source_mutation_id": _opt_str(r[9]),
        "source_trace_id": _opt_str(r[10]), "ab_verdict": _opt_str(r[11]),
        "lift_pct": _opt_dec_str(r[12]), "p_value": _opt_dec_str(r[13]), "title_zh": str(r[14]),
        "actionable_rule": str(r[15] or ""), "avoid_rule": str(r[16] or ""),
        "tags": _to_str_list(r[17]), "created_at": _iso_str(r[18]),
    }


def _seed_brand_memory_records(ctx: RequestTenantStoreContext) -> dict[str, list[dict[str, Any]]]:
    resolved = get_default_pack_registry().resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
    if resolved is None:
        return {"traces": [], "entries": []}
    bp, vp, store = resolved
    h = hashlib.sha256(f"{ctx.tenant_id}:{ctx.store_id}:{bp.brand_id}".encode("utf-8")).hexdigest()[:8]
    sm = bp.demo_fixtures.get("strategy_media") or {}
    hero_sku = str(sm.get("hero_sku") or f"SKU-{h[:4].upper()}-01")
    req_specs = tuple(vp.compliance_profile.required_specs)
    spec_label = ", ".join(req_specs[:2]) if req_specs else "verified_specs"
    certs = tuple(vp.compliance_profile.market_required_certs.get(store.market_code) or ())
    cert_label = ", ".join(certs[:2]) if certs else store.market_code
    forbidden_terms = tuple(vp.compliance_profile.forbidden_claim_terms)
    first_forbidden = forbidden_terms[0] if forbidden_terms else "guaranteed 100% cure"
    now_iso = _utc_now().isoformat()
    e1_id, e2_id, o1_id = f"emp-{h}-m03-spec", f"emp-{h}-m06-cro", f"ovr-{h}-m03-claim"
    base_e = {"tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "vertical_id": vp.vertical_id, "created_at": now_iso}
    base_t = {
        "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": bp.brand_id, "waitpoint_id": None,
        "provider": "offline-deterministic", "model": "abi-deterministic-v2.11", "prompt_version": "2.11.0",
        "locale": "en-US", "evidence_grades": ["R", "E"], "guardrail_verdict": "PASSED",
        "human_override_reason": "", "created_at": now_iso,
    }
    entries = [
        {**base_e, "entry_id": e1_id, "module_id": "m03", "entry_type": "E_EMPIRICAL_SOP", "evidence_grade": "E",
         "source_proposal_id": f"PROP-SEED-{h.upper()}-01", "source_mutation_id": f"MUT-SEED-{h.upper()}-01",
         "source_trace_id": f"trc-{h}-m03-01", "ab_verdict": "SIGNIFICANT_WINNER", "lift_pct": "14.6000", "p_value": "0.00820000",
         "title_zh": f"{bp.short_brand_name} 商品卖点前置实测参数（{spec_label}）转化更优",
         "actionable_rule": f"Lead {store.market_code} copy for {hero_sku} with verified {spec_label} and {cert_label} facts.",
         "avoid_rule": "", "tags": ["store-wide", vp.vertical_id, store.market_code.lower(), "verified-spec"]},
        {**base_e, "entry_id": e2_id, "module_id": "m06", "entry_type": "E_EMPIRICAL_SOP", "evidence_grade": "E",
         "source_proposal_id": f"PROP-SEED-{h.upper()}-02", "source_mutation_id": f"MUT-SEED-{h.upper()}-02",
         "source_trace_id": f"trc-{h}-m06-02", "ab_verdict": "SIGNIFICANT_WINNER", "lift_pct": "9.8000", "p_value": "0.01940000",
         "title_zh": f"{bp.short_brand_name} 首屏明示 {store.currency_code} 售后保障与实测规格提升点击",
         "actionable_rule": f"Pair {bp.short_brand_name} above-the-fold copy with {store.currency_code} return clarity and {spec_label}.",
         "avoid_rule": "", "tags": ["store-wide", vp.vertical_id, "pdp-cro"]},
        {**base_e, "entry_id": o1_id, "module_id": "m03", "entry_type": "HUMAN_OVERRIDE_EVAL", "evidence_grade": "R",
         "source_proposal_id": f"PROP-OVR-{h.upper()}-01", "source_mutation_id": None, "source_trace_id": None,
         "ab_verdict": None, "lift_pct": None, "p_value": None,
         "title_zh": f"{bp.short_brand_name} 人工打回规矩：禁用夸大承诺与未核验断言",
         "actionable_rule": f"Keep {bp.short_brand_name} copy anchored to verified {spec_label} data.",
         "avoid_rule": f'Never write "{first_forbidden}" or unverified superlatives in {store.market_code} copy.',
         "tags": ["human-override", "store-wide", f"avoid:{first_forbidden}"]},
    ]
    traces = [
        {**base_t, "trace_id": f"trc-{h}-m03-01", "run_id": f"run-{h}-01", "proposal_id": f"PROP-SEED-{h.upper()}-01",
         "module_id": "m03", "input_tokens": 320, "output_tokens": 148, "cost_usd": "0.001240", "latency_ms": 42,
         "cited_empirical_ids": [e1_id], "human_override_status": "APPROVED"},
        {**base_t, "trace_id": f"trc-{h}-m06-02", "run_id": f"run-{h}-02", "proposal_id": f"PROP-SEED-{h.upper()}-02",
         "module_id": "m06", "input_tokens": 290, "output_tokens": 136, "cost_usd": "0.001120", "latency_ms": 38,
         "cited_empirical_ids": [e2_id], "human_override_status": "NONE"},
    ]
    return {"traces": traces, "entries": entries}


class IntelligenceStore:
    """Dual PG16 (migration 0003 with FORCE RLS) and thread-safe InMemory store."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._mem: dict[tuple[int, str, str], dict[str, list[dict[str, Any]]]] = {}

    def _bucket(self, repo: Any, ctx: RequestTenantStoreContext) -> dict[str, list[dict[str, Any]]]:
        key = (id(repo), ctx.tenant_id, ctx.store_id)
        bucket = self._mem.get(key)
        if bucket is None:
            bucket = _seed_brand_memory_records(ctx)
            self._mem[key] = bucket
        return bucket

    def _try_pg(self, repo: Any, ctx: RequestTenantStoreContext, fn: Any) -> tuple[bool, Any]:
        factory = getattr(repo, "_connection_factory", None)
        if factory is None or not callable(factory):
            return (False, None)
        conn = factory()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                return (True, fn(cur)) if _pg_tables_ready(cur) else (False, None)
        finally:
            conn.close()

    def save_trace(self, repo: Any, ctx: RequestTenantStoreContext, trace: Any) -> dict[str, Any]:
        rec = _normalize_trace(ctx, trace)
        sql = (
            f"INSERT INTO ai_call_traces ({_TRACE_COLS}) VALUES ("
            + ", ".join(["%s"] * 16 + ["%s::jsonb", "%s::jsonb", "%s", "%s", "%s", "%s::timestamptz"])
            + ") ON CONFLICT (tenant_id, store_id, trace_id) DO UPDATE SET "
            "human_override_status = EXCLUDED.human_override_status, human_override_reason = EXCLUDED.human_override_reason"
        )
        params = (
            rec["trace_id"], rec["tenant_id"], rec["store_id"], rec["brand_id"], rec["run_id"],
            rec["waitpoint_id"], rec["proposal_id"], rec["module_id"], rec["provider"], rec["model"],
            rec["prompt_version"], rec["locale"], rec["input_tokens"], rec["output_tokens"],
            Decimal(rec["cost_usd"]), rec["latency_ms"], json.dumps(rec["evidence_grades"], ensure_ascii=False),
            json.dumps(rec["cited_empirical_ids"], ensure_ascii=False), rec["guardrail_verdict"],
            rec["human_override_status"], rec["human_override_reason"], rec["created_at"],
        )
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, params), rec)[1])
        if used_pg:
            return copy.deepcopy(out)
        with self._lock:
            traces = self._bucket(repo, ctx)["traces"]
            traces[:] = [t for t in traces if t["trace_id"] != rec["trace_id"]]
            traces.insert(0, copy.deepcopy(rec))
            return copy.deepcopy(rec)

    def list_traces(self, repo: Any, ctx: RequestTenantStoreContext, *, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(500, int(limit)))
        sql = f"SELECT {_TRACE_COLS} FROM ai_call_traces WHERE tenant_id = %s AND store_id = %s ORDER BY created_at DESC, trace_id DESC LIMIT %s"
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, (ctx.tenant_id, ctx.store_id, safe_limit)), [_row_to_trace(r) for r in cur.fetchall()])[1])
        if used_pg:
            return out
        with self._lock:
            traces = sorted(self._bucket(repo, ctx)["traces"], key=lambda t: (t.get("created_at", ""), t.get("trace_id", "")), reverse=True)
            return copy.deepcopy(traces[:safe_limit])

    def update_traces_human_override(
        self, repo: Any, ctx: RequestTenantStoreContext, *, proposal_id: str, status: str, reason: str,
    ) -> list[str]:
        pid = proposal_id.strip()
        if not pid:
            return []
        sql = "UPDATE ai_call_traces SET human_override_status = %s, human_override_reason = %s WHERE tenant_id = %s AND store_id = %s AND proposal_id = %s RETURNING trace_id"
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, (status, reason, ctx.tenant_id, ctx.store_id, pid)), [str(r[0]) for r in cur.fetchall()])[1])
        if used_pg:
            return out
        with self._lock:
            updated: list[str] = []
            for item in self._bucket(repo, ctx)["traces"]:
                if item.get("proposal_id") == pid:
                    item["human_override_status"], item["human_override_reason"] = status, reason
                    updated.append(str(item["trace_id"]))
            return updated

    def save_empirical_entry(self, repo: Any, ctx: RequestTenantStoreContext, entry: Any) -> dict[str, Any]:
        rec = _normalize_entry(ctx, entry)
        sql = (
            f"INSERT INTO empirical_knowledge_entries ({_ENTRY_COLS}) VALUES ("
            + ", ".join(["%s"] * 17 + ["%s::jsonb", "%s::timestamptz"])
            + ") ON CONFLICT (tenant_id, store_id, entry_id) DO UPDATE SET "
            "title_zh = EXCLUDED.title_zh, actionable_rule = EXCLUDED.actionable_rule, "
            "avoid_rule = EXCLUDED.avoid_rule, tags_json = EXCLUDED.tags_json"
        )
        params = (
            rec["entry_id"], rec["tenant_id"], rec["store_id"], rec["brand_id"], rec["vertical_id"],
            rec["module_id"], rec["entry_type"], rec["evidence_grade"], rec["source_proposal_id"],
            rec["source_mutation_id"], rec["source_trace_id"], rec["ab_verdict"],
            Decimal(rec["lift_pct"]) if rec["lift_pct"] is not None else None,
            Decimal(rec["p_value"]) if rec["p_value"] is not None else None,
            rec["title_zh"], rec["actionable_rule"], rec["avoid_rule"],
            json.dumps(rec["tags"], ensure_ascii=False), rec["created_at"],
        )
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, params), rec)[1])
        if used_pg:
            return copy.deepcopy(out)
        with self._lock:
            entries = self._bucket(repo, ctx)["entries"]
            entries[:] = [e for e in entries if e["entry_id"] != rec["entry_id"]]
            entries.insert(0, copy.deepcopy(rec))
            return copy.deepcopy(rec)

    def list_empirical_entries(
        self, repo: Any, ctx: RequestTenantStoreContext, *,
        module_id: str | None = None, entry_types: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        mod = _opt_str(module_id)
        types_tuple = tuple(str(t).strip() for t in entry_types if str(t).strip()) if entry_types else ()
        clauses, params = ["tenant_id = %s", "store_id = %s"], [ctx.tenant_id, ctx.store_id]
        if mod:
            clauses.append("module_id = %s")
            params.append(mod)
        if types_tuple:
            clauses.append("entry_type = ANY(%s)")
            params.append(list(types_tuple))
        sql = f"SELECT {_ENTRY_COLS} FROM empirical_knowledge_entries WHERE {' AND '.join(clauses)} ORDER BY created_at DESC, entry_id DESC"
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, tuple(params)), [_row_to_entry(r) for r in cur.fetchall()])[1])
        if used_pg:
            return out
        with self._lock:
            allowed = set(types_tuple)
            entries = [e for e in self._bucket(repo, ctx)["entries"] if (not mod or e.get("module_id") == mod) and (not allowed or e.get("entry_type") in allowed)]
            entries.sort(key=lambda e: (e.get("created_at", ""), e.get("entry_id", "")), reverse=True)
            return copy.deepcopy(entries)

    def _sum_spent_since(self, repo: Any, ctx: RequestTenantStoreContext, since_utc: datetime) -> Decimal:
        sql = "SELECT COALESCE(SUM(cost_usd), 0) FROM ai_call_traces WHERE tenant_id = %s AND store_id = %s AND created_at >= %s::timestamptz"
        used_pg, out = self._try_pg(repo, ctx, lambda cur: (cur.execute(sql, (ctx.tenant_id, ctx.store_id, since_utc.isoformat())), _to_dec((cur.fetchone() or [_ZERO])[0]).quantize(_SIX_DP))[1])
        if used_pg:
            return out
        with self._lock:
            total = sum((_to_dec(t.get("cost_usd")) for t in self._bucket(repo, ctx)["traces"] if _parse_iso(t.get("created_at")) >= since_utc), _ZERO)
            return total.quantize(_SIX_DP)

    def get_spent_today_usd(self, repo: Any, ctx: RequestTenantStoreContext) -> Decimal:
        return self._sum_spent_since(repo, ctx, _utc_now().replace(hour=0, minute=0, second=0, microsecond=0))

    def get_spent_month_usd(self, repo: Any, ctx: RequestTenantStoreContext) -> Decimal:
        return self._sum_spent_since(repo, ctx, _utc_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0))


DEFAULT_INTELLIGENCE_STORE = IntelligenceStore()

__all__ = ["DEFAULT_INTELLIGENCE_STORE", "IntelligenceStore"]
