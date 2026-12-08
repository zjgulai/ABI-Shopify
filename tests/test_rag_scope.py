"""RAG 来源契约与只读 baseline 门禁回归。"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestRagScope(unittest.TestCase):
    def test_import_does_not_generate_files(self) -> None:
        with (
            mock.patch("os.makedirs", side_effect=AssertionError("import created a directory")),
            mock.patch("builtins.open", side_effect=AssertionError("import opened a file")),
        ):
            load_module("rag_import_test", REPO_ROOT / "kb/_build/build_rag.py")

    def test_source_scope_allows_only_business_nodes_and_core_governance(self) -> None:
        rag = load_module("rag_scope_test", REPO_ROOT / "kb/_build/build_rag.py")
        allowed_nodes = (
            "00-战略与定位", "01-选品与市场调研", "02-建站与基础设施",
            "03-商品上架与Listing", "04-内容与素材生产", "05-营销与引流",
            "06-转化优化CRO", "07-数据与归因", "08-订单履约与供应链",
            "09-客户与会员运营", "10-自动化编排", "90-AI能力地图",
            "91-合规与风控", "92-组织与SOP",
        )
        allowed_docs = (
            "README.md", "Codex交接执行手册.md", "PRD_ABI智能化独立站.md", "项目总览与收敛.md",
        )
        denied_dirs = (
            "_sources", "marketplace", "site", "skills", "_rag", "_diagrams",
            "_build", "_kg", "_meta", "tools", ".hidden", "11-未知节点", "00-未知节点",
        )
        denied_paths = (
            "T4b生产检索启用TODO.md", "迭代方案与PRD_TODO.md", "新文档.md",
            "00-战略与定位/副本(1).md", "00-战略与定位/副本(1)/说明.md",
            "00-战略与定位/.hidden/说明.md", "00-战略与定位/.secret.md",
            "00-战略与定位/_sources/说明.md", "00-战略与定位/marketplace/说明.md",
            "00-战略与定位/site/说明.md", "00-战略与定位/skills/说明.md",
            "00-战略与定位/说明.txt", "00-战略与定位/../README.md",
            "../README.md", "../kb-sibling/README.md",
        )
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp).resolve() / "kb"
            with mock.patch.object(rag, "ROOT", str(kb)):
                for node in allowed_nodes:
                    for suffix in ("说明.md", "子目录/说明.md"):
                        with self.subTest(allowed=f"{node}/{suffix}"):
                            self.assertTrue(rag.should_index_md(str(kb / node / suffix)))
                for doc in allowed_docs:
                    with self.subTest(allowed=doc):
                        self.assertTrue(rag.should_index_md(str(kb / doc)))
                for rel in (*denied_paths, *(f"{d}/说明.md" for d in denied_dirs)):
                    with self.subTest(denied=rel):
                        self.assertFalse(rag.should_index_md(str(kb / rel)))
                self.assertFalse(rag.should_index_md(str(Path(tmp).resolve() / "README.md")))

    def test_symlinks_cannot_bypass_source_scope(self) -> None:
        rag = load_module("rag_symlink_test", REPO_ROOT / "kb/_build/build_rag.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            kb = root / "kb"
            node = kb / "00-战略与定位"
            node.mkdir(parents=True)
            safe = node / "说明.md"
            safe.write_text("allowed business document", encoding="utf-8")
            safe_link = node / "safe-link.md"
            safe_link.symlink_to(safe)
            forbidden_targets = (
                root / "README.md",
                root / "kb-sibling/00-战略与定位/说明.md",
                kb / "marketplace/说明.md",
                kb / "site/说明.md",
                kb / "_sources/说明.md",
                kb / "skills/说明.md",
                node / ".hidden/说明.md",
                node / "说明(1).md",
            )
            links = []
            for index, target in enumerate(forbidden_targets):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("forbidden source", encoding="utf-8")
                link = node / f"alias-{index}.md"
                link.symlink_to(target)
                links.append(link)
            directory_link = node / "external-dir"
            directory_link.symlink_to(root / "kb-sibling/00-战略与定位", target_is_directory=True)
            links.append(directory_link / "说明.md")
            top_link = kb / "01-选品与市场调研"
            top_link.symlink_to(root / "kb-sibling/00-战略与定位", target_is_directory=True)
            links.append(top_link / "说明.md")
            loop = node / "loop.md"
            loop.symlink_to(loop.name)
            links.append(loop)
            with mock.patch.object(rag, "ROOT", str(kb)):
                self.assertTrue(rag.should_index_md(str(safe_link)))
                for link in links:
                    with self.subTest(link=link.name):
                        self.assertFalse(rag.should_index_md(str(link)))


class TestBaselineRagScope(unittest.TestCase):
    def test_check_exits_nonzero_for_out_of_scope_chunk_sources(self) -> None:
        runner = """
import importlib.util
import sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("baseline", sys.argv[1])
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
baseline.ROOT = Path(sys.argv[2])
sys.argv = [sys.argv[1], "--check"]
baseline.main()
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for directory in ("kb/_rag", "kb/_kg", "src/mas/review", "kb/00-战略与定位"):
                (root / directory).mkdir(parents=True)
            (root / "kb/_kg/graph.json").write_text(json.dumps({
                "entities": [None] * 260, "relations": [None] * 785,
            }), encoding="utf-8")
            (root / "src/mas/review/rules.json").write_text(json.dumps({
                "hard": [{}] * 39, "soft": [{}] * 45,
            }), encoding="utf-8")
            safe_source = root / "kb/00-战略与定位/说明.md"
            safe_source.write_text("allowed business document", encoding="utf-8")
            (root / "kb/README.md").write_text("core governance", encoding="utf-8")
            outside = root / "README.md"
            outside.write_text("outside kb", encoding="utf-8")
            (safe_source.parent / "external.md").symlink_to(outside)
            chunks_path = root / "kb/_rag/chunks.jsonl"
            clean = [
                {"source_file": "00-战略与定位/说明.md", "stage": "00"},
                {"source_file": "README.md", "stage": ""},
            ]

            def run_check(chunks):
                content = "".join(json.dumps(chunk) + "\n" for chunk in chunks)
                chunks_path.write_text(content, encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, "-B", "-c", runner,
                     str(REPO_ROOT / "scripts/kb_baseline.py"), str(root)],
                    cwd=root, env={**os.environ, "HOME": str(root)},
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(chunks_path.read_text(encoding="utf-8"), content)
                self.assertFalse((root / "tmp/audit/baseline.json").exists())
                return result

            result = run_check(clean)
            self.assertEqual(result.returncode, 0, result.stderr)
            for source in (
                "marketplace/README.md", "site/README.md", "_sources/raw.md", "skills/SKILL.md",
                "11-新增目录/说明.md", "00-未知节点/说明.md", "新治理文档.md",
                "00-战略与定位/.hidden/说明.md", "00-战略与定位/说明(1).md",
                "00-战略与定位/副本(1)/说明.md", "../README.md", str(outside),
                "00-战略与定位/external.md", "", None, 7, [], {},
            ):
                with self.subTest(source=source):
                    result = run_check(clean + [{"source_file": source, "stage": "00"}])
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("RAG 来源越界: 1 块", result.stderr)
            result = run_check(clean + [{"stage": "00"}])
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("RAG 来源越界: 1 块", result.stderr)


if __name__ == "__main__":
    unittest.main()
