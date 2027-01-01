"""纯标准库 A/B 实验统计显著性与样本比例失衡（SRM）守护算子（m06）。"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if __package__ and "." in __package__:
    from ..base import validate_operator_input
else:
    from base import validate_operator_input

SRM_P_VALUE_CUTOFF = 0.001
_Z_95 = 1.959963984540054

AbVerdict = Literal[
    "SRM_DETECTED_INVALID",
    "SIGNIFICANT_WINNER",
    "SIGNIFICANT_LOSER_STOP",
    "UNDERPOWERED_WAIT",
    "INCONCLUSIVE_NO_SIGNIFICANCE",
]


def _parse_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value


def _parse_finite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be numeric, not bool")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field_name} must be finite")
    return result


def _norm_ppf(p: float) -> float:
    """Acklam 有理逼近求解标准正态分布分位数（纯标准库，精度 ~1e-9）。"""
    if p <= 0.0 or p >= 1.0:
        raise ValueError("probability for norm_ppf must lie strictly in (0, 1)")
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        return num / den
    if p <= p_high:
        q = p - 0.5
        r = q * q
        num = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        den = (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
    den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    return num / den


def _chi2_1df_survival(chi2_stat: float) -> float:
    """1 自由度卡方分布精确生存函数：P(X^2_1 >= x) = erfc(sqrt(x / 2))。"""
    if chi2_stat <= 0.0:
        return 1.0
    return math.erfc(math.sqrt(chi2_stat / 2.0))


def _min_sample_size_per_arm(
    baseline_rate: float,
    mde_relative: float,
    alpha: float,
    power: float,
) -> int:
    p0 = min(max(baseline_rate, 0.001), 0.999)
    p1 = min(max(p0 * (1.0 + mde_relative), 0.0015), 0.9995)
    delta = abs(p1 - p0)
    if delta <= 1e-9:
        return 10_000_000
    z_alpha = _norm_ppf(1.0 - alpha / 2.0)
    z_beta = _norm_ppf(power)
    p_bar = 0.5 * (p0 + p1)
    term_null = z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
    term_alt = z_beta * math.sqrt(p0 * (1.0 - p0) + p1 * (1.0 - p1))
    n_exact = ((term_null + term_alt) / delta) ** 2
    return max(1, int(math.ceil(n_exact)))


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class AbExperimentInput(_StrictModel):
    """两臂 A/B 转化率实验评估输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    experiment_id: str = Field(min_length=1)
    control_visitors: int = Field(gt=0)
    control_conversions: int = Field(ge=0)
    variant_visitors: int = Field(gt=0)
    variant_conversions: int = Field(ge=0)
    expected_variant_traffic_share: float = Field(default=0.5, gt=0.0, lt=1.0)
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    mde_relative: float = Field(default=0.10, gt=0.0, lt=5.0)
    statistical_power: float = Field(default=0.80, gt=0.5, lt=0.9999)

    @field_validator(
        "control_visitors",
        "control_conversions",
        "variant_visitors",
        "variant_conversions",
        mode="before",
    )
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return _parse_strict_int(value, str(info.field_name))

    @field_validator(
        "expected_variant_traffic_share",
        "alpha",
        "mde_relative",
        "statistical_power",
        mode="before",
    )
    @classmethod
    def _val_floats(cls, value: Any, info: Any) -> float:
        return _parse_finite_float(value, str(info.field_name))

    @model_validator(mode="after")
    def _val_conversion_bounds(self) -> AbExperimentInput:
        if self.control_conversions > self.control_visitors:
            raise ValueError("control_conversions cannot exceed control_visitors")
        if self.variant_conversions > self.variant_visitors:
            raise ValueError("variant_conversions cannot exceed variant_visitors")
        return self


class AbExperimentEvaluation(_StrictModel):
    """A/B 实验统计检验与分流健康度输出。"""

    tenant_id: str
    store_id: str
    experiment_id: str
    is_valid: bool
    srm_detected: bool
    srm_chi2: float
    srm_p_value: float
    observed_variant_traffic_share: float
    expected_variant_traffic_share: float
    control_cvr: float
    variant_cvr: float
    absolute_lift: float
    relative_lift_pct: float | None
    z_score: float
    p_value: float
    ci95_low: float
    ci95_high: float
    min_sample_size_per_arm: int
    is_powered: bool
    verdict: AbVerdict
    summary_plain: str


def evaluate_ab_experiment(
    raw_input: AbExperimentInput | dict[str, Any],
) -> AbExperimentEvaluation:
    """先执行 1-df 卡方分流偏差（SRM）守护，再计算双比例 Z 检验、95% 置信区间与最小样本量。"""
    data = validate_operator_input(AbExperimentInput, raw_input)

    n_c = data.control_visitors
    n_v = data.variant_visitors
    conv_c = data.control_conversions
    conv_v = data.variant_conversions
    total_n = n_c + n_v

    exp_v = total_n * data.expected_variant_traffic_share
    exp_c = total_n * (1.0 - data.expected_variant_traffic_share)
    srm_chi2 = ((n_v - exp_v) ** 2) / exp_v + ((n_c - exp_c) ** 2) / exp_c
    srm_p_value = _chi2_1df_survival(srm_chi2)
    observed_share = n_v / total_n
    srm_detected = srm_p_value < SRM_P_VALUE_CUTOFF

    control_cvr = conv_c / n_c
    variant_cvr = conv_v / n_v
    abs_lift = variant_cvr - control_cvr
    relative_lift_pct = (
        round((abs_lift / control_cvr) * 100.0, 2) if control_cvr > 0.0 else None
    )

    p_pool = (conv_c + conv_v) / total_n
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_c + 1.0 / n_v))
    z_score = (abs_lift / se_pool) if se_pool > 0.0 else 0.0
    p_value = math.erfc(abs(z_score) / math.sqrt(2.0))

    se_unpooled = math.sqrt(
        (control_cvr * (1.0 - control_cvr)) / n_c
        + (variant_cvr * (1.0 - variant_cvr)) / n_v
    )
    ci95_low = abs_lift - _Z_95 * se_unpooled
    ci95_high = abs_lift + _Z_95 * se_unpooled

    baseline = control_cvr if 0.0 < control_cvr < 1.0 else (p_pool if 0.0 < p_pool < 1.0 else 0.02)
    min_n = _min_sample_size_per_arm(
        baseline,
        data.mde_relative,
        data.alpha,
        data.statistical_power,
    )
    is_powered = n_c >= min_n and n_v >= min_n

    if srm_detected:
        is_valid = False
        verdict: AbVerdict = "SRM_DETECTED_INVALID"
        summary = (
            f"实验 {data.experiment_id} 检测到严重流量分流偏差（实验组占比 {observed_share * 100:.2f}%，"
            f"预期 {data.expected_variant_traffic_share * 100:.1f}%），结果作废，请先排查埋点与分流配置。"
        )
    else:
        is_valid = True
        if p_value < data.alpha and variant_cvr > control_cvr:
            verdict = "SIGNIFICANT_WINNER"
            lift_txt = f"+{relative_lift_pct:.2f}%" if relative_lift_pct is not None else "显著提升"
            summary = (
                f"实验 {data.experiment_id} 分流健康且实验组显著胜出（转化率 {variant_cvr * 100:.2f}% vs "
                f"对照组 {control_cvr * 100:.2f}%，相对提升 {lift_txt}，p={p_value:.4f}），可推进全量上线。"
            )
        elif p_value < data.alpha and variant_cvr < control_cvr:
            verdict = "SIGNIFICANT_LOSER_STOP"
            lift_txt = f"{relative_lift_pct:.2f}%" if relative_lift_pct is not None else "显著下滑"
            summary = (
                f"实验 {data.experiment_id} 实验组显著负向（转化率 {variant_cvr * 100:.2f}% vs "
                f"对照组 {control_cvr * 100:.2f}%，相对变化 {lift_txt}，p={p_value:.4f}），建议立即止损下线。"
            )
        elif not is_powered:
            verdict = "UNDERPOWERED_WAIT"
            summary = (
                f"实验 {data.experiment_id} 分流正常但样本量不足（当前最小臂 {min(n_c, n_v)}，"
                f"目标每臂至少 {min_n} 访客），请继续积累流量切勿提前拍板。"
            )
        else:
            verdict = "INCONCLUSIVE_NO_SIGNIFICANCE"
            summary = (
                f"实验 {data.experiment_id} 已达目标样本量（每臂 >= {min_n}），"
                f"但两组转化率无统计显著差异（p={p_value:.4f}），建议保持原版或迭代新方案。"
            )

    return AbExperimentEvaluation(
        tenant_id=data.tenant_id,
        store_id=data.store_id,
        experiment_id=data.experiment_id,
        is_valid=is_valid,
        srm_detected=srm_detected,
        srm_chi2=round(srm_chi2, 6),
        srm_p_value=srm_p_value,
        observed_variant_traffic_share=round(observed_share, 6),
        expected_variant_traffic_share=data.expected_variant_traffic_share,
        control_cvr=round(control_cvr, 6),
        variant_cvr=round(variant_cvr, 6),
        absolute_lift=round(abs_lift, 6),
        relative_lift_pct=relative_lift_pct,
        z_score=round(z_score, 6),
        p_value=p_value,
        ci95_low=round(ci95_low, 6),
        ci95_high=round(ci95_high, 6),
        min_sample_size_per_arm=min_n,
        is_powered=is_powered,
        verdict=verdict,
        summary_plain=summary,
    )


__all__ = [
    "AbExperimentEvaluation",
    "AbExperimentInput",
    "AbVerdict",
    "SRM_P_VALUE_CUTOFF",
    "evaluate_ab_experiment",
]
