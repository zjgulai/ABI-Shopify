"""Wave 3 tests for growth_inv_ops, voc_audit_ops, and catalog/growth control-plane loop."""

from __future__ import annotations

import asyncio
import importlib
import sys
import unittest
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTROL_PLANE_ROOT = REPO_ROOT / "packages" / "control-plane"
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
for _path in (str(REPO_ROOT), str(CONTROL_PLANE_ROOT), str(OPERATORS_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from base import ContractViolationError, OperatorContext  # noqa: E402
from control_plane.app import create_app  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.repository import InMemoryControlPlaneRepository  # noqa: E402
from control_plane.seed_data import (  # noqa: E402
    MOMCOZY_BRAND_ID,
    MOMCOZY_DOMAIN,
    MOMCOZY_STORE_ID,
    MOMCOZY_TENANT_ID,
)
from growth_inv_ops import (  # noqa: E402
    GrowthInvOpsOperator,
    evaluate_ad_campaigns,
    localize_conversion_drop,
)
from voc_audit_ops import (  # noqa: E402
    VocAuditOpsOperator,
    analyze_voc_misunderstandings,
)

CTX_US = RequestTenantStoreContext(
    tenant_id=MOMCOZY_TENANT_ID,
    store_id=MOMCOZY_STORE_ID,
    brand_id=MOMCOZY_BRAND_ID,
    myshopify_domain=MOMCOZY_DOMAIN,
)
CTX_EU = RequestTenantStoreContext(
    tenant_id=MOMCOZY_TENANT_ID,
    store_id="str_momcozy_eu",
    brand_id=MOMCOZY_BRAND_ID,
    myshopify_domain="momcozy-eu.myshopify.com",
)


def _headers(ctx: RequestTenantStoreContext) -> dict[str, str]:
    return {
        "x-tenant-id": ctx.tenant_id,
        "x-store-id": ctx.store_id,
    }


async def _req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers, json=json_body)


class TestWave3GrowthAndVocOperators(unittest.TestCase):
    def test_dual_import_paths_work(self) -> None:
        g_pkg = importlib.import_module("packages.operators.growth_inv_ops")
        v_pkg = importlib.import_module("packages.operators.voc_audit_ops")
        self.assertEqual(g_pkg.GrowthInvOpsOperator().describe().domain, "growth_inv_ops")
        self.assertEqual(v_pkg.VocAuditOpsOperator().describe().domain, "voc_audit_ops")

    def test_growth_evaluate_ad_campaigns_golden_and_contract(self) -> None:
        payload = {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "campaigns": [
                {
                    "campaign_id": "CMP-META-089",
                    "channel": "Meta",
                    "campaign_name": "Meta · 产后场景放量组 (SKU-MC-089)",
                    "sku": "SKU-MC-089",
                    "spend_7d_usd": 14200,
                    "platform_roas": 3.10,
                    "real_net_margin_ratio": 0.214,
                    "inventory_days": 0.0,
                    "stock_units": 0,
                },
                {
                    "campaign_id": "CMP-GOOGLE-S12P",
                    "channel": "Google",
                    "campaign_name": "Google · S12 Pro 核心词",
                    "sku": "SKU-MC-S12P",
                    "spend_7d_usd": 9850,
                    "platform_roas": 3.42,
                    "real_net_margin_ratio": 0.262,
                    "inventory_days": 1.8,
                    "stock_units": 42,
                },
                {
                    "campaign_id": "CMP-TIKTOK-M9",
                    "channel": "TikTok",
                    "campaign_name": "TikTok · M9 便携对比",
                    "sku": "SKU-MC-M09",
                    "spend_7d_usd": 6400,
                    "platform_roas": 3.85,
                    "real_net_margin_ratio": 0.338,
                    "inventory_days": 18.0,
                    "stock_units": 540,
                },
            ],
        }
        out = evaluate_ad_campaigns(payload)
        by_id = {d.campaign_id: d for d in out.decisions}
        self.assertEqual(by_id["CMP-META-089"].tier, "P0")
        self.assertEqual(by_id["CMP-META-089"].action_label, "立即暂停")
        self.assertEqual(by_id["CMP-META-089"].cta_label, "申请暂停")
        self.assertEqual(by_id["CMP-META-089"].spend_7d_label, "$14,200")
        self.assertEqual(by_id["CMP-META-089"].real_net_margin_pct_label, "21.4%")
        self.assertEqual(by_id["CMP-META-089"].stock_label, "0 件")

        self.assertEqual(by_id["CMP-GOOGLE-S12P"].tier, "P1")
        self.assertEqual(by_id["CMP-GOOGLE-S12P"].action_label, "降预算 30%")
        self.assertEqual(by_id["CMP-GOOGLE-S12P"].cta_label, "申请降额")
        self.assertEqual(by_id["CMP-GOOGLE-S12P"].spend_7d_label, "$9,850")
        self.assertEqual(by_id["CMP-GOOGLE-S12P"].stock_label, "1.8 天")

        self.assertEqual(by_id["CMP-TIKTOK-M9"].tier, "P2")
        self.assertEqual(by_id["CMP-TIKTOK-M9"].action_label, "适合加预算")
        self.assertEqual(by_id["CMP-TIKTOK-M9"].cta_label, "申请放量")
        self.assertEqual(by_id["CMP-TIKTOK-M9"].stock_label, "18 天")

        # Missing critical field, extra field, bool-as-number -> ContractViolationError
        missing = {**payload, "campaigns": [{k: v for k, v in payload["campaigns"][0].items() if k != "real_net_margin_ratio"}]}
        with self.assertRaises(ContractViolationError):
            evaluate_ad_campaigns(missing)
        with self.assertRaises(ContractViolationError):
            evaluate_ad_campaigns({**payload, "unexpected_key": 1})
        bool_bad = {**payload, "campaigns": [{**payload["campaigns"][0], "stock_units": False}]}
        with self.assertRaises(ContractViolationError):
            evaluate_ad_campaigns(bool_bad)

        # Operator dispatch + tenant isolation mismatch guard
        op = GrowthInvOpsOperator()
        ctx = OperatorContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)
        res = op.execute(ctx, {"request": {"action": "evaluate_ad_campaigns", **payload}})
        self.assertEqual(res.status, "ACTION_REQUIRED")
        self.assertEqual(res.payload["result"]["p0_count"], 1)
        wrong_ctx = OperatorContext(tenant_id="tnt_other", store_id=MOMCOZY_STORE_ID)
        with self.assertRaises(ContractViolationError):
            op.execute(wrong_ctx, {"request": {"action": "evaluate_ad_campaigns", **payload}})

    def test_growth_localize_conversion_drop_golden_and_contract(self) -> None:
        payload = {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "sku": "SKU-MC-S12P",
            "product_name": "S12 Pro",
            "steps": [
                {"step_order": 1, "label": "进站流量", "metric_value_label": "+4.2%", "delta_pct": 4.2},
                {"step_order": 2, "label": "详情页转化", "metric_value_label": "-18.6%", "delta_pct": -18.6},
                {"step_order": 3, "label": "加购率", "metric_value_label": "-2.1%", "delta_pct": -2.1},
                {"step_order": 4, "label": "支付成功率", "metric_value_label": "98.4%", "delta_pct": None, "is_rate_absolute": True},
                {"step_order": 5, "label": "客单价", "metric_value_label": "$138.50", "delta_pct": None, "is_rate_absolute": True},
            ],
        }
        out = localize_conversion_drop(payload)
        self.assertIsNotNone(out.sole_root_cause_step)
        assert out.sole_root_cause_step is not None
        self.assertEqual(out.sole_root_cause_step.step_order, 2)
        self.assertTrue(out.sole_root_cause_step.is_sole_root_cause)
        self.assertEqual(out.sole_root_cause_step.tag_label, "唯一主因")
        self.assertEqual(out.steps[0].display_line, "1. 进站流量 +4.2%")
        self.assertEqual(out.steps[1].display_line, "2. 详情页转化 -18.6%")
        self.assertEqual(out.steps[4].display_line, "5. 客单价 $138.50")

        with self.assertRaises(ContractViolationError):
            localize_conversion_drop({**payload, "steps": payload["steps"][:4]})

        op = GrowthInvOpsOperator()
        ctx = OperatorContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)
        op_res = op.execute(ctx, {"request": {"action": "localize_conversion_drop", **payload}})
        self.assertEqual(op_res.status, "LOCALIZED")

    def test_voc_analyze_misunderstandings_golden_and_contract(self) -> None:
        payload = {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "window_days": 14,
            "total_negative_reviews": 249,
            "clusters": [
                {
                    "cluster_id": "VOC-S12P-SUCTION",
                    "sku": "SKU-MC-S12P",
                    "product_name": "S12 Pro",
                    "issue_phrase": "吸力弱/漏奶",
                    "review_count": 47,
                    "category": "misunderstanding",
                    "sample_quotes": ["没注意喇叭罩尺寸"],
                    "root_cause_plain": "缺少选码指引",
                    "current_pdp_copy": "Standard 24mm flange.",
                    "suggested_pdp_copy": "先测尺寸再选喇叭罩并扣紧鸭嘴阀。",
                    "estimated_monthly_saving_usd": 6200,
                },
                {
                    "cluster_id": "VOC-BRA-SIZING",
                    "sku": "SKU-MC-BRA",
                    "product_name": "无痕哺乳文胸",
                    "issue_phrase": "尺码偏小",
                    "review_count": 29,
                    "category": "misunderstanding",
                    "sample_quotes": ["建议拍大一码写在最下面"],
                    "root_cause_plain": "尺码提示位置靠后",
                    "current_pdp_copy": "Available S-XL.",
                    "suggested_pdp_copy": "孕晚期建议拍大一码。",
                    "estimated_monthly_saving_usd": 3800,
                },
                {
                    "cluster_id": "VOC-M9-CLEANING",
                    "sku": "SKU-MC-M09",
                    "product_name": "M9",
                    "issue_phrase": "清洗说明不清",
                    "review_count": 10,
                    "category": "misunderstanding",
                    "sample_quotes": ["不知道主机能不能泡水"],
                    "root_cause_plain": "部件清洗说明不直观",
                    "current_pdp_copy": "Easy to clean.",
                    "suggested_pdp_copy": "硅胶可煮，主机擦拭。",
                    "estimated_monthly_saving_usd": 1400,
                },
                {
                    "cluster_id": "VOC-HW-MOTOR",
                    "sku": "SKU-MC-S12P",
                    "product_name": "S12 Pro",
                    "issue_phrase": "电机异响",
                    "review_count": 14,
                    "category": "hardware_defect",
                    "sample_quotes": ["电机噪音变大"],
                    "root_cause_plain": "疑似批次硬件问题",
                    "current_pdp_copy": "Low noise.",
                    "suggested_pdp_copy": "转品控排查。",
                    "estimated_monthly_saving_usd": 0,
                },
            ],
        }
        out = analyze_voc_misunderstandings(payload)
        self.assertEqual(out.fixable_count, 86)
        self.assertEqual(out.fixable_count_label, "86 条")
        self.assertEqual(out.fixable_ratio, round(86 / 249, 4))
        self.assertEqual(out.isolated_defect_count, 14)
        self.assertEqual(len(out.misunderstanding_clusters), 3)
        self.assertEqual(len(out.isolated_defect_clusters), 1)
        self.assertIn("S12 Pro · 47 条", out.misunderstanding_clusters[0].card_title)
        self.assertIn("无痕哺乳文胸 · 29 条", out.misunderstanding_clusters[1].card_title)

        # Missing required key & cluster sum exceeding total -> ContractViolationError
        with self.assertRaises(ContractViolationError):
            analyze_voc_misunderstandings({k: v for k, v in payload.items() if k != "total_negative_reviews"})
        with self.assertRaises(ContractViolationError):
            analyze_voc_misunderstandings({**payload, "total_negative_reviews": 50})
        with self.assertRaises(ContractViolationError):
            analyze_voc_misunderstandings({**payload, "extra": True})

        op = VocAuditOpsOperator()
        ctx = OperatorContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)
        res = op.execute(ctx, {"request": {"action": "analyze_voc_misunderstandings", **payload}})
        self.assertEqual(res.status, "REWRITE_CANDIDATES")


class TestWave3CatalogGrowthControlPlaneLoop(unittest.TestCase):
    def test_seeded_proposals_include_plain_language_fields(self) -> None:
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        items = repo.list_proposals(CTX_US)
        self.assertEqual(len(items), 5)
        required_plain = (
            "plain_title",
            "plain_gain_label",
            "plain_remaining_label",
            "plain_check_lights",
            "plain_before_items",
            "plain_after_items",
            "e2e_replay_summary",
        )
        forbidden_jargon = (
            "waitpoint",
            "scqa",
            "openrefine",
            "key collision",
            "levenshtein",
            "pg16 rls",
            "policy_field_exceptions",
            "kek+dek",
            "pgvector",
            "cron:",
            "ledger_mutations",
            "dry_run_diff_json",
            "gate_results_json",
        )
        for item in items:
            # Wave 2 fields preserved
            self.assertIn("dry_run_diff_json", item)
            self.assertIn("gate_results_json", item)
            self.assertIn("evidences_json", item)
            for key in required_plain:
                self.assertIn(key, item)
                self.assertTrue(item[key])
            plain_blob = " ".join(
                [
                    str(item["plain_title"]),
                    str(item["plain_gain_label"]),
                    str(item["plain_remaining_label"]),
                    str(item["plain_check_lights"]),
                    str(item["plain_before_items"]),
                    str(item["plain_after_items"]),
                    str(item["e2e_replay_summary"]),
                ]
            ).lower()
            for term in forbidden_jargon:
                self.assertNotIn(term, plain_blob)

    def test_full_asgi_catalog_growth_approval_rollback_and_isolation(self) -> None:
        async def _run() -> None:
            app = create_app(repository=InMemoryControlPlaneRepository(seed_momcozy=True))

            # Baseline proposals = 5
            base_props = await _req(app, "GET", "/api/v2/proposals?status=WAITING_APPROVAL", headers=_headers(CTX_US))
            self.assertEqual(base_props.status_code, 200)
            self.assertEqual(base_props.json()["total"], 5)

            # 1) GET /api/v2/catalog/overview
            cat = await _req(app, "GET", "/api/v2/catalog/overview", headers=_headers(CTX_US))
            self.assertEqual(cat.status_code, 200)
            cat_data = cat.json()
            self.assertEqual(cat_data["summary_cards"][0]["value"], "1,284 个")
            self.assertEqual(cat_data["summary_cards"][1]["value"], "21 个")
            self.assertEqual(cat_data["summary_cards"][2]["value"], "18 组")
            self.assertEqual(len(cat_data["duplicate_clusters"]), 2)
            self.assertEqual(cat_data["duplicate_clusters"][0]["canonical_label"], "24mm Flange")
            self.assertEqual(cat_data["duplicate_clusters"][0]["affected_products"], 14)
            self.assertEqual(cat_data["duplicate_clusters"][1]["canonical_label"], "Silicone Duckbill Valve")
            self.assertEqual(cat_data["duplicate_clusters"][1]["affected_products"], 9)
            sku_map = {item["sku"]: item for item in cat_data["sku_audits"]}
            self.assertEqual(sku_map["SKU-MC-S12P"]["catalog_status"], "WARNING")
            self.assertGreaterEqual(sku_map["SKU-MC-S12P"]["metafield_kb"], 113.0)
            self.assertEqual(sku_map["SKU-MC-G04"]["catalog_status"], "EXEMPT_NORMAL")
            self.assertEqual(sku_map["SKU-MC-M09"]["catalog_status"], "BLOCKED")
            self.assertEqual(sku_map["SKU-MC-B12"]["catalog_status"], "READY_TO_DRAFT")
            self.assertEqual(len(cat_data["image_audits"]), 2)
            self.assertTrue(cat_data["image_audits"][0]["passed"])
            self.assertFalse(cat_data["image_audits"][1]["passed"])
            baseline_rows_sha = cat_data["attribute_rows_sha256"]

            # 2) POST merge -> SHA-256 captured + proposal count becomes 6
            merged = await _req(app, "POST", "/api/v2/catalog/recipes/merge", headers=_headers(CTX_US), json_body={})
            self.assertEqual(merged.status_code, 200)
            merge_data = merged.json()
            self.assertEqual(merge_data["before_sha256"], baseline_rows_sha)
            self.assertNotEqual(merge_data["after_sha256"], merge_data["before_sha256"])
            self.assertEqual(merge_data["pending_count"], 6)

            # Duplicate merge while active blocked (409)
            dup_merge = await _req(app, "POST", "/api/v2/catalog/recipes/merge", headers=_headers(CTX_US), json_body={})
            self.assertEqual(dup_merge.status_code, 409)

            # Cross-store isolation: EU returns EU-isolated SKUs (no US SKU leak) and cannot revert US merge;
            # an unseeded store context remains completely empty.
            eu_cat = await _req(app, "GET", "/api/v2/catalog/overview", headers=_headers(CTX_EU))
            self.assertEqual(eu_cat.status_code, 200)
            eu_skus = {item["sku"] for item in eu_cat.json()["sku_audits"]}
            self.assertIn("SKU-EU-S12P", eu_skus)
            self.assertNotIn("SKU-MC-S12P", eu_skus)
            unseeded_headers = {"x-tenant-id": "tnt_unseeded", "x-store-id": "str_unseeded_isolated"}
            empty_cat = await _req(app, "GET", "/api/v2/catalog/overview", headers=unseeded_headers)
            self.assertEqual(empty_cat.status_code, 200)
            self.assertEqual(empty_cat.json()["sku_audits"], [])
            eu_rev = await _req(app, "POST", "/api/v2/catalog/recipes/revert", headers=_headers(CTX_EU))
            self.assertEqual(eu_rev.status_code, 404)

            # 3) POST revert -> SHA-256 exact match + proposal count back to 5
            reverted = await _req(app, "POST", "/api/v2/catalog/recipes/revert", headers=_headers(CTX_US))
            self.assertEqual(reverted.status_code, 200)
            rev_data = reverted.json()
            self.assertTrue(rev_data["sha256_match"])
            self.assertEqual(rev_data["restored_sha256"], baseline_rows_sha)
            self.assertEqual(rev_data["pending_count"], 5)

            # 4) SKU-MC-M09 blocked with HTTP 422 (missing specs AND unverified specs)
            m09_block = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-MC-M09/draft-proposal",
                headers=_headers(CTX_US),
                json_body={},
            )
            self.assertEqual(m09_block.status_code, 422)
            self.assertIn("SPEC_REQUIRED_MISSING", m09_block.json()["detail"])

            m09_unverified = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-MC-M09/draft-proposal",
                headers=_headers(CTX_US),
                json_body={"supplied_specs": {"suction_mmhg": 290, "battery_mah": 1200}},
            )
            self.assertEqual(m09_unverified.status_code, 422)
            self.assertIn("SPEC_PROVENANCE_MISMATCH", m09_unverified.json()["detail"])

            # Still 5 pending after blocked attempts
            still_5 = await _req(app, "GET", "/api/v2/proposals?status=WAITING_APPROVAL", headers=_headers(CTX_US))
            self.assertEqual(still_5.json()["total"], 5)

            # SKU-MC-M09 succeeds once verified specs match provenance -> pending 6
            m09_ok = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-MC-M09/draft-proposal",
                headers=_headers(CTX_US),
                json_body={
                    "supplied_specs": {"suction_mmhg": 290, "battery_mah": 1200},
                    "verified_spec_source": {"suction_mmhg": 290, "battery_mah": 1200},
                },
            )
            self.assertEqual(m09_ok.status_code, 200)
            self.assertEqual(m09_ok.json()["proposal"]["after_snapshot_json"]["status"], "DRAFT")
            self.assertEqual(m09_ok.json()["pending_count"], 6)

            # SKU-MC-B12 creates real WAITING_APPROVAL DRAFT proposal -> pending 7
            b12_draft = await _req(
                app,
                "POST",
                "/api/v2/catalog/products/SKU-MC-B12/draft-proposal",
                headers=_headers(CTX_US),
                json_body={},
            )
            self.assertEqual(b12_draft.status_code, 200)
            self.assertEqual(b12_draft.json()["proposal"]["after_snapshot_json"]["status"], "DRAFT")
            self.assertEqual(b12_draft.json()["pending_count"], 7)

            # 5) GET /api/v2/growth/overview
            growth = await _req(app, "GET", "/api/v2/growth/overview", headers=_headers(CTX_US))
            self.assertEqual(growth.status_code, 200)
            g_data = growth.json()
            kpi_vals = [k["value"] for k in g_data["kpis"]]
            self.assertEqual(kpi_vals[:3], ["3.42x", "2.18x", "$4,820"])
            self.assertTrue(kpi_vals[3].startswith("86 条"))
            self.assertEqual(g_data["funnel_localization"]["sole_root_cause_step"]["step_order"], 2)
            self.assertEqual(len(g_data["voc_cards"]), 2)
            self.assertGreaterEqual(len(g_data["isolated_defect_clusters"]), 1)

            # 6) POST ad-action proposal -> pending 8
            ad_resp = await _req(
                app,
                "POST",
                "/api/v2/growth/proposals/ad-action",
                headers=_headers(CTX_US),
                json_body={"campaign_id": "CMP-META-089"},
            )
            self.assertEqual(ad_resp.status_code, 200)
            ad_prop_id = ad_resp.json()["proposal_id"]
            self.assertEqual(ad_resp.json()["action_code"], "PAUSE")
            self.assertEqual(ad_resp.json()["pending_count"], 8)

            # 7) Isolated hardware defect VOC cluster blocked (422)
            hw_block = await _req(
                app,
                "POST",
                "/api/v2/growth/proposals/voc-rewrite",
                headers=_headers(CTX_US),
                json_body={"cluster_id": "VOC-HW-MOTOR"},
            )
            self.assertEqual(hw_block.status_code, 422)

            # Valid misunderstanding VOC rewrite -> pending 9
            voc_resp = await _req(
                app,
                "POST",
                "/api/v2/growth/proposals/voc-rewrite",
                headers=_headers(CTX_US),
                json_body={"cluster_id": "VOC-S12P-SUCTION"},
            )
            self.assertEqual(voc_resp.status_code, 200)
            self.assertEqual(voc_resp.json()["pending_count"], 9)

            # Cross-store isolation on new proposal
            eu_get = await _req(app, "GET", f"/api/v2/proposals/{ad_prop_id}", headers=_headers(CTX_EU))
            self.assertEqual(eu_get.status_code, 404)

            # Approve ad proposal -> READBACK_PASSED ledger row + pending 7
            approved = await _req(
                app,
                "POST",
                f"/api/v2/proposals/{ad_prop_id}/approve",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": f"idem-w3-{ad_prop_id}", "actor_id": "ops_lead"},
            )
            self.assertEqual(approved.status_code, 200)
            mutation_id = approved.json()["mutation"]["mutation_id"]
            before_hash = approved.json()["mutation"]["before_state_hash"]

            # Rollback -> hash_verified=True & after_state_hash == target.before_state_hash
            rolled = await _req(
                app,
                "POST",
                f"/api/v2/ledger/{mutation_id}/rollback",
                headers=_headers(CTX_US),
                json_body={"idempotency_key": f"rb-w3-{mutation_id}", "actor_id": "ops_lead", "reason": "wave3 verify"},
            )
            self.assertEqual(rolled.status_code, 200)
            self.assertTrue(rolled.json()["hash_verified"])
            self.assertEqual(rolled.json()["rollback_mutation"]["after_state_hash"], before_hash)

            # Cross-store isolation on growth overview: EU sees EU-isolated campaigns only; unseeded stays empty
            eu_growth = await _req(app, "GET", "/api/v2/growth/overview", headers=_headers(CTX_EU))
            self.assertEqual(eu_growth.status_code, 200)
            eu_camp_ids = {item["campaign_id"] for item in eu_growth.json()["ad_campaigns"]}
            self.assertIn("CMP-EU-META-DE", eu_camp_ids)
            self.assertNotIn("CMP-META-089", eu_camp_ids)
            empty_growth = await _req(
                app,
                "GET",
                "/api/v2/growth/overview",
                headers={"x-tenant-id": "tnt_unseeded", "x-store-id": "str_unseeded_isolated"},
            )
            self.assertEqual(empty_growth.status_code, 200)
            self.assertEqual(empty_growth.json()["ad_campaigns"], [])

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
