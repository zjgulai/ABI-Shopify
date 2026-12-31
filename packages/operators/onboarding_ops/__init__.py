"""Public exports for m00 smart onboarding profile activation operator."""

from __future__ import annotations

from .engine import (
    AutonomyPreference,
    BusinessModel,
    DEFAULT_FALLBACK_CM3_FLOOR,
    DEFAULT_FALLBACK_CM3_FLOOR_PCT,
    GUARDRAILED_L3_ALLOWLIST,
    OnboardingActivationPlan,
    OnboardingModuleRecommendation,
    OnboardingProfileInput,
    RoutineActivationDecision,
    StoreStage,
    compute_onboarding_activation_plan,
)
from .operator import SmartOnboardingOperator

__all__ = [
    "AutonomyPreference",
    "BusinessModel",
    "DEFAULT_FALLBACK_CM3_FLOOR",
    "DEFAULT_FALLBACK_CM3_FLOOR_PCT",
    "GUARDRAILED_L3_ALLOWLIST",
    "OnboardingActivationPlan",
    "OnboardingModuleRecommendation",
    "OnboardingProfileInput",
    "RoutineActivationDecision",
    "SmartOnboardingOperator",
    "StoreStage",
    "compute_onboarding_activation_plan",
]
