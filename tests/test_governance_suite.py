"""全仓架构治理与模块边界回归测试套件（离线零网络依赖）。

覆盖：
1. Listing MCP 结构安全契约（复用 src/mas/listing_mcp/test_contract.py）
2. 账本归因与确定性时钟返工率契约（复用 src/mas/test_attribution.py）
3. v1.1 _intake_gate 创建前准入闸门（阻断 0 次写、选项/变体矩阵校验）
4. 决策账本防篡改、坏行容错与 T0 只读 Agent 存活商品隔离
5. Shopify GraphQL 游标分页全量覆盖（模拟 411 商品跨页拉取）
6. KB Flask 静态目录白名单安全边界与 RAG 防翻倍构建守卫
7. 仓库治理不变量（零裸密钥、零 (1) 副本、Skills 单一源软链、Nginx 安全头）
8. 凭据入仓门禁（受管目录零真实 token/私钥体、脚本零写死身份私钥）
9. MAS 控制平面模块边界（mas.core 与 mas.review 严禁反向导入 MCP 层）
10. 治理根文档引用完整性（AGENTS.md/README.md 指向的仓库路径必须存在）
11. 生产部署资产：Nginx 作用域不变量、新容器回环与资源隔离、镜像防语料污染
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import subprocess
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

        # 4. Nginx 安全头回归已由 TestProductionDeployArtifacts 按 deploy/nginx/*.conf 全量覆盖，
        #    这里只保留 aibobod 下线后仍独立的 social 站点断言。
        sage_conf = (REPO_ROOT / "deploy/nginx/social.sagegogo.com.conf").read_text(encoding="utf-8")
        server_blocks = sage_conf.split("server {", 1)[1] if "server {" in sage_conf else ""
        self.assertNotIn("limit_req_zone", server_blocks, "social.sagegogo.com.conf 的 server 块内含非法 limit_req_zone")


class TestProductionDeployArtifacts(unittest.TestCase):
    """新生产目标 shopify.sagegogo.com 的部署资产不变量。

    同机部署前实测 22 个运行中的容器，「不干扰其他应用」必须写成断言而不是口头承诺。
    """

    NGINX_DIR = REPO_ROOT / "deploy" / "nginx"
    KB_COMPOSE = REPO_ROOT / "deploy" / "kb" / "docker-compose.yml"
    KB_DOCKERIGNORE = REPO_ROOT / "kb" / ".dockerignore"

    def test_all_vhosts_keep_zone_at_http_layer_and_headers_effective(self) -> None:
        for conf in sorted(self.NGINX_DIR.glob("*.conf")):
            txt = conf.read_text(encoding="utf-8")
            first_server = re.search(r"^\s*server\s*\{", txt, flags=re.M)
            for m in re.finditer(r"^\s*limit_req_zone\b", txt, flags=re.M):
                self.assertTrue(
                    first_server is None or m.start() < first_server.start(),
                    f"{conf.name} 把 limit_req_zone 写进了 server 块，nginx -t 会失败",
                )
            for m in re.finditer(r"location\b[^{]*\{([^}]*)\}", txt, flags=re.S):
                self.assertNotIn(
                    "add_header",
                    m.group(1),
                    f"{conf.name} 的 location 块内含 add_header，会静默丢弃 server 级安全头",
                )
            self.assertNotIn(
                "root /opt/shopify-kb/current",
                txt,
                f"{conf.name} 把 kb/site 源码目录当 web root —— 这正是 2026-12-08 现网"
                "可公网下载 server.py 与 deploy 配置的成因，静态兜底入口不得再入仓",
            )

    def test_kb_container_is_loopback_only_and_self_isolated(self) -> None:
        txt = self.KB_COMPOSE.read_text(encoding="utf-8")
        self.assertIn("name: shopify-kb-app", txt, "编排必须使用专属 project 名，避免接管同机其它栈")
        self.assertIn("name: shopify-kb-net", txt, "编排必须使用专属网络")
        body = "\n".join(
            ln for ln in txt.splitlines() if not ln.lstrip().startswith("#")
        )
        self.assertNotIn("caddy", body.lower(), "主机 80/443 已被 nginx 占用，编排不得再引入反代")
        exposed = re.findall(r'-\s*"(?!127\.0\.0\.1:)([^"]*?:\d+)"', txt)
        self.assertEqual(
            exposed, [], f"容器映射了非回环端口，会与同机其余应用争抢入口: {exposed}"
        )
        self.assertRegex(
            txt,
            r'127\.0\.0\.1:\$\{KB_HOST_PORT:-\d+\}:8000',
            "应用必须只绑回环，由主机 nginx 反代",
        )
        for cap in ("mem_limit", "cpus", "pids_limit", "no-new-privileges"):
            self.assertIn(cap, txt, f"缺少 {cap}，新容器可能拖垮同机 24 个既有应用")

    def test_dockerignore_keeps_raw_corpus_and_duplicates_out_of_image(self) -> None:
        lines = {
            ln.strip()
            for ln in self.KB_DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")
        }
        for forbidden in ("_sources/", "marketplace/", "**/*(1)*"):
            self.assertIn(forbidden, lines, f"kb/.dockerignore 未排除 {forbidden}")


class TestCredentialHygiene(unittest.TestCase):
    """把 AGENTS.md 的「零凭据入仓」变成机器门禁，不再依赖人工自觉。"""

    GOVERNED_PREFIXES = ("src/", "scripts/", "deploy/", "tests/", "kb/site/", "docs/", ".github/")
    SECRET_FILE_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
    LIVE_TOKEN_RE = re.compile(r"(?:shpat|shpua|shpca)_[A-Za-z0-9]{24,}|\bgh[pousr]_[A-Za-z0-9]{32,}")
    KEY_ASSIGN_RE = re.compile(r'(?:KEY|SSH_KEY|IDENTITYFILE|IdentityFile)\s*=\s*"?(?!.*[<>])[^"\s]*\.pem', re.IGNORECASE)
    IDENTITY_ARG_RE = re.compile(r"(?:-i|--identity-file)[=\s]+(?!.*[<>])[^\"\s]*\.pem", re.IGNORECASE)
    PRIVATE_KEY_MARKER_RE = re.compile(r"^-----BEGIN [A-Z ]*PRIVATE KEY-----\s*$")
    BASE64_BODY_RE = re.compile(r"^[A-Za-z0-9+/=]{60,}\s*$")

    def _tracked_files(self) -> list[str]:
        proc = subprocess.run(
            ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True
        )
        if proc.returncode != 0:
            self.skipTest("git ls-files 不可用，凭据门禁无法枚举受管文件")
        return [p.decode("utf-8", "surrogateescape") for p in proc.stdout.split(b"\0") if p]

    def test_no_private_key_or_env_file_is_tracked(self) -> None:
        offenders = [
            rel
            for rel in self._tracked_files()
            if rel.endswith(self.SECRET_FILE_SUFFIXES) or rel.rsplit("/", 1)[-1] == ".env"
        ]
        self.assertEqual(offenders, [], f"私钥或 .env 被纳入版本控制: {offenders}")

    def test_governed_files_carry_no_live_token_or_pem_body(self) -> None:
        hits: list[str] = []
        for rel in self._tracked_files():
            if not rel.startswith(self.GOVERNED_PREFIXES):
                continue
            try:
                text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            token = self.LIVE_TOKEN_RE.search(text)
            if token:
                hits.append(f"{rel}: 疑似真实 token（前 8 位 {token.group(0)[:8]}）")
                continue
            lines = text.splitlines()
            for idx, line in enumerate(lines):
                if self.PRIVATE_KEY_MARKER_RE.match(line):
                    if any(self.BASE64_BODY_RE.match(n) for n in lines[idx + 1 : idx + 4]):
                        hits.append(f"{rel}:{idx + 1} 起为完整私钥体")
                    break
        self.assertEqual(hits, [], "受管目录出现凭据:\n" + "\n".join(hits))

    def test_shell_scripts_do_not_hardcode_identity_keys(self) -> None:
        hits: list[str] = []
        for rel in self._tracked_files():
            if not rel.endswith((".sh", ".yml", ".yaml")):
                continue
            path = REPO_ROOT / rel
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for num, line in enumerate(text.splitlines(), 1):
                if self.KEY_ASSIGN_RE.search(line) or self.IDENTITY_ARG_RE.search(line):
                    hits.append(f"{rel}:{num}")
        self.assertEqual(
            hits, [], "脚本把身份私钥路径写成默认值，违反零凭据入仓: " + ", ".join(hits)
        )


class TestMasModuleBoundary(unittest.TestCase):
    """mas.core 与 mas.review 是控制平面，严禁反向依赖 MCP 传输层。"""

    GUARDED_PACKAGES = ("core", "review")

    def _imported_names(self, path: Path) -> list[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                names.append(base)
                names.extend(f"{base}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Call):
                callee = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
                if callee in ("import_module", "__import__") and node.args:
                    first = node.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        names.append(first.value)
        return names

    def test_core_and_review_never_import_mcp(self) -> None:
        offenders: list[str] = []
        for pkg in self.GUARDED_PACKAGES:
            for py in sorted((SRC_ROOT / "mas" / pkg).rglob("*.py")):
                for name in self._imported_names(py):
                    if "mcp" in name.lower():
                        offenders.append(f"{py.relative_to(REPO_ROOT)} -> {name}")
        self.assertEqual(
            offenders, [], "控制平面反向导入 MCP 层，会让受控写边界依赖传输实现: " + ", ".join(offenders)
        )


class TestOperationalScriptBoundaries(unittest.TestCase):
    def setUp(self) -> None:
        self.daily = _load_module_from_path("lark_daily_report", REPO_ROOT / "scripts/lark_daily_report.py")
        self.catalog = _load_module_from_path("catalog_push", REPO_ROOT / "scripts/momcozy-catalog-push-feishu.py")

    def test_daily_preview_is_offline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "report.json"
            report.write_text(json.dumps({"日期": "2026-12-09", "今日进展": "a", "验证结果": "b", "没做完的": "c"}))
            with mock.patch.object(self.daily, "load_cred", side_effect=AssertionError("读取了凭据")), \
                    mock.patch.object(self.daily, "api", side_effect=AssertionError("发生网络请求")):
                self.assertEqual(self.daily.main(["--file", str(report)]), 0)
                self.assertEqual(self.daily.main([]), 2)

    def test_daily_selftest_is_offline(self) -> None:
        with mock.patch.object(self.daily, "api", side_effect=AssertionError("发生网络请求")), \
                mock.patch.object(self.daily, "load_cred", side_effect=AssertionError("读取了凭据")):
            self.assertEqual(self.daily.main(["--selftest"]), 0)

    def test_daily_http_failure_does_not_echo_response_body(self) -> None:
        error = self.daily.urllib.error.HTTPError("https://example.test", 403, "denied", {}, None)
        with mock.patch.object(error, "read", return_value=b"private-response") as body, \
                mock.patch.object(self.daily.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(self.daily.UserError) as failure:
                self.daily.api("/test")
        self.assertNotIn("private-response", str(failure.exception))
        body.assert_not_called()

    def test_daily_verification_rejects_extra_blocks(self) -> None:
        fields = {name: "line" for name in self.daily.SECTIONS}
        blocks = self.daily.build_section("D", fields) + [{"block_type": 3}]
        for i, block in enumerate(blocks):
            block["block_id"] = str(i)
        page = {"block_id": "p", "block_type": 1, "children": [b["block_id"] for b in blocks]}
        with mock.patch.object(self.daily, "fetch_blocks", return_value=[page, *blocks]):
            self.assertIn("日期节包含未核对的额外块", self.daily.verify_day("test-token", "D", fields))

    def test_daily_delete_uses_delete_method(self) -> None:
        with mock.patch.object(self.daily.urllib.request, "urlopen") as network:
            network.return_value.__enter__.return_value.read.return_value = b'{"code":0}'
            self.daily.delete_range("test-token", "page", 2, 4)
        req = network.call_args.args[0]
        self.assertEqual(req.get_method(), "DELETE")
        self.assertEqual(json.loads(req.data), {"start_index": 2, "end_index": 4})

    def test_daily_indices_follow_root_children_not_nested_blocks(self) -> None:
        page = {"block_id": "p", "block_type": 1, "children": ["a", "b"]}
        a = {"block_id": "a", "parent_id": "p", "block_type": 4}
        b = {"block_id": "b", "parent_id": "p", "block_type": 2}
        nested = {"block_id": "n", "parent_id": "a", "block_type": 2}
        self.assertEqual(self.daily.split_page([page, b, nested, a]), (page, [a, b]))
        with self.assertRaises(self.daily.UserError):
            self.daily.split_page([page, a])

    def test_daily_secret_guard_blocks_shopify_and_private_keys(self) -> None:
        for value in ("shpat_" + "x" * 32, "-----BEGIN " + "RSA PRIVATE KEY-----", "Bearer test"):
            with self.subTest(value=value[:6]), self.assertRaises(self.daily.UserError):
                self.daily.check_secrets(value)

    def test_catalog_default_preview_never_calls_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "products-stable.json").write_text(json.dumps([{
                "商品ID": 1, "标签": ["cotton"], "描述正文": "text",
                "发布时间": "2026-11-05T00:00:00Z", "记录更新时间": "2026-11-05T00:00:00Z",
            }]))
            (Path(td) / "variants-stable.json").write_text('[{"商品ID":1,"变体ID":2}]')
            with mock.patch.object(self.catalog.subprocess, "run", side_effect=AssertionError("发生外部调用")):
                self.assertEqual(self.catalog.main(["--snapshot-dir", td]), 0)
                with self.assertRaises(SystemExit):
                    self.catalog.main(["--snapshot-dir", td, "--skip-products", "-1"])
                with self.assertRaises(SystemExit):
                    self.catalog.main(["--snapshot-dir", td, "--apply"])

    def test_catalog_apply_requires_explicit_target_and_batches(self) -> None:
        rows = [{"商品ID": str(i)} for i in range(201)]
        with mock.patch.object(self.catalog, "load_products", return_value=rows), \
                mock.patch.object(self.catalog, "load_variants", side_effect=AssertionError("不应读取SKU")), \
                mock.patch.object(self.catalog, "call", return_value={"ok": True}) as cli:
            result = self.catalog.main([
                "--apply", "--products-only", "--base-token", "test-base", "--product-table", "test-table",
            ])
        self.assertEqual(result, 0)
        self.assertEqual(cli.call_count, 2)
        for size, call in zip((200, 1), cli.call_args_list):
            args = call.args[0]
            self.assertIn("test-base", args)
            self.assertIn("test-table", args)
            self.assertEqual(len(json.loads(args[-1])["create_records"]), size)

    def test_bot_default_never_connects_and_apply_requires_event_key(self) -> None:
        env = {"PATH": "/usr/bin:/bin"}
        script = str(REPO_ROOT / "scripts/shopify-bot-event-listener.sh")
        preview = subprocess.run(["/bin/bash", script], env=env, capture_output=True, text=True)
        self.assertEqual(preview.returncode, 0)
        self.assertIn("DRY-RUN", preview.stdout)
        apply = subprocess.run(["/bin/bash", script, "--apply"], env=env, capture_output=True, text=True)
        self.assertNotEqual(apply.returncode, 0)
        self.assertIn("EVENT_KEY", apply.stderr)
        self.assertNotIn("command not found", apply.stderr)


class TestGovernanceDocIntegrity(unittest.TestCase):
    """治理根文档指向的仓库路径必须存在，防止规则长期指向已删除的实现。"""

    ROOT_DOCS = ("AGENTS.md", "README.md")
    PATH_SUFFIXES = (
        ".py", ".md", ".json", ".js", ".css", ".sh",
        ".jsonl", ".html", ".yaml", ".yml", ".txt", ".csv", ".conf",
    )
    BACKTICK_RE = re.compile(r"`([^`\n]+)`")
    PLACEHOLDER_CHARS = "<>*{}$|"

    def test_root_doc_paths_resolve(self) -> None:
        stale: list[str] = []
        for name in self.ROOT_DOCS:
            doc = REPO_ROOT / name
            if not doc.is_file():
                continue
            for token in self.BACKTICK_RE.findall(doc.read_text(encoding="utf-8")):
                token = token.strip()
                if "/" not in token or any(ch in token for ch in self.PLACEHOLDER_CHARS):
                    continue
                if token.startswith("http") or not token.endswith(self.PATH_SUFFIXES):
                    continue
                if not (REPO_ROOT / token.lstrip("/")).exists():
                    stale.append(f"{name} -> {token}")
        self.assertEqual(stale, [], "治理根文档指向不存在的仓库路径: " + ", ".join(stale))


if __name__ == "__main__":
    unittest.main()
