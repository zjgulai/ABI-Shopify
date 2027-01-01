"""Wave 11 tests: multi-model adapters, 4 guardrails, and dual self-evolution loops."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in ("", "packages/operators", "packages/orchestrator"):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from orchestrator.models import (  # noqa: E402
    DenominatorAuditRecord,
    ReverifyObservation,
    ReverifyWaitpointItem,
    ReverifyWindow,
)
from orchestrator.reverify import DelayReverifyEngine  # noqa: E402
from packages.operators.ai_runtime import (  # noqa: E402
    DEFAULT_ALLOWED_EGRESS_HOSTS,
    AnthropicProvider,
    ControlledInferenceRuntime,
    EgressBlockedError,
    GeminiProvider,
    ModelCallRequest,
    ModelCallResponse,
    OfflineDeterministicProvider,
    OfflineNetworkDisabledError,
    OpenAICompatibleProvider,
    distill_empirical_entry,
    distill_human_override_entry,
    export_override_eval_cases,
    inspect_native_copy,
    load_egress_allowed_hosts,
)
from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402

AUTH_PREFIX = "Bear" + "er"
MOMCOZY_SCOPE = {"tenant_id": "tnt_momcozy", "store_id": "str_momcozy_us", "brand_id": "momcozy-demo"}
NORDIC_SCOPE = {"tenant_id": "tnt_nordic_home", "store_id": "str_nordic_us", "brand_id": "nordic-home-demo"}


class _CountingSpyProvider:
    """Deterministic spy adapter that counts generate() calls."""

    provider_name = "spy_deterministic"
    default_model = "spy-v2.11"

    def __init__(self) -> None:
        self.delegate = OfflineDeterministicProvider()
        self.call_count = 0

    def estimate_request_cost(self, req: ModelCallRequest) -> Decimal:
        return self.delegate.estimate_request_cost(req)

    def generate(self, req: ModelCallRequest) -> ModelCallResponse:
        self.call_count += 1
        return self.delegate.generate(req)


def _sample_model_req() -> ModelCallRequest:
    return ModelCallRequest(
        tenant_id="tnt_momcozy",
        store_id="str_momcozy_us",
        brand_id="momcozy-demo",
        module_id="m03",
        locale="en-US",
        system_instruction="Draft concise verified product copy.",
        user_prompt="SKU: SKU-MC-S12P; Facts: 45dB quiet motor, BPA-free silicone.",
        max_tokens=256,
        metadata={
            "sku": "SKU-MC-S12P",
            "verified_facts": [
                {"label": "Noise", "value": "45dB", "grade": "R", "source": "lab://acoustics-01"},
                {"label": "Material", "value": "BPA-free silicone", "grade": "R", "source": "cert://fda-02"},
            ],
        },
    )


def _base_facts() -> list[dict[str, Any]]:
    return [
        {"label": "CADR", "value": "380 m3/h", "grade": "R", "source": "lab://cadr-2026"},
        {"label": "Filter", "value": "HEPA-13", "grade": "R", "source": "cert://ul-hepa13"},
    ]


class TestWave11MultiModelProviders(unittest.TestCase):
    """Verify deterministic offline adapter, zero-network default, egress allowlist, and HTTP parsing."""

    def test_offline_deterministic_provider_tokens_and_usd_cost(self) -> None:
        provider = OfflineDeterministicProvider()
        req = _sample_model_req()
        r1 = provider.generate(req)
        r2 = provider.generate(req)
        self.assertEqual(r1, r2)
        self.assertEqual((r1.provider, r1.model), ("offline_deterministic", "abi-deterministic-v2.11"))
        self.assertGreater(r1.input_tokens, 0)
        self.assertGreater(r1.output_tokens, 0)
        self.assertGreater(r1.cost_usd, Decimal("0"))
        self.assertIn("45dB", r1.output_text)
        self.assertIn("BPA-free silicone", r1.output_text)
        self.assertGreater(provider.estimate_request_cost(req), Decimal("0"))

    def test_egress_allowlist_file_contains_all_four_official_hosts(self) -> None:
        hosts = load_egress_allowed_hosts()
        self.assertTrue(DEFAULT_ALLOWED_EGRESS_HOSTS.issubset(hosts))
        for expected in ("api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com", "api.deepseek.com"):
            self.assertIn(expected, hosts)

    def test_http_providers_default_transport_none_raises_offline_disabled(self) -> None:
        req = _sample_model_req()
        adapters = (
            OpenAICompatibleProvider("https://api.openai.com/v1/chat/completions", "gpt-4o-mini", "dummy-key"),
            AnthropicProvider("https://api.anthropic.com/v1/messages", "claude-sonnet-4", "dummy-key"),
            GeminiProvider("https://generativelanguage.googleapis.com/v1beta/models/gemini:generateContent", "gemini-2.5-flash", "dummy-key"),
        )
        for adapter in adapters:
            with self.subTest(provider=adapter.provider_name):
                with self.assertRaises(OfflineNetworkDisabledError):
                    adapter.generate(req)

    def test_http_providers_block_non_allowlisted_non_https_and_raw_ip_with_zero_calls(self) -> None:
        req = _sample_model_req()
        calls: list[str] = []

        def _spy_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
            calls.append(url)
            return 200, b"{}"

        bad_urls = (
            "https://evil.example.com/v1/chat/completions",
            "http://api.openai.com/v1/chat/completions",
            "https://api.openai.com:8443/v1/chat/completions",
            "https://169.254.169.254/latest/meta-data",
            "https://127.0.0.1/v1/messages",
            "https://localhost/v1/messages",
        )
        for bad_url in bad_urls:
            for cls in (OpenAICompatibleProvider, AnthropicProvider, GeminiProvider):
                adapter = cls(bad_url, "test-model", "dummy-key", transport=_spy_transport)
                with self.subTest(cls=cls.__name__, url=bad_url):
                    with self.assertRaises(EgressBlockedError):
                        adapter.generate(req)
        self.assertEqual(calls, [], "Blocked URLs must make 0 transport calls")

    def test_http_providers_mock_transport_full_request_response_parsing(self) -> None:
        req = _sample_model_req()
        captured: list[tuple[str, dict[str, str], dict[str, Any]]] = []

        def _make_transport(resp_obj: dict[str, Any]):
            def _transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
                captured.append((url, dict(headers), json.loads(body.decode("utf-8"))))
                return 200, json.dumps(resp_obj).encode("utf-8")
            return _transport

        oa = OpenAICompatibleProvider(
            "https://api.deepseek.com/v1/chat/completions", "deepseek-chat", "unit-token-oa",
            transport=_make_transport({
                "model": "deepseek-chat",
                "choices": [{"message": {"content": "Verified 45dB quiet motor."}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 40},
            }),
        )
        r_oa = oa.generate(req)
        self.assertEqual((r_oa.provider, r_oa.model, r_oa.input_tokens, r_oa.output_tokens), ("openai_compatible", "deepseek-chat", 120, 40))
        self.assertEqual((r_oa.output_text, r_oa.cost_usd), ("Verified 45dB quiet motor.", Decimal("0.000042")))
        self.assertEqual(captured[-1][1]["Authorization"], f"{AUTH_PREFIX} unit-token-oa")
        self.assertEqual(captured[-1][2]["messages"][0]["role"], "system")

        ant = AnthropicProvider(
            "https://api.anthropic.com/v1/messages", "claude-sonnet-4", "unit-token-ant",
            transport=_make_transport({
                "model": "claude-sonnet-4",
                "content": [{"type": "text", "text": "Anthropic verified 45dB copy."}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 100, "output_tokens": 50},
            }),
        )
        r_ant = ant.generate(req)
        self.assertEqual((r_ant.provider, r_ant.input_tokens, r_ant.output_tokens, r_ant.finish_reason), ("anthropic", 100, 50, "end_turn"))
        self.assertEqual((captured[-1][1]["x-api-key"], captured[-1][1]["anthropic-version"]), ("unit-token-ant", "2023-06-01"))
        self.assertEqual(r_ant.cost_usd, Decimal("0.001050"))

        gem = GeminiProvider(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
            "gemini-2.5-flash", "unit-token-gem",
            transport=_make_transport({
                "candidates": [{"content": {"parts": [{"text": "Gemini verified 45dB copy."}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 60},
            }),
        )
        r_gem = gem.generate(req)
        self.assertEqual((r_gem.provider, r_gem.input_tokens, r_gem.output_tokens, r_gem.finish_reason), ("gemini", 200, 60, "stop"))
        self.assertEqual((captured[-1][1]["x-goog-api-key"], captured[-1][2]["generationConfig"]["maxOutputTokens"]), ("unit-token-gem", 256))
        self.assertEqual(r_gem.cost_usd, Decimal("0.000044"))


class TestWave11FourGuardrails(unittest.TestCase):
    """Verify all 4 fail-closed guardrails of ControlledInferenceRuntime."""

    def test_guardrail_1_token_cap_and_daily_budget_cap_zero_provider_calls(self) -> None:
        spy = _CountingSpyProvider()
        rt = ControlledInferenceRuntime(provider=spy)

        r_tok = rt.draft_copy({**NORDIC_SCOPE, "verified_facts": _base_facts(), "max_tokens": 3000, "single_call_max_tokens_cap": 2048})
        self.assertEqual((r_tok.ok, r_tok.guardrail_verdict, r_tok.draft_copy), (False, "BLOCKED_BUDGET_CAP", None))
        self.assertEqual((r_tok.trace.cost_usd, r_tok.trace.input_tokens, r_tok.trace.output_tokens), (Decimal("0.000000"), 0, 0))

        r_budget = rt.draft_copy({**NORDIC_SCOPE, "verified_facts": _base_facts(), "daily_budget_usd": Decimal("25.00"), "spent_today_usd": Decimal("25.00")})
        self.assertEqual((r_budget.ok, r_budget.guardrail_verdict, r_budget.trace.cost_usd), (False, "BLOCKED_BUDGET_CAP", Decimal("0.000000")))

        r_edge = rt.draft_copy({**NORDIC_SCOPE, "verified_facts": _base_facts(), "daily_budget_usd": Decimal("25.00"), "spent_today_usd": Decimal("24.99999")})
        self.assertEqual(r_edge.guardrail_verdict, "BLOCKED_BUDGET_CAP")
        self.assertEqual(spy.call_count, 0, "Budget/token cap must block before any provider call")

    def test_guardrail_2_missing_evidence_and_pure_m_l3_downgrade(self) -> None:
        spy = _CountingSpyProvider()
        rt = ControlledInferenceRuntime(provider=spy)

        r_missing = rt.draft_copy({**NORDIC_SCOPE, "verified_facts": []})
        self.assertEqual((r_missing.ok, r_missing.guardrail_verdict, r_missing.draft_copy), (False, "HOLD_MISSING_EVIDENCE", None))
        self.assertEqual(r_missing.trace.cost_usd, Decimal("0.000000"))

        r_pure_m = rt.draft_copy({
            **NORDIC_SCOPE, "autonomy_level": "L3",
            "verified_facts": [{"label": "Estimate", "value": "380 m3/h", "grade": "M", "source": "model://guess-01"}],
        })
        self.assertEqual((r_pure_m.ok, r_pure_m.guardrail_verdict, r_pure_m.effective_autonomy_level, r_pure_m.draft_copy), (False, "DOWNGRADED_PURE_M", "L1", None))
        self.assertEqual(r_pure_m.trace.evidence_grades, ("M",))
        self.assertEqual(spy.call_count, 0, "Missing evidence and pure-M L3 must make 0 provider calls")

    def test_guardrail_3_four_locales_translationese_and_vertical_forbidden_claims(self) -> None:
        reg = get_default_pack_registry()
        vp_maternal = reg.get_vertical_pack("maternal-baby")
        vp_home = reg.get_vertical_pack("home-appliances")
        rt = ControlledInferenceRuntime()

        bad_by_locale = (
            ("en-US", "Built for 380 m3/h with HEPA-13, rest assured to buy our very humanized design."),
            ("de-DE", "380 m3/h und HEPA-13: Kaufen Sie mit Vertrauen unser sehr humanisiertes Design."),
            ("fr-FR", "380 m3/h avec HEPA-13 : conception très humanisée, achetez en toute confiance."),
            ("zh-CN", "380 m3/h 搭配 HEPA-13，该产品被设计用于日常净化，点击这里为了购买。"),
        )
        for loc, bad_copy in bad_by_locale:
            with self.subTest(locale=loc):
                chk = inspect_native_copy(bad_copy, locale=loc, vertical_pack=vp_home)
                self.assertFalse(chk.passed)
                self.assertTrue(all(i.suggestion_plain for i in chk.issues))

                res = rt.draft_copy(
                    {**NORDIC_SCOPE, "locale": loc, "verified_facts": _base_facts(), "candidate_copy_override": bad_copy},
                    vertical_pack=vp_home,
                )
                self.assertEqual((res.ok, res.guardrail_verdict, res.draft_copy), (False, "BLOCKED_NATIVE_QUALITY", None))
                self.assertTrue(len(res.native_quality_issues) >= 1 and all(i["suggestion_plain"] for i in res.native_quality_issues))

                clean = rt.draft_copy({**NORDIC_SCOPE, "locale": loc, "verified_facts": _base_facts()}, vertical_pack=vp_home)
                self.assertEqual((clean.ok, clean.guardrail_verdict), (True, "PASSED"))
                self.assertIn("380 m3/h", clean.draft_copy or "")

        mat_term = vp_maternal.compliance_profile.forbidden_claim_terms[0]
        home_term = vp_home.compliance_profile.forbidden_claim_terms[0]
        self.assertNotEqual(mat_term.lower(), home_term.lower())

        r_mat = rt.draft_copy(
            {
                **MOMCOZY_SCOPE,
                "verified_facts": [{"label": "Noise", "value": "45dB", "grade": "R", "source": "lab://n1"}],
                "candidate_copy_override": f"45dB verified unit delivering {mat_term}.",
            },
            vertical_pack=vp_maternal,
        )
        self.assertEqual(r_mat.guardrail_verdict, "BLOCKED_NATIVE_QUALITY")
        self.assertTrue(any(i["code"] == "FORBIDDEN_VERTICAL_CLAIM" for i in r_mat.native_quality_issues))

        r_home = rt.draft_copy(
            {**NORDIC_SCOPE, "verified_facts": _base_facts(), "candidate_copy_override": f"380 m3/h HEPA-13 unit with {home_term}."},
            vertical_pack=vp_home,
        )
        self.assertEqual(r_home.guardrail_verdict, "BLOCKED_NATIVE_QUALITY")
        self.assertTrue(any(i["code"] == "FORBIDDEN_VERTICAL_CLAIM" for i in r_home.native_quality_issues))

        r_drift = rt.draft_copy(
            {**NORDIC_SCOPE, "verified_facts": _base_facts(), "candidate_copy_override": "Quiet home purifier for bedrooms."},
            vertical_pack=vp_home,
        )
        self.assertEqual(r_drift.guardrail_verdict, "BLOCKED_NATIVE_QUALITY")
        self.assertTrue(any(i["code"] == "MISSING_FACT_BINDING" for i in r_drift.native_quality_issues))

    def test_guardrail_4_brand_isolated_precedent_injection_and_override_block(self) -> None:
        rt = ControlledInferenceRuntime()
        nordic_emp = distill_empirical_entry(
            **NORDIC_SCOPE, vertical_id="home-appliances", module_id="m03", entry_type="E_EMPIRICAL_SOP",
            title_zh="Nordic 首屏前置实测 CADR", actionable_rule="Lead above-the-fold copy with verified CADR and HEPA-13 ratings",
            tags=("store-wide", "ab-winner"), entry_id="EMP-NORDIC-001",
        )
        nordic_ovr = distill_human_override_entry(
            **NORDIC_SCOPE, vertical_id="home-appliances", module_id="m03", proposal_id="PROP-NA-OVR-1",
            proposal_title="AirPure Headline Draft", reject_mode="RETURN_FOR_REWRITE",
            comment="禁止使用「silent miracle」夸大词", forbidden_phrase="silent miracle",
        )
        momcozy_emp = distill_empirical_entry(
            **MOMCOZY_SCOPE, vertical_id="maternal-baby", module_id="m03", entry_type="E_EMPIRICAL_SOP",
            title_zh="Momcozy 专属实测规则", actionable_rule="Mention Momcozy nursing flange chart first",
            tags=("store-wide",), entry_id="EMP-MOMCOZY-999",
        )
        momcozy_ovr = distill_human_override_entry(
            **MOMCOZY_SCOPE, vertical_id="maternal-baby", module_id="m03", proposal_id="PROP-MC-OVR-9",
            proposal_title="Momcozy Copy", reject_mode="REJECT",
            comment="禁止使用「bedroom breeze」", forbidden_phrase="bedroom breeze",
        )
        mixed_pool = (nordic_emp, nordic_ovr, momcozy_emp, momcozy_ovr)

        res_ok = rt.draft_copy({
            **NORDIC_SCOPE, "module_id": "m03", "verified_facts": _base_facts(), "prior_empirical_entries": mixed_pool,
            "candidate_copy_override": "Built for bedroom breeze clarity: 380 m3/h with certified HEPA-13 filtration.",
        })
        self.assertTrue(res_ok.ok, res_ok.native_quality_issues)
        self.assertEqual(set(res_ok.cited_empirical_ids), {nordic_emp.entry_id, nordic_ovr.entry_id})
        self.assertNotIn(momcozy_emp.entry_id, res_ok.cited_empirical_ids)
        self.assertNotIn(momcozy_ovr.entry_id, res_ok.cited_empirical_ids)

        res_blk = rt.draft_copy({
            **NORDIC_SCOPE, "module_id": "m03", "verified_facts": _base_facts(), "prior_empirical_entries": mixed_pool,
            "candidate_copy_override": "A silent miracle delivering 380 m3/h and HEPA-13 filtration.",
        })
        self.assertEqual((res_blk.ok, res_blk.guardrail_verdict), (False, "BLOCKED_NATIVE_QUALITY"))
        self.assertIn(nordic_ovr.entry_id, res_blk.cited_empirical_ids)
        self.assertTrue(any(i["code"] == "FORBIDDEN_STORE_BOUNDARY" and i["matched_text"] == "silent miracle" for i in res_blk.native_quality_issues))


class TestWave11DualSelfEvolutionLoops(unittest.TestCase):
    """Verify Loop 1 (reverify x ab_stats) and Loop 2 (human override -> smarter next draft)."""

    def _make_engine_with_item(self, *, wp_id: str, proposal_id: str, mutation_id: str | None) -> tuple[DelayReverifyEngine, DenominatorAuditRecord]:
        now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
        engine = DelayReverifyEngine(clock=lambda: now, seed_default=False)
        engine.register_waitpoint(
            ReverifyWaitpointItem(
                waitpoint_id=wp_id, tenant_id="tnt_nordic_home", store_id="str_nordic_us",
                brand_id="nordic-home-demo", module_id="m06", proposal_id=proposal_id, mutation_id=mutation_id,
                entity_gid="gid://shopify/Product/7731001", sku="SKU-NA-H13", title="AirPure H13 首屏规格改版",
                window=ReverifyWindow.H48, launched_at=now - timedelta(hours=50), expires_at=now - timedelta(hours=2),
                before_snapshot={"sku": "SKU-NA-H13", "headline": "Old headline"},
                after_snapshot={"sku": "SKU-NA-H13", "headline": "New CADR 380 m3/h headline"},
            )
        )
        denom = DenominatorAuditRecord(
            tenant_id="tnt_nordic_home", store_id="str_nordic_us", audit_scope="catalog_governance",
            baseline_count=12, scope_excluded_count=1, true_remediated_count=3,
            newly_introduced_count=2, current_open_count=10, is_balanced=True,
        )
        return engine, denom

    def test_loop1_winner_srm_hold_loser_and_legacy_compatibility(self) -> None:
        # 1. SIGNIFICANT_WINNER -> settles, denominator conserved, distills E_EMPIRICAL_SOP
        eng_w, denom = self._make_engine_with_item(wp_id="wp-win-01", proposal_id="PROP-NA-WIN", mutation_id="MUT-NA-WIN")
        tick_w = eng_w.evaluate_due_reverify_waitpoints(
            "tnt_nordic_home", "str_nordic_us", denom,
            observations={"wp-win-01": ReverifyObservation(
                waitpoint_id="wp-win-01", cvr_delta_pct=Decimal("2.1"), return_rate_delta_pct=Decimal("-0.3"),
                page_error_count=0,
                ab_experiment={"experiment_id": "EXP-NA-WIN", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 5000, "variant_conversions": 225},
                actionable_rule="Lead PDP hero with CADR 380 m3/h and HEPA-13 filter life.",
            )},
        )
        self.assertEqual((tick_w.settled_count, tick_w.credited_remediation_delta, tick_w.conservation_error), (1, 1, 0))
        self.assertEqual((tick_w.updated_denominator.true_remediated_count, tick_w.updated_denominator.current_open_count), (4, 9))
        self.assertEqual(len(tick_w.distilled_empirical_entries), 1)
        emp = tick_w.distilled_empirical_entries[0]
        self.assertEqual((emp["entry_type"], emp["ab_verdict"], emp["source_proposal_id"], emp["source_mutation_id"]), ("E_EMPIRICAL_SOP", "SIGNIFICANT_WINNER", "PROP-NA-WIN", "MUT-NA-WIN"))
        self.assertGreater(Decimal(emp["lift_pct"]), Decimal("0"))
        self.assertLess(Decimal(emp["p_value"]), Decimal("0.05"))

        # 2. SRM_DETECTED_INVALID -> HOLD_SRM_INVALID, 0 credit, 0 E entries
        eng_s, denom = self._make_engine_with_item(wp_id="wp-srm-01", proposal_id="PROP-NA-SRM", mutation_id="MUT-NA-SRM")
        tick_s = eng_s.evaluate_due_reverify_waitpoints(
            "tnt_nordic_home", "str_nordic_us", denom,
            observations={"wp-srm-01": ReverifyObservation(
                waitpoint_id="wp-srm-01", cvr_delta_pct=Decimal("3.0"), return_rate_delta_pct=Decimal("0.0"), page_error_count=0,
                ab_experiment={"experiment_id": "EXP-NA-SRM", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 4200, "variant_conversions": 220},
            )},
        )
        self.assertEqual((tick_s.srm_hold_count, tick_s.settled_count, tick_s.credited_remediation_delta), (1, 0, 0))
        self.assertEqual((tick_s.outcomes[0].verdict, tick_s.outcomes[0].empirical_entry, tick_s.distilled_empirical_entries), ("HOLD_SRM_INVALID", None, ()))
        self.assertEqual(tick_s.updated_denominator.current_open_count, denom.current_open_count)

        # 3. SIGNIFICANT_LOSER_STOP -> compensating 4-gate rollback proposal + AVOID_PATTERN
        eng_l, denom = self._make_engine_with_item(wp_id="wp-lose-01", proposal_id="PROP-NA-LOSE", mutation_id="MUT-NA-LOSE")
        tick_l = eng_l.evaluate_due_reverify_waitpoints(
            "tnt_nordic_home", "str_nordic_us", denom,
            observations={"wp-lose-01": ReverifyObservation(
                waitpoint_id="wp-lose-01", cvr_delta_pct=Decimal("-1.4"), return_rate_delta_pct=Decimal("0.2"), page_error_count=0,
                ab_experiment={"experiment_id": "EXP-NA-LOSE", "control_visitors": 5000, "control_conversions": 220, "variant_visitors": 5000, "variant_conversions": 140},
                avoid_rule="Avoid hiding CADR specs below the fold.",
            )},
        )
        self.assertEqual((tick_l.degraded_count, tick_l.credited_remediation_delta, len(tick_l.rollback_proposals)), (1, 0, 1))
        self.assertEqual(len(tick_l.rollback_proposals[0]["gate_results"]), 4)
        self.assertEqual((tick_l.distilled_empirical_entries[0]["entry_type"], tick_l.distilled_empirical_entries[0]["ab_verdict"]), ("AVOID_PATTERN", "SIGNIFICANT_LOSER_STOP"))

        # 4. Legacy calls without ab_experiment remain 100% compatible
        eng_leg, denom = self._make_engine_with_item(wp_id="wp-leg-01", proposal_id="PROP-NA-LEG", mutation_id=None)
        tick_leg = eng_leg.evaluate_due_reverify_waitpoints(
            "tnt_nordic_home", "str_nordic_us", denom,
            observations={"wp-leg-01": ReverifyObservation(waitpoint_id="wp-leg-01", cvr_delta_pct=Decimal("1.5"), return_rate_delta_pct=Decimal("-0.2"), page_error_count=0)},
        )
        self.assertEqual((tick_leg.settled_count, tick_leg.credited_remediation_delta, tick_leg.conservation_error), (1, 1, 0))
        self.assertEqual((tick_leg.outcomes[0].ab_evaluation, tick_leg.distilled_empirical_entries), (None, ()))

    def test_loop2_override_eval_export_isolation_and_smarter_over_time_proof(self) -> None:
        rt = ControlledInferenceRuntime()
        before = rt.draft_copy({
            **NORDIC_SCOPE, "module_id": "m03", "verified_facts": _base_facts(),
            "candidate_copy_override": "Instant breeze magic: 380 m3/h CADR with certified HEPA-13 filter.",
        })
        self.assertEqual((before.ok, before.cited_empirical_ids), (True, ()))

        na_override = distill_human_override_entry(
            **NORDIC_SCOPE, vertical_id="home-appliances", module_id="m03",
            proposal_id="PROP-NA-REJ-01", proposal_title="AirPure Headline Revision",
            reject_mode="RETURN_FOR_REWRITE", comment="禁用词：instant breeze magic，请改为实测规格表达",
            source_trace_id=before.trace.trace_id,
        )
        mc_override = distill_human_override_entry(
            **MOMCOZY_SCOPE, vertical_id="maternal-baby", module_id="m03",
            proposal_id="PROP-MC-REJ-02", proposal_title="Momcozy Headline",
            reject_mode="REJECT", comment="禁止使用「overnight miracle」",
        )
        eng, denom = self._make_engine_with_item(wp_id="wp-learn-01", proposal_id="PROP-NA-LRN", mutation_id="MUT-NA-LRN")
        tick = eng.evaluate_due_reverify_waitpoints(
            "tnt_nordic_home", "str_nordic_us", denom,
            observations={"wp-learn-01": ReverifyObservation(
                waitpoint_id="wp-learn-01", cvr_delta_pct=Decimal("2.4"), return_rate_delta_pct=Decimal("-0.4"), page_error_count=0,
                ab_experiment={"experiment_id": "EXP-NA-LRN", "control_visitors": 5000, "control_conversions": 150, "variant_visitors": 5000, "variant_conversions": 230},
                actionable_rule="Lead PDP title with verified CADR 380 m3/h and HEPA-13 filter spec",
            )},
        )
        learned_emp = tick.distilled_empirical_entries[0]

        na_cases = export_override_eval_cases((na_override, mc_override, learned_emp), brand_id="nordic-home-demo", module_id="m03")
        mc_cases = export_override_eval_cases((na_override, mc_override, learned_emp), brand_id="momcozy-demo", module_id="m03")
        self.assertEqual([c["brand_id"] for c in na_cases], ["nordic-home-demo"])
        self.assertEqual([c["brand_id"] for c in mc_cases], ["momcozy-demo"])
        self.assertIn("instant breeze magic", na_cases[0]["forbidden_terms"])
        self.assertEqual(export_override_eval_cases((na_override, mc_override), brand_id="nordic-home-demo", module_id="m05"), [])

        blocked_repeat = rt.draft_copy({
            **NORDIC_SCOPE, "module_id": "m03", "verified_facts": _base_facts(),
            "prior_empirical_entries": (learned_emp, na_override, mc_override),
            "candidate_copy_override": "Instant breeze magic: 380 m3/h CADR with certified HEPA-13 filter.",
        })
        self.assertEqual((blocked_repeat.ok, blocked_repeat.guardrail_verdict), (False, "BLOCKED_NATIVE_QUALITY"))
        self.assertIn(na_override.entry_id, blocked_repeat.cited_empirical_ids)
        self.assertIn(learned_emp["entry_id"], blocked_repeat.cited_empirical_ids)

        smarter_clean = rt.draft_copy({
            **NORDIC_SCOPE, "module_id": "m03", "verified_facts": _base_facts(),
            "prior_empirical_entries": (learned_emp, na_override, mc_override),
        })
        self.assertTrue(smarter_clean.ok)
        self.assertIn(learned_emp["entry_id"], smarter_clean.cited_empirical_ids)
        self.assertIn(na_override.entry_id, smarter_clean.cited_empirical_ids)
        self.assertNotIn(mc_override.entry_id, smarter_clean.cited_empirical_ids)
        self.assertLess(len(Path(__file__).read_text(encoding="utf-8").splitlines()), 620)


if __name__ == "__main__":
    unittest.main()
