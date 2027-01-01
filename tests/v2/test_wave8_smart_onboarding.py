"""Wave 8 tests: m00 3-question Smart Onboarding engine, operator, and Control Plane API isolation."""

from __future__ import annotations

import asyncio
import itertools
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in (
    "",
    "packages/control-plane",
    "packages/operators",
    "packages/orchestrator",
    "packages/sandbox",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402
from orchestrator.registry import ROUTINE_DEFINITIONS  # noqa: E402
from packages.operators.base import ContractViolationError, OperatorContext  # noqa: E402
from packages.operators.onboarding_ops import (  # noqa: E402
    GUARDRAILED_L3_ALLOWLIST,
    SmartOnboardingOperator,
    compute_onboarding_activation_plan,
)
from packages.operators.pack_registry import (  # noqa: E402
    PackAffiliationError,
    get_default_pack_registry,
)

ALL_STAGES = ("LAUNCHING_0_TO_1", "GROWING_SINGLE_STORE", "MULTI_MARKET_SCALE")
ALL_MODELS = ("CONSUMABLE_REPEAT", "SEASONAL_CATALOG", "HIGH_TICKET_DURABLE")
ALL_AUTONOMIES = ("OBSERVE_ONLY", "HUMAN_APPROVAL_FIRST", "GUARDRAILED_L3")
ALL_ROUTINE_IDS = frozenset(item.routine_id for item in ROUTINE_DEFINITIONS)

H_MOMCOZY_US = {
    "x-brand-id": "momcozy-demo",
    "x-tenant-id": "tnt_momcozy",
    "x-store-id": "str_momcozy_us",
}
H_NORDIC_US = {
    "x-brand-id": "nordic-home-demo",
    "x-tenant-id": "tnt_nordic_home",
    "x-store-id": "str_nordic_us",
}
H_NORDIC_EU = {
    "x-brand-id": "nordic-home-demo",
    "x-tenant-id": "tnt_nordic_home",
    "x-store-id": "str_nordic_eu",
}

NORDIC_FORBIDDEN_TOKENS = (
    "Momcozy",
    "momcozy",
    "S12 Pro",
    "吸奶器",
    "鸭嘴阀",
    "母婴",
    "哺乳",
    "Elvie",
    "Willow",
)


async def _req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str],
    json_body: Any = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers, json=json_body)


def _l3_payload(idem_key: str, *, action_type: str = "ORDER_RISK_TAG") -> dict[str, Any]:
    return {
        "idempotency_key": idem_key,
        "action_type": action_type,
        "proposal_id": f"PROP-{idem_key}",
        "entity_gid": "gid://shopify/Order/77310",
        "title": "异常大单风险打标",
        "dry_run_diff": {"tags": {"before": [], "after": ["risk_review"]}},
        "gate_results": [
            {"gate_code": "INTAKE_COMPLIANCE", "passed": True, "detail": "ok"},
            {"gate_code": "FINANCE_BOUNDARY", "passed": True, "detail": "ok"},
            {"gate_code": "SANDBOX_DIFF", "passed": True, "detail": "ok"},
            {"gate_code": "E2E_READBACK", "passed": True, "detail": "ok"},
        ],
        "evidences": [
            {
                "evidence_id": f"ev-{idem_key}",
                "grade": "R",
                "source": "risk_engine",
                "summary": "high value order",
            }
        ],
        "before_snapshot": {"tags": []},
        "after_snapshot": {"tags": ["risk_review"]},
        "cm3_impact": {"after_cm3_pct": 35.0},
        "actor_id": "routine_rt02",
    }


class TestWave8SmartOnboardingEngine(unittest.TestCase):
    def test_all_27_profile_combinations_partition_24_routines_and_guardrails(self) -> None:
        registry = get_default_pack_registry()
        momcozy = registry.get_brand_pack("momcozy-demo")
        nordic = registry.get_brand_pack("nordic-home-demo")
        self.assertEqual(len(ALL_ROUTINE_IDS), 24)

        for stage, model, autonomy in itertools.product(ALL_STAGES, ALL_MODELS, ALL_AUTONOMIES):
            with self.subTest(stage=stage, model=model, autonomy=autonomy):
                plan = compute_onboarding_activation_plan(
                    {
                        "store_stage": stage,
                        "business_model": model,
                        "autonomy_preference": autonomy,
                    },
                    brand_pack=nordic,
                )
                enabled = set(plan.enabled_routine_ids)
                paused = set(plan.paused_routine_ids)

                self.assertEqual(plan.total_routine_count, 24)
                self.assertEqual(len(enabled & paused), 0)
                self.assertEqual(enabled | paused, ALL_ROUTINE_IDS)
                self.assertEqual(plan.enabled_routine_count, len(enabled))
                self.assertEqual(plan.paused_routine_count, len(paused))
                self.assertEqual(len(plan.routine_decisions), 24)
                self.assertEqual(plan.cm3_floor, 0.32)
                self.assertEqual(plan.cm3_floor_pct, Decimal("32.0"))
                self.assertTrue(plan.priority_modules)

                if stage == "LAUNCHING_0_TO_1":
                    self.assertEqual(plan.enabled_routine_count, 9)
                    self.assertEqual(plan.paused_routine_count, 15)
                    for paused_req in ("MQ-01", "MQ-02", "MQ-03"):
                        self.assertIn(paused_req, paused)
                        self.assertNotIn(paused_req, enabled)
                    expected_extra = {
                        "CONSUMABLE_REPEAT": "WK-07",
                        "SEASONAL_CATALOG": "WK-02",
                        "HIGH_TICKET_DURABLE": "DL-01",
                    }[model]
                    self.assertIn(expected_extra, enabled)
                elif stage == "GROWING_SINGLE_STORE":
                    expected_count = 19 if model == "SEASONAL_CATALOG" else 18
                    self.assertEqual(plan.enabled_routine_count, expected_count)
                    self.assertEqual(plan.paused_routine_count, 24 - expected_count)
                    if model == "CONSUMABLE_REPEAT":
                        self.assertTrue({"WK-05", "WK-07"}.issubset(enabled))
                    elif model == "SEASONAL_CATALOG":
                        self.assertTrue({"WK-02", "WK-07", "MQ-01"}.issubset(enabled))
                    else:
                        self.assertTrue({"WK-06", "MQ-02"}.issubset(enabled))
                else:
                    self.assertEqual(plan.enabled_routine_count, 24)
                    self.assertEqual(plan.paused_routine_count, 0)

                if autonomy == "OBSERVE_ONLY":
                    self.assertEqual(plan.allowed_l3_actions, ())
                    self.assertEqual(plan.recommended_autonomy_ceiling, "L1")
                elif autonomy == "HUMAN_APPROVAL_FIRST":
                    self.assertEqual(plan.allowed_l3_actions, ())
                    self.assertEqual(plan.recommended_autonomy_ceiling, "L2")
                else:
                    self.assertEqual(plan.allowed_l3_actions, GUARDRAILED_L3_ALLOWLIST)
                    self.assertEqual(plan.allowed_l3_actions, ("ORDER_RISK_TAG", "LINK_HYGIENE"))
                    self.assertEqual(plan.recommended_autonomy_ceiling, "L3")

                serialized = json.dumps(plan.model_dump(mode="json"), ensure_ascii=False)
                for bad in NORDIC_FORBIDDEN_TOKENS:
                    self.assertNotIn(bad, serialized)

        mc_plan = compute_onboarding_activation_plan(
            {
                "store_stage": "LAUNCHING_0_TO_1",
                "business_model": "CONSUMABLE_REPEAT",
                "autonomy_preference": "HUMAN_APPROVAL_FIRST",
            },
            brand_pack=momcozy,
        )
        self.assertEqual(mc_plan.cm3_floor, 0.28)
        self.assertEqual(mc_plan.cm3_floor_pct, Decimal("28.0"))
        self.assertIn("28.0%", mc_plan.summary_plain)

    def test_missing_invalid_or_extra_fields_raise_contract_violation(self) -> None:
        invalid_payloads = [
            {},
            {"business_model": "CONSUMABLE_REPEAT", "autonomy_preference": "OBSERVE_ONLY"},
            {"store_stage": "LAUNCHING_0_TO_1", "autonomy_preference": "OBSERVE_ONLY"},
            {"store_stage": "LAUNCHING_0_TO_1", "business_model": "CONSUMABLE_REPEAT"},
            {
                "store_stage": "UNKNOWN_STAGE",
                "business_model": "CONSUMABLE_REPEAT",
                "autonomy_preference": "OBSERVE_ONLY",
            },
            {
                "store_stage": "LAUNCHING_0_TO_1",
                "business_model": "SINGLE_HERO_DURABLE",
                "autonomy_preference": "OBSERVE_ONLY",
            },
            {
                "store_stage": "LAUNCHING_0_TO_1",
                "business_model": "CONSUMABLE_REPEAT",
                "autonomy_preference": "FULL_AUTO",
            },
            {
                "store_stage": "LAUNCHING_0_TO_1",
                "business_model": "CONSUMABLE_REPEAT",
                "autonomy_preference": "OBSERVE_ONLY",
                "unexpected_key": True,
            },
        ]
        for idx, bad in enumerate(invalid_payloads):
            with self.subTest(case=idx, payload=bad):
                with self.assertRaises(ContractViolationError):
                    compute_onboarding_activation_plan(bad)

    def test_smart_onboarding_operator_dual_brand_and_affiliation_guard(self) -> None:
        op = SmartOnboardingOperator()
        self.assertEqual(op.describe().operator_id, "op.onboarding_ops.smart_installer")

        nordic_ctx = OperatorContext(
            tenant_id="tnt_nordic_home",
            store_id="str_nordic_us",
            brand_id="nordic-home-demo",
            dry_run=True,
        )
        res = op.execute(
            nordic_ctx,
            {
                "store_stage": "GROWING_SINGLE_STORE",
                "business_model": "CONSUMABLE_REPEAT",
                "autonomy_preference": "GUARDRAILED_L3",
            },
        )
        self.assertEqual(res.status, "PLANNED")
        self.assertEqual(res.payload["brand_id"], "nordic-home-demo")
        self.assertEqual(res.payload["cm3_floor"], 0.32)
        self.assertEqual(res.payload["enabled_routine_count"], 18)
        self.assertEqual(res.payload["allowed_l3_actions"], ["ORDER_RISK_TAG", "LINK_HYGIENE"])

        cross_ctx = OperatorContext(
            tenant_id="tnt_momcozy",
            store_id="str_nordic_us",
            brand_id="nordic-home-demo",
            dry_run=True,
        )
        with self.assertRaises(PackAffiliationError):
            op.execute(
                cross_ctx,
                {
                    "store_stage": "LAUNCHING_0_TO_1",
                    "business_model": "HIGH_TICKET_DURABLE",
                    "autonomy_preference": "OBSERVE_ONLY",
                },
            )


class TestWave8SmartOnboardingControlPlaneApi(unittest.TestCase):
    def test_packs_endpoint_and_onboarding_recommend_validation(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            packs_resp = await _req(app, "GET", "/api/v2/packs", headers=H_NORDIC_US)
            self.assertEqual(packs_resp.status_code, 200)
            packs_data = packs_resp.json()
            self.assertEqual(packs_data["vertical_count"], 2)
            self.assertEqual(packs_data["brand_count"], 2)
            self.assertEqual(packs_data["active_brand_id"], "nordic-home-demo")
            self.assertEqual(packs_data["active_store_id"], "str_nordic_us")
            brands_by_id = {b["brand_id"]: b for b in packs_data["brands"]}
            self.assertEqual(brands_by_id["momcozy-demo"]["cm3_floor_pct"], 28.0)
            self.assertEqual(brands_by_id["nordic-home-demo"]["cm3_floor_pct"], 32.0)

            rec_launch = await _req(
                app,
                "POST",
                "/api/v2/onboarding/recommend",
                headers=H_NORDIC_US,
                json_body={
                    "store_stage": "LAUNCHING_0_TO_1",
                    "business_model": "HIGH_TICKET_DURABLE",
                    "autonomy_preference": "OBSERVE_ONLY",
                },
            )
            self.assertEqual(rec_launch.status_code, 200)
            launch_data = rec_launch.json()
            self.assertEqual(launch_data["enabled_routine_count"], 9)
            self.assertEqual(launch_data["paused_routine_count"], 15)
            self.assertEqual(launch_data["allowed_l3_actions"], [])
            self.assertEqual(launch_data["cm3_floor"], 0.32)
            for paused_id in ("MQ-01", "MQ-02", "MQ-03"):
                self.assertIn(paused_id, launch_data["paused_routine_ids"])
            raw_text = json.dumps(launch_data, ensure_ascii=False)
            for bad in NORDIC_FORBIDDEN_TOKENS:
                self.assertNotIn(bad, raw_text)

            rec_scale = await _req(
                app,
                "POST",
                "/api/v2/onboarding/recommend",
                headers=H_MOMCOZY_US,
                json_body={
                    "store_stage": "MULTI_MARKET_SCALE",
                    "business_model": "CONSUMABLE_REPEAT",
                    "autonomy_preference": "GUARDRAILED_L3",
                },
            )
            self.assertEqual(rec_scale.status_code, 200)
            scale_data = rec_scale.json()
            self.assertEqual(scale_data["enabled_routine_count"], 24)
            self.assertEqual(scale_data["allowed_l3_actions"], ["ORDER_RISK_TAG", "LINK_HYGIENE"])
            self.assertEqual(scale_data["cm3_floor"], 0.28)

            # Missing required fields must fail with 400 or 422.
            for bad_body in (
                {},
                {"store_stage": "LAUNCHING_0_TO_1", "business_model": "CONSUMABLE_REPEAT"},
                {"store_stage": "LAUNCHING_0_TO_1", "autonomy_preference": "OBSERVE_ONLY"},
                {"business_model": "SEASONAL_CATALOG", "autonomy_preference": "GUARDRAILED_L3"},
                {
                    "store_stage": "LAUNCHING_0_TO_1",
                    "business_model": "INVALID_MODEL",
                    "autonomy_preference": "OBSERVE_ONLY",
                },
            ):
                bad_resp = await _req(
                    app,
                    "POST",
                    "/api/v2/onboarding/recommend",
                    headers=H_NORDIC_US,
                    json_body=bad_body,
                )
                self.assertIn(bad_resp.status_code, (400, 422), f"Expected 400/422 for {bad_body}")

        asyncio.run(_run())

    def test_apply_persists_to_routines_overview_and_isolates_brands_and_stores(self) -> None:
        app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

        async def _run() -> None:
            # Capture baseline routines count for Momcozy US and Nordic EU before mutating Nordic US.
            mc_before = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_MOMCOZY_US)).json()
            eu_before = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_NORDIC_EU)).json()
            mc_before_enabled = {r["routine_id"] for r in mc_before["routines"] if r["enabled"]}
            eu_before_enabled = {r["routine_id"] for r in eu_before["routines"] if r["enabled"]}

            # Apply LAUNCHING_0_TO_1 + OBSERVE_ONLY on Nordic US only.
            apply_us = await _req(
                app,
                "POST",
                "/api/v2/onboarding/apply",
                headers=H_NORDIC_US,
                json_body={
                    "store_stage": "LAUNCHING_0_TO_1",
                    "business_model": "CONSUMABLE_REPEAT",
                    "autonomy_preference": "OBSERVE_ONLY",
                },
            )
            self.assertEqual(apply_us.status_code, 200, apply_us.text)
            apply_data = apply_us.json()
            self.assertEqual(apply_data["status"], "APPLIED")
            self.assertEqual(apply_data["enabled_routine_count"], 9)
            self.assertEqual(apply_data["paused_routine_count"], 15)
            self.assertEqual(apply_data["allowed_l3_actions"], [])

            # Nordic US /api/v2/routines/overview reflects the exact 9 enabled / 15 paused state.
            us_after = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_NORDIC_US)).json()
            us_enabled = {r["routine_id"] for r in us_after["routines"] if r["enabled"]}
            self.assertEqual(us_enabled, set(apply_data["enabled_routine_ids"]))
            self.assertEqual(len(us_enabled), 9)
            for paused_id in ("MQ-01", "MQ-02", "MQ-03"):
                self.assertNotIn(paused_id, us_enabled)

            # Cross-brand (Momcozy US) and cross-store (Nordic EU) remain completely untouched!
            mc_after = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_MOMCOZY_US)).json()
            eu_after = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_NORDIC_EU)).json()
            self.assertEqual(
                {r["routine_id"] for r in mc_after["routines"] if r["enabled"]},
                mc_before_enabled,
            )
            self.assertEqual(
                {r["routine_id"] for r in eu_after["routines"] if r["enabled"]},
                eu_before_enabled,
            )

            # Under OBSERVE_ONLY on Nordic US, L3 auto-execute is blocked even for ORDER_RISK_TAG.
            l3_blocked = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_NORDIC_US,
                json_body=_l3_payload("w8-nordic-obs-001", action_type="ORDER_RISK_TAG"),
            )
            self.assertIn(l3_blocked.status_code, (400, 403, 422), l3_blocked.text)

            # Meanwhile Momcozy US still allows default L3 ORDER_RISK_TAG (cross-brand isolation).
            l3_mc_ok = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_MOMCOZY_US,
                json_body=_l3_payload("w8-mc-l3-001", action_type="ORDER_RISK_TAG"),
            )
            self.assertEqual(l3_mc_ok.status_code, 200, l3_mc_ok.text)

            # Upgrade Nordic US to MULTI_MARKET_SCALE + GUARDRAILED_L3 -> 24/24 enabled & L3 unblocked.
            apply_scale = await _req(
                app,
                "POST",
                "/api/v2/onboarding/apply",
                headers=H_NORDIC_US,
                json_body={
                    "store_stage": "MULTI_MARKET_SCALE",
                    "business_model": "HIGH_TICKET_DURABLE",
                    "autonomy_preference": "GUARDRAILED_L3",
                },
            )
            self.assertEqual(apply_scale.status_code, 200, apply_scale.text)
            self.assertEqual(apply_scale.json()["enabled_routine_count"], 24)
            self.assertEqual(
                set(apply_scale.json()["allowed_l3_actions"]),
                {"ORDER_RISK_TAG", "LINK_HYGIENE"},
            )

            us_scale = (await _req(app, "GET", "/api/v2/routines/overview", headers=H_NORDIC_US)).json()
            self.assertEqual(len([r for r in us_scale["routines"] if r["enabled"]]), 24)

            l3_nordic_ok = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_NORDIC_US,
                json_body=_l3_payload("w8-nordic-l3-002", action_type="ORDER_RISK_TAG"),
            )
            self.assertEqual(l3_nordic_ok.status_code, 200, l3_nordic_ok.text)

            # High-risk action outside allowlist stays forbidden even under GUARDRAILED_L3.
            l3_high_risk = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_NORDIC_US,
                json_body=_l3_payload("w8-nordic-l3-003", action_type="PRICE_CHANGE"),
            )
            self.assertIn(l3_high_risk.status_code, (400, 403, 422), l3_high_risk.text)

            # Missing field on /apply must also reject with 400 or 422.
            bad_apply = await _req(
                app,
                "POST",
                "/api/v2/onboarding/apply",
                headers=H_NORDIC_EU,
                json_body={"store_stage": "LAUNCHING_0_TO_1"},
            )
            self.assertIn(bad_apply.status_code, (400, 422))

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
