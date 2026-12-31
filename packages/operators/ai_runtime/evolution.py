"""实验复核蒸馏与人工打回反回归演进引擎（品牌与店铺强隔离）。"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..visual_theme_ops.ab_stats import AbExperimentEvaluation, evaluate_ab_experiment
else:
    from visual_theme_ops.ab_stats import AbExperimentEvaluation, evaluate_ab_experiment

from .providers import parse_finite_decimal

_LIFT_QUANT = Decimal("0.0001")
_PVAL_QUANT = Decimal("0.00000001")
_MODULE_PATTERN = r"^m(?:0[0-9]|10|9[0-2])$"
_QUOTED_RE = re.compile(
    r"「([^」]{2,80})」|『([^』]{2,80})』|\"([^\"]{2,80})\"|'([^']{2,80})'|“([^”]{2,80})”|`([^`]{2,80})`"
)
_EXPLICIT_FORBID_RE = re.compile(
    r"(?:禁用(?:词|措辞|表达|短语)?|禁止(?:出现|使用))[:：]\s*([^，。；;,\n]{2,60})"
)


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _dedupe_tags(tags: Iterable[str]) -> tuple[str, ...]:
    seen: list[str] = []
    for raw in tags:
        cleaned = str(raw).strip()
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return tuple(seen)


def _extract_quoted_phrases(text: str) -> list[str]:
    found: list[str] = []
    for match in _QUOTED_RE.finditer(text):
        phrase = next((grp for grp in match.groups() if grp), "").strip()
        if phrase and phrase not in found:
            found.append(phrase)
    for match in _EXPLICIT_FORBID_RE.finditer(text):
        phrase = match.group(1).strip().strip("\"'「」『』`")
        if phrase and phrase not in found:
            found.append(phrase)
    return found


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class EmpiricalEntryRecord(_StrictModel):
    """Table 11 empirical_knowledge_entries 对应的单条实证经验/避坑/人工打回契约。"""

    entry_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    vertical_id: str = Field(default="general", min_length=1)
    module_id: str = Field(pattern=_MODULE_PATTERN)
    entry_type: Literal["E_EMPIRICAL_SOP", "AVOID_PATTERN", "HUMAN_OVERRIDE_EVAL"]
    evidence_grade: Literal["E", "R"] = "E"
    source_proposal_id: str | None = None
    source_mutation_id: str | None = None
    source_trace_id: str | None = None
    ab_verdict: str | None = None
    lift_pct: Decimal | None = None
    p_value: Decimal | None = None
    title_zh: str = Field(min_length=1)
    actionable_rule: str = ""
    avoid_rule: str = ""
    tags: tuple[str, ...] = ()
    created_at: str = Field(min_length=1)

    @field_validator("source_proposal_id", "source_mutation_id", "source_trace_id", "ab_verdict", mode="before")
    @classmethod
    def _val_opt_str(cls, value: Any) -> str | None:
        return clean_optional_str(value)

    @field_validator("lift_pct", mode="before")
    @classmethod
    def _val_lift(cls, value: Any) -> Decimal | None:
        return None if value is None else parse_finite_decimal(value, "lift_pct").quantize(_LIFT_QUANT, rounding=ROUND_HALF_UP)

    @field_validator("p_value", mode="before")
    @classmethod
    def _val_p_value(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        dec = parse_finite_decimal(value, "p_value")
        if dec < Decimal("0") or dec > Decimal("1"):
            raise ValueError("p_value must be within [0, 1]")
        return dec.quantize(_PVAL_QUANT, rounding=ROUND_HALF_UP)

    @field_validator("tags", mode="before")
    @classmethod
    def _val_tags(cls, value: Any) -> tuple[str, ...]:
        return () if value is None else _dedupe_tags([value] if isinstance(value, str) else value)

    @model_validator(mode="after")
    def _val_non_empty_rule(self) -> EmpiricalEntryRecord:
        if not self.actionable_rule.strip() and not self.avoid_rule.strip():
            raise ValueError("Either actionable_rule or avoid_rule must be non-blank")
        return self

    def to_storage_dict(self) -> dict[str, Any]:
        """导出与 PG16 Table 11 列名严格一致的 JSON 安全字典。"""
        return {
            "entry_id": self.entry_id, "tenant_id": self.tenant_id, "store_id": self.store_id,
            "brand_id": self.brand_id, "vertical_id": self.vertical_id, "module_id": self.module_id,
            "entry_type": self.entry_type, "evidence_grade": self.evidence_grade,
            "source_proposal_id": self.source_proposal_id, "source_mutation_id": self.source_mutation_id,
            "source_trace_id": self.source_trace_id, "ab_verdict": self.ab_verdict,
            "lift_pct": str(self.lift_pct) if self.lift_pct is not None else None,
            "p_value": str(self.p_value) if self.p_value is not None else None,
            "title_zh": self.title_zh, "actionable_rule": self.actionable_rule,
            "avoid_rule": self.avoid_rule, "tags_json": list(self.tags), "created_at": self.created_at,
        }

    @classmethod
    def from_storage_dict(cls, raw: Mapping[str, Any]) -> EmpiricalEntryRecord:
        data = dict(raw)
        if "tags_json" in data and "tags" not in data:
            data["tags"] = data.pop("tags_json")
        else:
            data.pop("tags_json", None)
        return cls.model_validate(data)


def distill_empirical_entry(
    *,
    tenant_id: str,
    store_id: str,
    brand_id: str,
    vertical_id: str = "general",
    module_id: str = "m06",
    entry_type: Literal["E_EMPIRICAL_SOP", "AVOID_PATTERN"] = "E_EMPIRICAL_SOP",
    evidence_grade: Literal["E", "R"] = "E",
    title_zh: str,
    actionable_rule: str = "",
    avoid_rule: str = "",
    source_proposal_id: str | None = None,
    source_mutation_id: str | None = None,
    source_trace_id: str | None = None,
    ab_verdict: str | None = None,
    lift_pct: Decimal | float | str | None = None,
    p_value: Decimal | float | str | None = None,
    tags: Iterable[str] = (),
    entry_id: str | None = None,
    created_at: str | None = None,
) -> EmpiricalEntryRecord:
    """构造一条经过校验的实证经验（E_EMPIRICAL_SOP）或避坑规则（AVOID_PATTERN）。"""
    prefix = "EMP" if entry_type == "E_EMPIRICAL_SOP" else "AVD"
    act, avd = actionable_rule.strip(), avoid_rule.strip()
    if not act and not avd:
        act, avd = (title_zh.strip(), "") if entry_type == "E_EMPIRICAL_SOP" else ("", title_zh.strip())
    return EmpiricalEntryRecord(
        entry_id=(entry_id or "").strip() or f"{prefix}-{uuid.uuid4().hex[:10].upper()}",
        tenant_id=tenant_id, store_id=store_id, brand_id=brand_id, vertical_id=vertical_id,
        module_id=module_id, entry_type=entry_type, evidence_grade=evidence_grade,
        source_proposal_id=source_proposal_id, source_mutation_id=source_mutation_id,
        source_trace_id=source_trace_id, ab_verdict=ab_verdict, lift_pct=lift_pct, p_value=p_value,
        title_zh=title_zh, actionable_rule=act, avoid_rule=avd,
        tags=_dedupe_tags(tags), created_at=(created_at or "").strip() or utc_iso(),
    )


def distill_human_override_entry(
    *,
    tenant_id: str,
    store_id: str,
    brand_id: str,
    vertical_id: str = "general",
    module_id: str = "m03",
    proposal_id: str,
    proposal_title: str,
    reject_mode: Literal["REJECT", "RETURN_FOR_REWRITE"],
    comment: str,
    source_trace_id: str | None = None,
    forbidden_phrase: str | None = None,
    created_at: str | None = None,
) -> EmpiricalEntryRecord:
    """将人工驳回或退回重写意见蒸馏为可反回归的 HUMAN_OVERRIDE_EVAL 记录。"""
    cleaned_comment = comment.strip() or f"人工{reject_mode}该提案，要求遵循店铺既有风格规范"
    cleaned_phrase = (forbidden_phrase or "").strip()
    phrases: list[str] = [cleaned_phrase] if cleaned_phrase else []
    for quoted in _extract_quoted_phrases(cleaned_comment):
        if quoted.lower() not in {p.lower() for p in phrases}:
            phrases.append(quoted)
    tags = ["human-override", reject_mode.lower(), "store-wide", *(f"avoid:{p}" for p in phrases)]
    prefix = "人工退回重写规矩" if reject_mode == "RETURN_FOR_REWRITE" else "人工打回规矩"
    avoid_rule = (
        f"禁止使用「{cleaned_phrase}」；审核意见：{cleaned_comment}"
        if cleaned_phrase
        else f"遵循人工打回约束：{cleaned_comment}"
    )
    return EmpiricalEntryRecord(
        entry_id=f"OVR-{uuid.uuid4().hex[:10].upper()}",
        tenant_id=tenant_id, store_id=store_id, brand_id=brand_id, vertical_id=vertical_id,
        module_id=module_id, entry_type="HUMAN_OVERRIDE_EVAL", evidence_grade="R",
        source_proposal_id=proposal_id, source_trace_id=source_trace_id,
        title_zh=f"{prefix}：{proposal_title.strip()}",
        actionable_rule=f"按退回意见调整表达：{cleaned_comment}" if reject_mode == "RETURN_FOR_REWRITE" else "",
        avoid_rule=avoid_rule, tags=_dedupe_tags(tags),
        created_at=(created_at or "").strip() or utc_iso(),
    )


def evaluate_reverify_ab_and_distill(
    *,
    tenant_id: str,
    store_id: str,
    brand_id: str,
    vertical_id: str = "general",
    module_id: str = "m06",
    proposal_id: str,
    mutation_id: str | None = None,
    title: str,
    sku: str,
    ab_experiment: Mapping[str, Any],
    actionable_rule: str | None = None,
    avoid_rule: str | None = None,
) -> tuple[AbExperimentEvaluation, EmpiricalEntryRecord | None]:
    """执行 A/B 显著性与 SRM 守护；SRM 异常零写入，显著胜出/负向分别蒸馏经验或避坑。"""
    payload = dict(ab_experiment)
    payload.setdefault("tenant_id", tenant_id)
    payload.setdefault("store_id", store_id)
    payload.setdefault("experiment_id", f"EXP-{proposal_id}")
    ab_eval = evaluate_ab_experiment(payload)
    if ab_eval.verdict == "SRM_DETECTED_INVALID":
        return ab_eval, None

    lift_raw = ab_eval.relative_lift_pct if ab_eval.relative_lift_pct is not None else round(ab_eval.absolute_lift * 100.0, 4)
    lift_dec = Decimal(str(lift_raw)).quantize(_LIFT_QUANT, rounding=ROUND_HALF_UP)
    pval_dec = Decimal(str(min(max(ab_eval.p_value, 0.0), 1.0))).quantize(_PVAL_QUANT, rounding=ROUND_HALF_UP)

    if ab_eval.verdict == "SIGNIFICANT_WINNER":
        rule = (actionable_rule or "").strip() or f"{sku} 采用「{title}」显著胜出（相对提升 {lift_dec}%），同类优化优先沿用。"
        return ab_eval, distill_empirical_entry(
            tenant_id=tenant_id, store_id=store_id, brand_id=brand_id, vertical_id=vertical_id,
            module_id=module_id, entry_type="E_EMPIRICAL_SOP", source_proposal_id=proposal_id,
            source_mutation_id=mutation_id, ab_verdict=ab_eval.verdict, lift_pct=lift_dec, p_value=pval_dec,
            title_zh=f"{sku} 实测胜出经验：{title}", actionable_rule=rule,
            tags=("ab-winner", "store-wide", f"sku:{sku}"),
        )

    if ab_eval.verdict == "SIGNIFICANT_LOSER_STOP":
        avoid = (avoid_rule or "").strip() or f"避免在 {sku} 重复「{title}」改动（A/B 显著负向 {lift_dec}%）。"
        return ab_eval, distill_empirical_entry(
            tenant_id=tenant_id, store_id=store_id, brand_id=brand_id, vertical_id=vertical_id,
            module_id=module_id, entry_type="AVOID_PATTERN", source_proposal_id=proposal_id,
            source_mutation_id=mutation_id, ab_verdict=ab_eval.verdict, lift_pct=lift_dec, p_value=pval_dec,
            title_zh=f"{sku} 实测变差避坑：{title}", avoid_rule=avoid,
            tags=("ab-loser", "store-wide", f"sku:{sku}"),
        )

    return ab_eval, None


def resolve_reverify_ab_for_item(
    *,
    item: Any,
    obs: Any,
    brand_id: str,
    vertical_id: str,
    degraded: bool,
) -> tuple[str | None, dict[str, Any] | None, dict[str, Any] | None]:
    """编排器延迟复核 A/B 裁决与经验/避坑蒸馏委派入口。"""
    if obs.ab_experiment is None:
        return None, None, None
    ab_eval, distilled = evaluate_reverify_ab_and_distill(
        tenant_id=item.tenant_id, store_id=item.store_id, brand_id=brand_id,
        vertical_id=vertical_id, module_id=item.module_id, proposal_id=item.proposal_id,
        mutation_id=item.mutation_id, title=item.title, sku=item.sku,
        ab_experiment=obs.ab_experiment, actionable_rule=obs.actionable_rule, avoid_rule=obs.avoid_rule,
    )
    ab_dict = ab_eval.model_dump(mode="json")
    if ab_eval.verdict == "SRM_DETECTED_INVALID":
        return ab_eval.verdict, ab_dict, None
    if (degraded or ab_eval.verdict == "SIGNIFICANT_LOSER_STOP") and (
        distilled is None or distilled.entry_type != "AVOID_PATTERN"
    ):
        distilled = distill_empirical_entry(
            tenant_id=item.tenant_id, store_id=item.store_id, brand_id=brand_id,
            vertical_id=vertical_id, module_id=item.module_id, entry_type="AVOID_PATTERN",
            source_proposal_id=item.proposal_id, source_mutation_id=item.mutation_id,
            ab_verdict=ab_eval.verdict, title_zh=f"{item.sku} 实测变差避坑：{item.title}",
            avoid_rule=(obs.avoid_rule or "").strip() or f"避免在 {item.sku} 重复「{item.title}」变差改动。",
            tags=("ab-loser", "store-wide", f"sku:{item.sku}"),
        )
    return ab_eval.verdict, ab_dict, (distilled.to_storage_dict() if distilled is not None else None)


def extract_avoid_terms_from_entries(entries: Iterable[EmpiricalEntryRecord]) -> tuple[str, ...]:
    """从 HUMAN_OVERRIDE_EVAL 与 AVOID_PATTERN 提取应由 Guardrail 3 拦截的禁用词。"""
    terms: list[str] = []
    seen: set[str] = set()
    for raw_entry in entries:
        entry = raw_entry if isinstance(raw_entry, EmpiricalEntryRecord) else EmpiricalEntryRecord.from_storage_dict(raw_entry)
        if entry.entry_type not in ("HUMAN_OVERRIDE_EVAL", "AVOID_PATTERN"):
            continue
        candidates = [tag.split(":", 1)[1] for tag in entry.tags if tag.lower().startswith(("avoid:", "forbid:"))]
        if entry.avoid_rule:
            candidates.extend(_extract_quoted_phrases(entry.avoid_rule))
        for raw_term in candidates:
            cleaned = raw_term.strip()
            if len(cleaned) >= 2 and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                terms.append(cleaned)
    return tuple(terms)


def export_override_eval_cases(
    entries: Iterable[EmpiricalEntryRecord | Mapping[str, Any]],
    *,
    brand_id: str,
    module_id: str | None = None,
) -> list[dict[str, Any]]:
    """按 brand_id（及可选 module_id）严格导出 HUMAN_OVERRIDE_EVAL 回归评测集。"""
    target_brand = brand_id.strip()
    target_module = module_id.strip() if isinstance(module_id, str) and module_id.strip() else None
    matched = [
        entry
        for raw in entries
        if (entry := raw if isinstance(raw, EmpiricalEntryRecord) else EmpiricalEntryRecord.from_storage_dict(raw)).entry_type
        == "HUMAN_OVERRIDE_EVAL"
        and entry.brand_id == target_brand
        and (target_module is None or entry.module_id == target_module)
    ]
    matched.sort(key=lambda item: (item.created_at, item.entry_id))
    return [
        {
            "case_id": f"eval-{e.entry_id.lower()}", "entry_id": e.entry_id,
            "brand_id": e.brand_id, "store_id": e.store_id, "module_id": e.module_id,
            "source_proposal_id": e.source_proposal_id, "source_trace_id": e.source_trace_id,
            "title_zh": e.title_zh, "expected_guardrail_verdict": "BLOCKED_NATIVE_QUALITY",
            "forbidden_terms": list(extract_avoid_terms_from_entries((e,))),
            "avoid_rule": e.avoid_rule, "actionable_rule": e.actionable_rule,
            "tags": list(e.tags), "created_at": e.created_at,
        }
        for e in matched
    ]


__all__ = [
    "EmpiricalEntryRecord", "clean_optional_str", "distill_empirical_entry",
    "distill_human_override_entry", "evaluate_reverify_ab_and_distill",
    "export_override_eval_cases", "extract_avoid_terms_from_entries",
    "resolve_reverify_ab_for_item", "utc_iso",
]
