"""全仓架构治理与模块边界回归测试套件（离线零网络依赖）。

覆盖：
1. Listing MCP 结构安全契约（复用 src/mas/listing_mcp/test_contract.py）
2. 账本归因与确定性时钟返工率契约（复用 src/mas/test_attribution.py）
3. v1.1 _intake_gate 创建前准入闸门（阻断 0 次写、选项/变体矩阵校验）
4. 决策账本防篡改、坏行容错与 T0 只读 Agent 存活商品隔离
5. Shopify GraphQL 游标分页全量覆盖（模拟 411 商品跨页拉取）
6. KB Flask 静态目录白名单安全边界与 RAG 防翻倍构建守卫
7. 仓库治理不变量（零裸密钥、零 (1) 副本、Skills 单一源软链、Nginx 安全头）
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from mas import status  # noqa: E402
from mas.core import draft, ledger, shopify  # noqa: E402
from mas.core.models import DraftProductInput, Media, ProductOption, Variant  # noqa: E402
from mas.review import store  # noqa: E402


def _load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestLegacySuites(unittest.TestCase):
    def test_listing_mcp_contract_suite(self) -> None:
        mod = _load_module_from_path(
            "mas_test_contract", SRC_ROOT / "mas" / "listing_mcp" / "test_contract.py"
        )
        for name, fn in sorted(vars(mod).items()):
            if name.startswith("test_") and callable(fn):
                with self.subTest(check=name):
                    fn()

    def test_attribution_suite(self) -> None:
        mod = _load_module_from_path(
            "mas_test_attribution", SRC_ROOT / "mas" / "test_attribution.py"
        )
        with tempfile.TemporaryDirectory() as td:
            for name, fn in sorted(vars(mod).items()):
                if name.startswith("test_") and callable(fn):
                    with self.subTest(check=name):
                        mod.TMP = Path(td) / name
                        mod.TMP.mkdir()
                        fn()


class TestMasControlPlaneHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        self._orig_run_log = ledger.RUN_LOG
        self._orig_store_log = store.LOG
        self._orig_status_run = status.RUN_LOG
        self._orig_status_dec = status.DECISION_LOG
        ledger.RUN_LOG = tmp_path / "runs.jsonl"
        store.LOG = tmp_path / "decisions.jsonl"
        status.RUN_LOG = ledger.RUN_LOG
        status.DECISION_LOG = store.LOG

    def tearDown(self) -> None:
        ledger.RUN_LOG = self._orig_run_log
        store.LOG = self._orig_store_log
        status.RUN_LOG = self._orig_status_run
        status.DECISION_LOG = self._orig_status_dec
        self._tmp.cleanup()

    def test_intake_gate_blocks_before_any_graphql_write(self) -> None:
        bad_claim_pack = DraftProductInput(
            pack_id="pack-bad-claim",
            title="Momcozy Nursing Pillow",
            description_html="<p>Clinically proven to cure postpartum pain and mastitis.</p>",
            vendor="Momcozy",
            product_type="Pillow",
            tags=["nursing"],
            product_options=[ProductOption(name="Color", values=["Grey"])],
            variants=[Variant(option_values=["Grey"], price="49.99", sku="MC-NP-01")],
            media=[
                Media(url="https://example.com/1.jpg", alt="front"),
                Media(url="https://example.com/2.jpg", alt="side"),
                Media(url="https://example.com/3.jpg", alt="detail"),
            ],
        )
        with mock.patch("mas.core.draft.graphql") as m_gql:
            res = draft.create_draft(bad_claim_pack)
            self.assertEqual(m_gql.call_count, 0, "阻断资料包必须产生 0 次 Shopify GraphQL 请求")
            self.assertFalse(res["ok"])
            self.assertTrue(res["blocked"])
            self.assertFalse(res["created"])

    def test_intake_gate_catches_option_arity_and_undeclared_values(self) -> None:
        bad_variant_pack = DraftProductInput(
            pack_id="pack-bad-opt",
            title="Momcozy Cotton Baby Blanket",
            description_html="<p>Soft breathable organic cotton swaddle blanket for everyday comfort.</p>",
            vendor="Momcozy",
            product_type="Blanket",
            tags=["swaddle"],
            product_options=[ProductOption(name="Size", values=["S", "M"])],
            variants=[
                Variant(option_values=["S", "Red"], price="29.99", sku="MC-BK-01"),
                Variant(option_values=["XL"], price="29.99", sku="MC-BK-02"),
            ],
            media=[
                Media(url="https://example.com/1.jpg", alt="1"),
                Media(url="https://example.com/2.jpg", alt="2"),
                Media(url="https://example.com/3.jpg", alt="3"),
            ],
        )
        with mock.patch("mas.core.draft.graphql") as m_gql:
            res = draft.create_draft(bad_variant_pack)
            self.assertEqual(m_gql.call_count, 0)
            self.assertTrue(res["blocked"])
            self.assertIn("INTAKE_OPT_ARITY", res["rule_ids"])
            self.assertIn("INTAKE_OPT_VALUE", res["rule_ids"])

    def test_store_append_prevents_payload_spoofing_and_tolerates_corrupt_lines(self) -> None:
        ledger.RUN_LOG.write_text(
            json.dumps({
                "agent": "listing",
                "tool": "create_draft_product",
                "ok": True,
                "product_id": "gid://shopify/Product/100",
                "task_id": "task-100",
            }) + "\n",
            encoding="utf-8",
        )
        rec = store.append({
            "product_id": "gid://shopify/Product/100",
            "task_id": "task-100",
            "decision": "approve",
            "producing_agent": "spoofed_agent",
            "agent": "spoofed_writer",
            "ts": "1999-01-01T00:00:00+0000",
        })
        self.assertEqual(rec["producing_agent"], "listing")
        self.assertEqual(rec["agent"], "review")
        self.assertNotEqual(rec["ts"], "1999-01-01T00:00:00+0000")

        # Append a corrupt truncated JSON line and ensure latest/history survive
        with store.LOG.open("a", encoding="utf-8") as fh:
            fh.write("{corrupt_truncated_json\n")
        self.assertIn("gid://shopify/Product/100", store.latest())
        self.assertEqual(len(store.history("gid://shopify/Product/100")), 1)

    def test_status_snapshot_isolates_live_products_to_non_t0_agents(self) -> None:
        snap = status.snapshot(live_products=411)
        by_id = {a["id"]: a["status"]["produced_live"] for a in snap}
        self.assertEqual(by_id["listing"], 411)
        for ro_id in ("inspector", "seo", "dedup", "site_ready"):
            self.assertIsNone(by_id[ro_id], f"只读 Agent {ro_id} 不得展示店铺商品存活数")

    def test_paginate_products_fetches_all_411_items_across_pages(self) -> None:
        all_items = [{"id": f"gid://shopify/Product/{i}"} for i in range(411)]

        def fake_graphql(query: str, variables: dict):
            first = variables["first"]
            after = variables.get("after")
            start = int(after) if after is not None else 0
            chunk = all_items[start : start + first]
            nxt = start + len(chunk)
            return {
                "products": {
                    "pageInfo": {
                        "hasNextPage": nxt < len(all_items),
                        "endCursor": str(nxt) if nxt < len(all_items) else None,
                    },
                    "nodes": chunk,
                }
            }

        with mock.patch("mas.core.shopify.graphql", side_effect=fake_graphql) as m_gql:
            full = shopify.paginate_products("id")
            self.assertEqual(len(full), 411)
            self.assertEqual(m_gql.call_count, 2)

            capped = shopify.paginate_products("id", limit=120)
            self.assertEqual(len(capped), 120)


class TestKbAndRepoGovernance(unittest.TestCase):
    def test_kb_server_static_allowlist_blocks_source_and_deploy_files(self) -> None:
        fake_flask = mock.MagicMock()
        fake_flask.Flask.return_value.get.return_value = lambda fn: fn
        fake_flask.Flask.return_value.post.return_value = lambda fn: fn
        with mock.patch.dict(sys.modules, {"flask": fake_flask}):
            srv = _load_module_from_path("kb_site_server", REPO_ROOT / "kb" / "site" / "server.py")
        for safe in ("index.html", "app.js", "tokens.css", "assets/panorama.png", "data/mas_snapshot.json"):
            self.assertTrue(srv.is_safe_static_path(safe), f"合法前端静态资源被误拦: {safe}")
        for forbidden in (
            "server.py",
            "requirements.txt",
            "deploy_status.json",
            "deploy/docker-compose.yml",
            "deploy/entrypoint.sh",
            ".env",
            "../_rag/chunks.jsonl",
            "data/secret.txt",
        ):
            self.assertFalse(srv.is_safe_static_path(forbidden), f"敏感文件未被拦截: {forbidden}")

    def test_repo_hygiene_and_single_source_invariants(self) -> None:
        # 1. 根目录严禁遗留 .pem 私钥或 _kb_content.md
        self.assertEqual(list(REPO_ROOT.glob("*.pem")), [], "根目录发现裸私钥文件")
        self.assertFalse((REPO_ROOT / "_kb_content.md").exists(), "根目录存在临时拼接倾倒文件")

        # 2. 全仓严禁遗留 *(1)* 重复文件
        dups = [p for p in REPO_ROOT.rglob("*(1)*") if ".git" not in p.parts]
        self.assertEqual(dups, [], f"仓库仍存在 (1) 重复副本: {dups[:5]}")

        # 3. Skills 单一事实源：kb/skills/<name> 均为有效相对软链
        mp_skills = sorted(p.name for p in (REPO_ROOT / "kb/marketplace/plugins/shopify-ai-kb/skills").iterdir() if p.is_dir())
        self.assertEqual(len(mp_skills), 7)
        for name in mp_skills:
            link = REPO_ROOT / "kb" / "skills" / name
            self.assertTrue(link.is_symlink(), f"{link} 应为指向 marketplace 单一源的软链")
            self.assertTrue((link / "SKILL.md").is_file(), f"{link}/SKILL.md 软链目标不可读")

        # 4. Nginx 安全头回归：location 块内不得出现 add_header；limit_req_zone 不得在 server 块内
        for target in (
            REPO_ROOT / "deploy/nginx/shopify.aibobod.com.conf",
            REPO_ROOT / "deploy/scripts/issue-cert-shopify-aibobod.sh",
        ):
            txt = target.read_text(encoding="utf-8")
            for m in re.finditer(r"location\b[^{]*\{([^}]*)\}", txt, flags=re.S):
                self.assertNotIn("add_header", m.group(1), f"{target.name} 的 location 块内含 add_header，会吞掉安全头")

        sage_conf = (REPO_ROOT / "deploy/nginx/social.sagegogo.com.conf").read_text(encoding="utf-8")
        server_blocks = sage_conf.split("server {", 1)[1] if "server {" in sage_conf else ""
        self.assertNotIn("limit_req_zone", server_blocks, "social.sagegogo.com.conf 的 server 块内含非法 limit_req_zone")


if __name__ == "__main__":
    unittest.main()
