"""Wave 3 frontend visual, type, anti-jargon, and AppShell compliance tests."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APPS_ROOT = REPO_ROOT / "apps"
WORKBENCH_ROOT = APPS_ROOT / "workbench"
COMPONENTS_ROOT = WORKBENCH_ROOT / "src" / "components"
APP_SHELL_PATH = COMPONENTS_ROOT / "AppShell.tsx"

EXCLUDED_DIRS = {"node_modules", ".next", "out", "coverage", "__pycache__"}
TEXT_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".css",
    ".html",
    ".json",
    ".md",
    ".svg",
}
SKIP_FILENAMES = {"package-lock.json", ".DS_Store"}

FORBIDDEN_GLOBAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)),
    ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("as-any", re.compile(r"\bas\s+any\b")),
)

FORBIDDEN_COMPONENT_JARGON: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Waitpoint", re.compile(r"Waitpoint", re.IGNORECASE)),
    ("SCQA", re.compile(r"SCQA", re.IGNORECASE)),
    ("幂等写入", re.compile(r"幂等写入")),
    ("OpenRefine", re.compile(r"OpenRefine")),
    ("Key Collision", re.compile(r"Key Collision")),
    ("Levenshtein", re.compile(r"Levenshtein")),
    ("PG16 RLS", re.compile(r"PG16 RLS")),
    ("policy_field_exceptions", re.compile(r"policy_field_exceptions")),
    ("KEK+DEK", re.compile(r"KEK\+DEK")),
    ("pgvector", re.compile(r"pgvector")),
    ("Cron:", re.compile(r"Cron:")),
)

EXPECTED_MENUS = (
    "经营概览",
    "待我确认",
    "商品管理",
    "广告与评价",
    "自动巡检",
    "安全与规则",
)

EXPECTED_BFF_ROUTES = (
    "src/app/api/v2/catalog/overview/route.ts",
    "src/app/api/v2/catalog/recipes/merge/route.ts",
    "src/app/api/v2/catalog/recipes/revert/route.ts",
    "src/app/api/v2/catalog/products/[sku]/draft-proposal/route.ts",
    "src/app/api/v2/growth/overview/route.ts",
    "src/app/api/v2/growth/proposals/ad-action/route.ts",
    "src/app/api/v2/growth/proposals/voc-rewrite/route.ts",
)


def _iter_apps_text_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(APPS_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.name in SKIP_FILENAMES:
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        files.append(path)
    return files


class TestWave3FrontendCompliance(unittest.TestCase):
    def test_no_pure_white_gradients_or_as_any_in_apps(self) -> None:
        files = _iter_apps_text_files()
        self.assertTrue(files, "No text source files found under apps/")
        violations: list[str] = []
        for path in files:
            content = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO_ROOT)
            for label, pattern in FORBIDDEN_GLOBAL_PATTERNS:
                for match in pattern.finditer(content):
                    line_no = content.count("\n", 0, match.start()) + 1
                    violations.append(f"{rel}:{line_no} [{label}]")
        self.assertEqual(violations, [], f"Forbidden style/type tokens found: {violations}")

    def test_no_backend_jargon_in_workbench_components(self) -> None:
        comp_files = sorted(
            path
            for path in COMPONENTS_ROOT.rglob("*")
            if path.is_file() and path.suffix in {".ts", ".tsx"}
        )
        self.assertTrue(comp_files, "No .ts/.tsx files found under src/components/")
        violations: list[str] = []
        for path in comp_files:
            content = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO_ROOT)
            for label, pattern in FORBIDDEN_COMPONENT_JARGON:
                for match in pattern.finditer(content):
                    line_no = content.count("\n", 0, match.start()) + 1
                    violations.append(f"{rel}:{line_no} [{label}] -> {match.group(0)!r}")
        self.assertEqual(violations, [], f"Backend jargon found in components: {violations}")

    def test_appshell_sidebar_width_and_six_menus(self) -> None:
        self.assertTrue(APP_SHELL_PATH.is_file(), f"Missing {APP_SHELL_PATH}")
        content = APP_SHELL_PATH.read_text(encoding="utf-8")
        self.assertIn("232px", content)
        for label in EXPECTED_MENUS:
            with self.subTest(menu=label):
                self.assertIn(label, content)
        nav_labels = re.findall(r'\{\s*href:\s*"[^"]+",\s*label:\s*"([^"]+)"', content)
        self.assertEqual(tuple(nav_labels), EXPECTED_MENUS)

    def test_wave3_bff_routes_exist(self) -> None:
        for rel_route in EXPECTED_BFF_ROUTES:
            with self.subTest(route=rel_route):
                self.assertTrue(
                    (WORKBENCH_ROOT / rel_route).is_file(),
                    f"Missing BFF route: {rel_route}",
                )


if __name__ == "__main__":
    unittest.main()
