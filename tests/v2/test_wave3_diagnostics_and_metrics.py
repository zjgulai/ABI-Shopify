"""Wave 3 tests: Momcozy 10-view diagnostic distillation & 30-metric registry."""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
for path_str in (str(REPO_ROOT), str(OPERATORS_ROOT)):
    if path_str not in sys.path:
        sys.path.insert(0, path_str)

from packages.operators.base import ContractViolationError, OperatorContext
from packages.operators.diagnostics_distill import (
    ENV_AUDIT_DATA_DIR,
    EXPECTED_COMPETITOR_LABELS,
    EXPECTED_EXISTING_DIM_IDS,
    EXPECTED_GAP_KEYS,
    EXPECTED_METRIC_CATEGORIES,
    EXPECTED_PROBLEM_IDS,
    DiagnosticsDistillOperator,
    MomcozyDiagnosticBundle,
    build_golden_bundle,
    evaluate_guardrail,
    list_metrics,
    load_metrics_v1,
    load_momcozy_diagnostic_bundle,
    query_metric,
)

TENANT_ID = "tnt_momcozy"
STORE_ID = "str_momcozy_us"
EXPECTED_30_METRICS = {
    "CM1",
    "CM2",
    "CM3",
    "MER",
    "NEW_CUSTOMER_ROAS",
    "CVR",
    "ATC_RATE",
    "CHECKOUT_RATE",
    "CART_ABANDON_RATE",
    "AOV",
    "REPURCHASE_RATE",
    "REFUND_RATE",
    "ATTACH_RATE",
    "REWORK_RATE",
    "LCP_MS",
    "FCP_MS",
    "TTFB_MS",
    "HOMEPAGE_JS_KB",
    "PDP_JS_KB",
    "THIRD_PARTY_FAILURES",
    "DOM_NODES",
    "METAFIELD_MAX_BYTES",
    "GEO_CITATION_RATE",
    "SCHEMA_COVERAGE",
    "SEO_AEO_GEO_SCORE",
    "TECH_CRO_SCORE",
    "INVENTORY_DAYS",
    "EMAIL_REVENUE_SHARE",
    "BOUNCE_RATE",
    "AVG_SESSION_SEC",
}
_SQL_PATTERN = re.compile(
    r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+TABLE|ALTER\s+TABLE|CREATE\s+TABLE)\b",
    re.IGNORECASE,
)


def _write_live_audit_fixture(root: Path, *, corrupt_audit: bool = False, corrupt_session: bool = False) -> None:
    sessions_dir = root / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)

    audit_payload = {
        "generatedAt": "2026-07-01T12:00:00Z",
        "external": {
            "latestSession": "live-session-07",
            "homepageTtfbDesktopMs": 265,
            "homepageTtfbMobileMs": 298,
            "homepageJsKb": 1450,
            "pdpJsKb": 1680,
            "maxThirdPartyFailures": 41,
            "maxDomNodes": 8420,
            "lcpObservedSamples": 3,
            "lcpTotalSamples": 13,
        },
        "diagnosticNarrative": {
            "scqa": {
                "situation": "Live audit baseline situation.",
                "complication": "Live audit complication signal.",
                "question": "Which root cause comes first?",
                "answer": "Fix sticky-atc and dedupe pixels.",
            },
            "problems": [
                {
                    "id": pid,
                    "layer": f"层 · {pid}",
                    "title": f"Live problem {pid}",
                    "scqa": {
                        "s": f"{pid} situation",
                        "c": f"{pid} complication",
                        "q": f"{pid} question",
                        "a": f"{pid} answer",
                    },
                    "evidence": [f"{pid} live evidence"],
                    "immediateActions": [f"{pid} live action"],
                    "pageOwner": "forensics",
                }
                for pid in EXPECTED_PROBLEM_IDS
            ],
        },
    }
    audit_file = root / "public-cross-audit.json"
    if corrupt_audit:
        audit_file.write_text("{not-valid-json", encoding="utf-8")
    else:
        audit_file.write_text(json.dumps(audit_payload, ensure_ascii=False), encoding="utf-8")

    for idx in range(1, 8):
        session_file = sessions_dir / f"2026-0{idx}-session.json"
        if corrupt_session and idx == 7:
            session_file.write_text("{broken", encoding="utf-8")
            continue
        session_payload = {
            "sessionId": f"live-session-0{idx}",
            "observedAt": f"2026-0{idx}-15",
            "methodologyVersion": "v2.3-playwright",
            "confidence": "medium" if idx == 7 else "low",
            "metrics": {
                "jsKb": 1400 + idx * 10,
                "pdpJsKb": 1600 + idx * 10,
                "thirdPartyFailures": 30 + idx,
                "lcp": 2.4 if idx == 7 else None,
            },
            "routes": [{"routeId": "homepage"}, {"routeId": "pdp-main"}],
        }
        session_file.write_text(json.dumps(session_payload), encoding="utf-8")


class TestWave3DiagnosticsDistill(unittest.TestCase):
    def test_dual_import_paths_work(self) -> None:
        mod_pkg = importlib.import_module("packages.operators.diagnostics_distill")
        mod_top = importlib.import_module("diagnostics_distill")
        self.assertTrue(hasattr(mod_pkg, "DiagnosticsDistillOperator"))
        self.assertTrue(hasattr(mod_top, "DiagnosticsDistillOperator"))
        self.assertTrue(callable(mod_top.load_momcozy_diagnostic_bundle))
        self.assertTrue(callable(mod_top.evaluate_guardrail))

    def test_golden_fixture_returns_all_10_views_and_invariants(self) -> None:
        with mock.patch.dict(os.environ, {ENV_AUDIT_DATA_DIR: ""}, clear=False):
            bundle = load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID)

        self.assertEqual(bundle.data_source_mode, "golden_fixture")
        self.assertEqual(bundle.tenant_id, TENANT_ID)
        self.assertEqual(bundle.store_id, STORE_ID)
        self.assertIsNone(bundle.audit_data_dir)

        # 1) DiagnosticNarrative: SCQA + 8 problems P1..P8
        self.assertEqual(tuple(p.id for p in bundle.narrative.problems), EXPECTED_PROBLEM_IDS)
        self.assertTrue(bundle.narrative.scqa.s and bundle.narrative.scqa.c)
        self.assertTrue(bundle.narrative.causal_chain)
        self.assertTrue(bundle.narrative.roi_matrix)
        self.assertEqual(bundle.narrative.tenant_id, TENANT_ID)
        self.assertEqual(bundle.narrative.store_id, STORE_ID)

        # 2) CrossAuditMatrix
        self.assertGreaterEqual(len(bundle.cross_audit.conclusions), 7)
        self.assertTrue(bundle.cross_audit.cross_matrix)
        self.assertTrue(bundle.cross_audit.contradictions)
        self.assertEqual(bundle.cross_audit.geo_baseline.best_overall_count, 0)
        self.assertEqual(bundle.cross_audit.geo_baseline.total_questions, 5)

        # 3) ForensicsSummary
        self.assertEqual(bundle.forensics.external.max_third_party_failures, 92)
        self.assertEqual(bundle.forensics.external.homepage_js_kb, 1903.0)
        self.assertTrue(bundle.forensics.attack_surface_priority)
        self.assertEqual(bundle.forensics.seo_technical.faceted_urls_count, 130)
        self.assertAlmostEqual(bundle.forensics.homepage_diagnosis.bounce_rate, 0.579, places=3)

        # 4) TrendsSummary
        self.assertEqual(bundle.trends.lcp_methodology_note.issue, "lcp_unobserved_in_timeout")
        self.assertEqual(len(bundle.trends.public_pilot.rows), 3)
        self.assertEqual(len(bundle.trends.observed_months), 7)

        # 5) GeoCompetitorLandscape: 10 exact DTC competitors
        comp_labels = {comp.label for comp in bundle.geo_competitors.competitors}
        self.assertEqual(len(bundle.geo_competitors.competitors), 10)
        self.assertEqual(comp_labels, set(EXPECTED_COMPETITOR_LABELS))

        # 6) MetricDictionaryModel: 5 categories, 30 metrics matching YAML
        cat_ids = {cat.id for cat in bundle.metric_dictionary.categories}
        self.assertEqual(cat_ids, set(EXPECTED_METRIC_CATEGORIES))
        dict_metric_ids = {m.id for cat in bundle.metric_dictionary.categories for m in cat.metrics}
        self.assertEqual(len(dict_metric_ids), 30)
        self.assertEqual(dict_metric_ids, EXPECTED_30_METRICS)

        # 7) DiagnosticGaps360: D1..D9 + G1..G11 = 20 dims in Layer A/B/C/D
        self.assertEqual(bundle.gaps_360.total_dimensions, 20)
        self.assertEqual({d.id for d in bundle.gaps_360.existing_dimensions}, set(EXPECTED_EXISTING_DIM_IDS))
        self.assertEqual({g.key for g in bundle.gaps_360.gaps}, set(EXPECTED_GAP_KEYS))
        self.assertEqual(set(bundle.gaps_360.layers.keys()), {"A", "B", "C", "D"})
        partitioned = [key for layer in ("A", "B", "C", "D") for key in bundle.gaps_360.layers[layer]]
        self.assertEqual(len(partitioned), 11)
        self.assertEqual(set(partitioned), set(EXPECTED_GAP_KEYS))

        # 8) CollectionSessionHistory: 7 sessions
        self.assertEqual(bundle.collection_history.total_sessions, 7)
        self.assertEqual(len(bundle.collection_history.sessions), 7)

        # 9) ExecutionSprintPlan: Now/Next/Later + hard conclusions
        self.assertTrue(bundle.execution_plan.sprint_now)
        self.assertTrue(bundle.execution_plan.sprint_next)
        self.assertTrue(bundle.execution_plan.sprint_later)
        self.assertTrue(bundle.execution_plan.hard_conclusions)

        # 10) DecisionSystemLedgers: all 5 ledgers
        self.assertEqual(len(bundle.decision_ledgers.owner_data_ledger.lanes), 9)
        self.assertEqual(len(bundle.decision_ledgers.ad_roi_decision_ledger.decisions), 3)
        self.assertEqual(len(bundle.decision_ledgers.experiment_closeout_flow.experiments), 3)
        self.assertEqual(len(bundle.decision_ledgers.sku_regional_growth_radar.opportunities), 4)
        self.assertGreaterEqual(len(bundle.decision_ledgers.geo_ai_search_scorecard.metrics), 5)

        # Frozen + extra="forbid" + cross-tenant mismatch rejected
        with self.assertRaises(ValidationError):
            bundle.store_id = "other"  # type: ignore[misc]
        tampered = bundle.model_dump()
        tampered["narrative"]["tenant_id"] = "tnt_other"
        with self.assertRaises(ValidationError):
            MomcozyDiagnosticBundle.model_validate(tampered)

    def test_live_audit_dir_argument_and_env_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            audit_root = Path(tmp_dir)
            _write_live_audit_fixture(audit_root)

            with mock.patch.dict(os.environ, {ENV_AUDIT_DATA_DIR: ""}, clear=False):
                bundle_arg = load_momcozy_diagnostic_bundle(
                    TENANT_ID,
                    STORE_ID,
                    audit_data_dir=audit_root,
                )
            self.assertEqual(bundle_arg.data_source_mode, "live_audit_dir")
            self.assertEqual(bundle_arg.generated_at, "2026-07-01T12:00:00Z")
            self.assertEqual(bundle_arg.forensics.external.homepage_js_kb, 1450.0)
            self.assertEqual(bundle_arg.forensics.external.max_third_party_failures, 41)
            self.assertEqual(bundle_arg.narrative.problems[0].title, "Live problem P1")
            self.assertEqual(bundle_arg.collection_history.total_sessions, 7)
            self.assertEqual(bundle_arg.collection_history.sessions[-1].session_id, "live-session-07")
            self.assertEqual(len(bundle_arg.trends.observed_months), 7)

            with mock.patch.dict(os.environ, {ENV_AUDIT_DATA_DIR: str(audit_root)}, clear=False):
                bundle_env = load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID)
            self.assertEqual(bundle_env.data_source_mode, "live_audit_dir")
            self.assertEqual(bundle_env.audit_data_dir, str(audit_root))
            self.assertEqual(bundle_env.collection_history.total_sessions, 7)

    def test_live_audit_dir_fail_closed_on_missing_or_corrupt(self) -> None:
        missing_path = Path("/nonexistent/abi_momcozy_audit_missing_dir")
        with self.assertRaises(FileNotFoundError):
            load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=missing_path)

        with tempfile.TemporaryDirectory() as tmp_empty:
            with self.assertRaises(FileNotFoundError):
                load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=tmp_empty)

        with tempfile.TemporaryDirectory() as tmp_corrupt_audit:
            _write_live_audit_fixture(Path(tmp_corrupt_audit), corrupt_audit=True)
            with self.assertRaises(ContractViolationError):
                load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=tmp_corrupt_audit)

        with tempfile.TemporaryDirectory() as tmp_corrupt_session:
            _write_live_audit_fixture(Path(tmp_corrupt_session), corrupt_session=True)
            with self.assertRaises(ContractViolationError):
                load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=tmp_corrupt_session)

        with tempfile.TemporaryDirectory() as tmp_no_sessions:
            root = Path(tmp_no_sessions)
            _write_live_audit_fixture(root)
            for sfile in (root / "sessions").glob("*.json"):
                sfile.unlink()
            with self.assertRaises(ContractViolationError):
                load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=root)

        with tempfile.TemporaryDirectory() as tmp_bad_external:
            root = Path(tmp_bad_external)
            _write_live_audit_fixture(root)
            audit_file = root / "public-cross-audit.json"
            data = json.loads(audit_file.read_text(encoding="utf-8"))
            data["external"]["homepageJsKb"] = "not-a-number"
            audit_file.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ContractViolationError):
                load_momcozy_diagnostic_bundle(TENANT_ID, STORE_ID, audit_data_dir=root)

        with self.assertRaises(ContractViolationError):
            load_momcozy_diagnostic_bundle("   ", STORE_ID)
        with self.assertRaises(ContractViolationError):
            load_momcozy_diagnostic_bundle(TENANT_ID, "")

    def test_metrics_registry_yaml_and_guardrail_evaluation(self) -> None:
        yaml_path = REPO_ROOT / "metrics_registry" / "metrics_v1.yaml"
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

        # Wave 1 top-level keys preserved
        for key in (
            "schema_version",
            "required_isolation_keys",
            "benchmark_profile",
            "denominator_conservation",
            "evidence_grades",
            "metrics",
        ):
            self.assertIn(key, raw)
        self.assertEqual(raw["schema_version"], "1.0")
        self.assertEqual(raw["required_isolation_keys"], ["tenant_id", "store_id"])
        self.assertEqual(raw["metrics"]["CM3"]["guardrail_floor_ratio"], 0.28)
        self.assertEqual(raw["metrics"]["CM1"]["unit"], "ratio")
        self.assertEqual(raw["metrics"]["CM2"]["formula"], "CM1 - fulfillment_cost - shipping_cost - payment_fee - return_loss")

        registry = load_metrics_v1()
        self.assertEqual(len(registry.metrics), 30)
        self.assertEqual(set(registry.metrics.keys()), EXPECTED_30_METRICS)
        self.assertEqual(len(list_metrics(tenant_id=TENANT_ID, store_id=STORE_ID)), 30)
        self.assertEqual(
            {m.category for m in list_metrics(tenant_id=TENANT_ID, store_id=STORE_ID)},
            set(EXPECTED_METRIC_CATEGORIES),
        )

        cm3_def = query_metric("CM3", tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertEqual(cm3_def.guardrail_floor, 0.28)
        self.assertEqual(cm3_def.guardrail_floor_ratio, 0.28)

        # CM3 0.28 floor guardrails
        cm3_pass = evaluate_guardrail("CM3", 0.284, tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertTrue(cm3_pass.passed)
        self.assertEqual(cm3_pass.status, "PASS")
        cm3_exact = evaluate_guardrail("CM3", 0.28, tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertTrue(cm3_exact.passed)
        cm3_fail = evaluate_guardrail("CM3", 0.279, tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertFalse(cm3_fail.passed)
        self.assertEqual(cm3_fail.status, "BREACH_FLOOR")
        self.assertEqual(cm3_fail.action_on_breach, "BLOCK_P0_AND_REQUIRE_L2_APPROVAL")

        # METAFIELD_MAX_BYTES 131072 ceiling guardrails
        mf_exact = evaluate_guardrail("METAFIELD_MAX_BYTES", 131072, tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertTrue(mf_exact.passed)
        self.assertEqual(mf_exact.status, "PASS")
        mf_fail = evaluate_guardrail("METAFIELD_MAX_BYTES", 131073, tenant_id=TENANT_ID, store_id=STORE_ID)
        self.assertFalse(mf_fail.passed)
        self.assertEqual(mf_fail.status, "BREACH_CEILING")
        self.assertEqual(mf_fail.action_on_breach, "BLOCK_P0_METAFIELD_LIMIT")

        # Isolation & invalid value rejection
        with self.assertRaises(ContractViolationError):
            query_metric("CM3", tenant_id="", store_id=STORE_ID)
        with self.assertRaises(ContractViolationError):
            list_metrics(tenant_id=TENANT_ID, store_id="  ")
        with self.assertRaises(ContractViolationError):
            evaluate_guardrail("CM3", True, tenant_id=TENANT_ID, store_id=STORE_ID)  # type: ignore[arg-type]
        with self.assertRaises(ContractViolationError):
            evaluate_guardrail("CM3", float("nan"), tenant_id=TENANT_ID, store_id=STORE_ID)
        with self.assertRaises(ContractViolationError):
            query_metric("UNKNOWN_METRIC", tenant_id=TENANT_ID, store_id=STORE_ID)

    def test_operator_dispatch_and_zero_dynamic_sql(self) -> None:
        op = DiagnosticsDistillOperator()
        desc = op.describe()
        self.assertEqual(desc.domain, "diagnostics_distill")
        self.assertTrue(desc.read_only)

        ctx = OperatorContext(tenant_id=TENANT_ID, store_id=STORE_ID, brand_id="brd_momcozy")

        with mock.patch.dict(os.environ, {ENV_AUDIT_DATA_DIR: ""}, clear=False):
            res_bundle = op.execute(ctx, {"action": "load_bundle"})
        self.assertEqual(res_bundle.status, "PASS")
        self.assertEqual(res_bundle.payload["data_source_mode"], "golden_fixture")

        res_list = op.execute(ctx, {"action": "list_metrics", "category": "tech"})
        self.assertEqual(res_list.status, "PASS")
        self.assertEqual(res_list.payload["count"], 10)

        res_metric = op.execute(ctx, {"action": "query_metric", "metric_id": "METAFIELD_MAX_BYTES"})
        self.assertEqual(res_metric.status, "PASS")
        self.assertEqual(res_metric.payload["guardrail_ceiling"], 131072.0)

        res_blocked = op.execute(ctx, {"action": "evaluate_guardrail", "metric_id": "CM3", "value": 0.25})
        self.assertEqual(res_blocked.status, "BLOCKED")
        self.assertFalse(res_blocked.payload["passed"])

        with self.assertRaises(ContractViolationError):
            op.execute(ctx, {"action": "load_bundle", "tenant_id": "tnt_other"})

        # Static audit: zero dynamic SQL strings across diagnostics_distill
        pkg_dir = OPERATORS_ROOT / "diagnostics_distill"
        py_files = sorted(pkg_dir.rglob("*.py"))
        self.assertTrue(py_files)
        hits: list[str] = []
        for py_file in py_files:
            text = py_file.read_text(encoding="utf-8")
            for match in _SQL_PATTERN.finditer(text):
                hits.append(f"{py_file.name}: {match.group(0)}")
        self.assertEqual(hits, [], f"Unexpected SQL string detected: {hits}")

        # Sanity check build_golden_bundle alias matches loader output
        direct = build_golden_bundle(TENANT_ID, STORE_ID)
        self.assertEqual(direct.data_source_mode, "golden_fixture")


if __name__ == "__main__":
    unittest.main()
