"""Wave 4 tests for read-only KB SOP inventory (14 nodes, 73 md, Loop A-M 13 assets, 265 basis)."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
for _path in (str(OPERATORS_ROOT), str(REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from packages.operators.base import ContractViolationError, OperatorContext  # noqa: E402
from packages.operators.sop_catalog import (  # noqa: E402
    EXPECTED_LOOP_COUNT,
    EXPECTED_MARKDOWN_FILES,
    EXPECTED_NODE_CODES,
    EXPECTED_NODE_COUNT,
    EXPECTED_TOTAL_SOP_ITEMS,
    SopCatalogOperator,
    load_kb_sop_inventory,
    search_sop_and_compliance_basis,
)

CTX = OperatorContext(tenant_id="tnt_momcozy", store_id="str_momcozy_us", dry_run=True)


def _tree_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        stat = path.stat()
        digest.update(
            f"{path.relative_to(root).as_posix()}|{stat.st_size}|{stat.st_mtime_ns}\n".encode("utf-8")
        )
    return digest.hexdigest()


class TestWave4KbSopInventory(unittest.TestCase):
    def test_inventory_exact_counts_and_zero_writes(self) -> None:
        kb_fp_before = _tree_fingerprint(REPO_ROOT / "kb")
        graph_fp_before = _tree_fingerprint(REPO_ROOT / "graphify-out")

        inv = load_kb_sop_inventory(REPO_ROOT)

        self.assertTrue(inv.read_only)
        self.assertTrue(inv.graph_report_verified)
        self.assertEqual(inv.node_count, EXPECTED_NODE_COUNT)
        self.assertEqual(inv.node_count, 14)
        self.assertEqual(inv.total_markdown_files, EXPECTED_MARKDOWN_FILES)
        self.assertEqual(inv.total_markdown_files, 73)
        self.assertEqual(inv.loop_count, EXPECTED_LOOP_COUNT)
        self.assertEqual(inv.loop_count, 13)
        self.assertEqual(inv.total_sop_items, EXPECTED_TOTAL_SOP_ITEMS)
        self.assertEqual(inv.total_sop_items, 27)
        self.assertEqual(inv.coverage_pct, Decimal("100.0"))

        kb_nodes = [item for item in inv.items if item.kind == "KB_NODE"]
        loop_items = [item for item in inv.items if item.kind == "LOOP_ASSET"]
        self.assertEqual(tuple(item.code for item in kb_nodes), EXPECTED_NODE_CODES)
        self.assertEqual(
            tuple(item.code for item in loop_items),
            tuple(f"Loop {chr(ord('A') + i)}" for i in range(13)),
        )

        # Verify group assignments
        for item in kb_nodes:
            if item.code in {"00", "01", "02", "03", "04"}:
                self.assertEqual(item.group, "建站与上架")
            elif item.code in {"05", "06", "07", "08"}:
                self.assertEqual(item.group, "转化与广告")
            elif item.code in {"09", "10"}:
                self.assertEqual(item.group, "复盘与闭环")
            else:
                self.assertEqual(item.group, "应急与安全")
            self.assertTrue(item.automated_gate_bound)
            self.assertEqual(item.markdown_count, len(item.markdown_files))
            for rel in item.markdown_files:
                self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing KB file: {rel}")

        for item in loop_items:
            self.assertEqual(item.group, "复盘与闭环")
            self.assertTrue(item.automated_gate_bound)
            for rel in item.markdown_files:
                self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing Loop source: {rel}")

        # Verify zero mutations to kb/ and graphify-out/
        self.assertEqual(_tree_fingerprint(REPO_ROOT / "kb"), kb_fp_before)
        self.assertEqual(_tree_fingerprint(REPO_ROOT / "graphify-out"), graph_fp_before)

    def test_search_sop_and_265_compliance_basis(self) -> None:
        inv = load_kb_sop_inventory()

        full = search_sop_and_compliance_basis(inv)
        self.assertEqual(full["item_count"], 27)
        self.assertEqual(full["platform_regulation_count"], 142)
        self.assertEqual(full["store_empirical_count"], 89)
        self.assertEqual(full["operational_guardrail_count"], 34)
        self.assertEqual(full["total_basis_count"], 265)
        self.assertEqual(full["basis_summary"]["total_basis_count"], 265)
        self.assertEqual(full["basis_card_count"], 4)
        self.assertEqual(full["coverage_pct"], "100.0")

        by_group = search_sop_and_compliance_basis(inv, group="建站与上架")
        self.assertEqual(by_group["item_count"], 5)
        self.assertTrue(all(item["group"] == "建站与上架" for item in by_group["items"]))

        fda = search_sop_and_compliance_basis(inv, query="FDA")
        self.assertTrue(any("v2.6" in card["version"] for card in fda["featured_basis_cards"]))
        self.assertTrue(any("84" in card["rule_count_note"] for card in fda["featured_basis_cards"]))

        s12 = search_sop_and_compliance_basis(inv, query="24mm")
        self.assertEqual(s12["basis_card_count"], 1)
        self.assertIn("2.9%", s12["featured_basis_cards"][0]["rule_count_note"])
        self.assertIn("1,840", s12["featured_basis_cards"][0]["rule_count_note"])

        eu = search_sop_and_compliance_basis(inv, query="IOSS")
        self.assertEqual(eu["basis_card_count"], 1)
        self.assertEqual(eu["featured_basis_cards"][0]["markets"], ["EU"])

        ca = search_sop_and_compliance_basis(inv, query="英法")
        self.assertEqual(ca["basis_card_count"], 1)
        self.assertEqual(ca["featured_basis_cards"][0]["markets"], ["CA"])

        loop_k = search_sop_and_compliance_basis(inv, query="Loop K")
        self.assertEqual(loop_k["item_count"], 1)
        self.assertEqual(loop_k["items"][0]["code"], "Loop K")

        with self.assertRaises(ContractViolationError):
            search_sop_and_compliance_basis(inv, group="非法分组")

    def test_operator_descriptor_and_strict_contracts(self) -> None:
        op = SopCatalogOperator()
        desc = op.describe()
        self.assertEqual(desc.operator_id, "op.sop_catalog.inventory")
        self.assertEqual(desc.domain, "sop_catalog")
        self.assertTrue(desc.read_only)

        inv_res = op.execute(CTX, {"action": "inventory"})
        self.assertEqual(inv_res.status, "INVENTORY_OK")
        self.assertEqual(inv_res.payload["total_sop_items"], 27)

        search_res = op.execute(CTX, {"action": "search", "query": "Loop M", "group": "复盘与闭环"})
        self.assertEqual(search_res.status, "SEARCH_OK")
        self.assertEqual(search_res.payload["item_count"], 1)

        with self.assertRaises(ContractViolationError):
            op.execute(CTX, {"action": "inventory", "extra_field": "nope"})

        with self.assertRaises(ContractViolationError):
            op.execute(CTX, {"action": "invalid_action"})

    def test_dual_import_mode_clean_subprocess(self) -> None:
        cmd = [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'packages/operators'); "
                "from sop_catalog import load_kb_sop_inventory; "
                "s = load_kb_sop_inventory(); "
                "assert s.node_count == 14 and s.total_markdown_files == 73 and s.loop_count == 13"
            ),
        ]
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}")


if __name__ == "__main__":
    unittest.main()
