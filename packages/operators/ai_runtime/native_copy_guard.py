"""多语种母语文案质量守护（翻译腔、医疗绝对化禁用词与垂直/店铺边界检查）。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class NativeCopyIssue(_StrictModel):
    """单条母语表达或违规措辞缺陷记录。"""

    code: str = Field(min_length=1)
    locale: str = Field(min_length=2)
    matched_text: str = Field(min_length=1)
    suggestion_plain: str = Field(min_length=1)


class NativeCopyCheckResult(_StrictModel):
    """母语文案校验聚合结论。"""

    passed: bool
    locale: str = Field(min_length=2)
    issues: tuple[NativeCopyIssue, ...] = ()
    summary_plain: str = Field(min_length=1)


_TRANSLATIONESE_PATTERNS: dict[str, tuple[tuple[str, str], ...]] = {
    "en-US": (
        ("rest assured to buy", "替换为地道英文表达，如 'Backed by verified specs and support'"),
        ("very humanized design", "替换为具体易用性描述，避免中式直译 'humanized'"),
        ("humanized design", "替换为具体人体工学或使用场景描述"),
        ("give you a different experience", "替换为具体可验证体验收益，避免空泛直译"),
        ("factory direct", "替换为具体品质控管或售后保障说明"),
        ("welcome to consult customer service", "替换为自然英文引导，如 'Questions? Contact our support team'"),
        ("solve your pain point", "替换为具体使用场景改善，避免营销黑话直译"),
        ("high quality and low price", "替换为具体材质规格与透明定价说明"),
        ("dear friend", "移除中式客套称呼，使用地道品牌语态"),
    ),
    "de-DE": (
        ("kaufen sie mit vertrauen", "替换为地道德语表达，如 'Mit geprüften Angaben klar entscheiden'"),
        ("sehr humanisiertes design", "替换为具体人体工学与细节说明，避免生硬直译"),
        ("humanisiertes design", "替换为地道德语设计表述，如 'ergonomisch durchdacht'"),
        ("fabrikdirekt", "替换为具体品控或直供保障说明"),
        ("lösen sie ihren schmerzpunkt", "替换为具体日常痛点场景，避免直译 'Schmerzpunkt'"),
        ("willkommen zum kauf", "替换为自然德语行动号召，如 'Jetzt Details vergleichen'"),
    ),
    "fr-FR": (
        ("conception très humanisée", "替换为地道法语表达，如 'conception ergonomique au quotidien'"),
        ("design très humanisé", "替换为具体人体工学与舒适细节"),
        ("achetez en toute confiance", "替换为具体质保或核验规格说明，避免模板直译"),
        ("direct d'usine", "替换为具体制造标准与质检依据"),
        ("résoudre votre point douloureux", "替换为具体使用场景改善，避免直译 'point douloureux'"),
        ("bienvenue pour consulter", "替换为自然法语客服引导"),
    ),
    "zh-CN": (
        ("该产品被设计用于", "改为主动自然中文，如 '面向日常高频场景打造'"),
        ("点击这里为了购买", "改为自然中文行动指引，如 '立即查看规格并选购'"),
        ("非常人性化的解决方案为了您", "改为自然中文表达，如 '更顺手的日常体验'"),
        ("给你一个不同的体验", "替换为具体可验证的体验变化"),
    ),
}

_UNIVERSAL_FORBIDDEN_CLAIMS: tuple[tuple[str, str], ...] = (
    ("clinically proven to cure", "严禁医疗治愈宣称，仅可陈述经核验的合规参数"),
    ("guaranteed cure", "严禁保证治愈宣称"),
    ("100% cure", "严禁百分百治愈宣称"),
    ("no. 1 in the world", "严禁无权威依据的世界第一绝对化宣称"),
    ("number 1 in the world", "严禁无权威依据的世界第一绝对化宣称"),
    ("根治", "严禁医疗根治类违规宣称"),
    ("包治", "严禁医疗包治类违规宣称"),
    ("医学证明治愈", "严禁未经法定批准的医学治愈宣称"),
    ("全球第一", "严禁绝对化排名宣称"),
)


def _normalize_locale(locale: str) -> str:
    raw = (locale or "en-US").strip()
    lower = raw.lower()
    if lower.startswith("de"):
        return "de-DE"
    if lower.startswith("fr"):
        return "fr-FR"
    if lower.startswith("zh"):
        return "zh-CN"
    if lower.startswith("en"):
        return "en-US"
    return raw or "en-US"


def _extract_vertical_forbidden_terms(vertical_pack: Any | None) -> tuple[str, ...]:
    if vertical_pack is None:
        return ()
    profile = (
        vertical_pack.get("compliance_profile")
        if isinstance(vertical_pack, Mapping)
        else getattr(vertical_pack, "compliance_profile", None)
    )
    if profile is None:
        return ()
    terms = (
        profile.get("forbidden_claim_terms")
        if isinstance(profile, Mapping)
        else getattr(profile, "forbidden_claim_terms", None)
    )
    if not terms:
        return ()
    result: list[str] = []
    for item in terms:
        cleaned = str(item).strip()
        if cleaned:
            result.append(cleaned)
    return tuple(result)


def inspect_native_copy(
    text: str,
    *,
    locale: str = "en-US",
    vertical_pack: Any | None = None,
    extra_forbidden_terms: Iterable[str] = (),
) -> NativeCopyCheckResult:
    """检查候选文案是否含翻译腔、通用绝对化医疗词、行业禁词或本店人工禁用词。"""
    resolved_locale = _normalize_locale(locale)
    cleaned = text.strip() if isinstance(text, str) else ""
    if not cleaned:
        issue = NativeCopyIssue(
            code="EMPTY_COPY",
            locale=resolved_locale,
            matched_text="<empty>",
            suggestion_plain="候选文案为空，请补充已核验事实后再生成。",
        )
        return NativeCopyCheckResult(
            passed=False,
            locale=resolved_locale,
            issues=(issue,),
            summary_plain="候选文案为空，未通过母语质量守护。",
        )

    lowered = cleaned.lower()
    issues: list[NativeCopyIssue] = []
    seen: set[tuple[str, str]] = set()

    def _add_issue(code: str, matched: str, suggestion: str) -> None:
        key = (code, matched.lower())
        if key in seen:
            return
        seen.add(key)
        issues.append(
            NativeCopyIssue(
                code=code,
                locale=resolved_locale,
                matched_text=matched,
                suggestion_plain=suggestion,
            )
        )

    locale_code = f"TRANSLATIONESE_{resolved_locale.split('-', 1)[0].upper()}"
    for phrase, suggestion in _TRANSLATIONESE_PATTERNS.get(resolved_locale, ()):
        if phrase in lowered:
            _add_issue(locale_code, phrase, suggestion)

    for term, suggestion in _UNIVERSAL_FORBIDDEN_CLAIMS:
        if term.lower() in lowered:
            _add_issue("FORBIDDEN_UNIVERSAL_CLAIM", term, suggestion)

    for term in _extract_vertical_forbidden_terms(vertical_pack):
        if term.lower() in lowered:
            _add_issue(
                "FORBIDDEN_VERTICAL_CLAIM",
                term,
                f"命中行业合规禁词「{term}」，请改用经核验的客观参数描述。",
            )

    for raw_term in extra_forbidden_terms:
        term = str(raw_term).strip()
        if term and term.lower() in lowered:
            _add_issue(
                "FORBIDDEN_STORE_BOUNDARY",
                term,
                f"命中本店人工打回或历史避坑禁词「{term}」，禁止再次出现。",
            )

    if not issues:
        return NativeCopyCheckResult(
            passed=True,
            locale=resolved_locale,
            issues=(),
            summary_plain=f"母语表达与合规措辞校验通过（{resolved_locale}）。",
        )

    sample = "、".join(item.matched_text for item in issues[:3])
    return NativeCopyCheckResult(
        passed=False,
        locale=resolved_locale,
        issues=tuple(issues),
        summary_plain=f"检测到 {len(issues)} 处翻译腔或禁用措辞（{sample}），已阻断放行。",
    )


__all__ = [
    "NativeCopyCheckResult",
    "NativeCopyIssue",
    "inspect_native_copy",
]
