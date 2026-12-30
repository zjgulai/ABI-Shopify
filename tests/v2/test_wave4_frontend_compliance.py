"""Wave 4 frontend routes, dark mode, mobile nav, hardening, and compliance tests."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APPS_ROOT = REPO_ROOT / "apps"
WORKBENCH_ROOT = APPS_ROOT / "workbench"
SRC_ROOT = WORKBENCH_ROOT / "src"
COMPONENTS_ROOT = SRC_ROOT / "components"
TOKENS_PATH = SRC_ROOT / "styles" / "tokens.css"
APP_SHELL_PATH = COMPONENTS_ROOT / "AppShell.tsx"
MOBILE_NAV_PATH = COMPONENTS_ROOT / "MobileBottomNav.tsx"
ROUTE_HELPERS_PATH = SRC_ROOT / "server" / "routeHelpers.ts"
APPROVE_ROUTE_PATH = SRC_ROOT / "app" / "api" / "v2" / "proposals" / "[proposalId]" / "approve" / "route.ts"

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

EXPECTED_PAGES = (
    "src/app/cockpit/page.tsx",
    "src/app/approvals/page.tsx",
    "src/app/catalog/page.tsx",
    "src/app/growth/page.tsx",
    "src/app/routines/page.tsx",
    "src/app/governance/page.tsx",
    "src/app/launchpad/page.tsx",
)

EXPECTED_WAVE4_BFF_ROUTES = (
    "src/app/api/v2/stores/route.ts",
    "src/app/api/v2/finance/reconciliation/route.ts",
    "src/app/api/v2/launchpad/state/route.ts",
    "src/app/api/v2/launchpad/mode/route.ts",
    "src/app/api/v2/launchpad/run-step5-e2e/route.ts",
    "src/app/api/v2/launchpad/complete/route.ts",
    "src/app/api/v2/routines/overview/route.ts",
    "src/app/api/v2/routines/[routineId]/toggle/route.ts",
    "src/app/api/v2/routines/[routineId]/dry-run/route.ts",
    "src/app/api/v2/routines/reverify/tick/route.ts",
    "src/app/api/v2/fulfillment/overview/route.ts",
    "src/app/api/v2/fulfillment/orders/[orderId]/action/route.ts",
    "src/app/api/v2/fulfillment/clearance/[sku]/propose/route.ts",
    "src/app/api/v2/fulfillment/returns/[category]/route/route.ts",
    "src/app/api/v2/retention/overview/route.ts",
    "src/app/api/v2/retention/actions/route.ts",
    "src/app/api/v2/governance/overview/route.ts",
    "src/app/api/v2/governance/exceptions/route.ts",
    "src/app/api/v2/governance/sync-sources/route.ts",
    "src/app/api/v2/governance/sop-search/route.ts",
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


class TestWave4FrontendCompliance(unittest.TestCase):
    def test_all_seven_page_routes_exist(self) -> None:
        for rel_page in EXPECTED_PAGES:
            with self.subTest(page=rel_page):
                self.assertTrue(
                    (WORKBENCH_ROOT / rel_page).is_file(),
                    f"Missing page route: {rel_page}",
                )

    def test_all_twenty_wave4_bff_routes_exist(self) -> None:
        self.assertEqual(len(EXPECTED_WAVE4_BFF_ROUTES), 20)
        for rel_route in EXPECTED_WAVE4_BFF_ROUTES:
            with self.subTest(route=rel_route):
                self.assertTrue(
                    (WORKBENCH_ROOT / rel_route).is_file(),
                    f"Missing Wave 4 BFF route: {rel_route}",
                )

    def test_dark_mode_tokens_defined(self) -> None:
        css = TOKENS_PATH.read_text(encoding="utf-8")
        self.assertIn('[data-theme="dark"]', css)
        for token in ("#04201A", "#1E3932", "#27473F", "#2A4A41", "#F2F0EB", "#94B1A8", "#006241", "#CBA258"):
            with self.subTest(token=token):
                self.assertIn(token, css)

    def test_mobile_bottom_nav_and_standalone_launchpad(self) -> None:
        self.assertTrue(MOBILE_NAV_PATH.is_file(), "Missing MobileBottomNav.tsx")
        mobile_content = MOBILE_NAV_PATH.read_text(encoding="utf-8")
        for label in ("概览", "待确认", "商品", "巡检"):
            self.assertIn(label, mobile_content)

        shell_content = APP_SHELL_PATH.read_text(encoding="utf-8")
        self.assertIn("MobileBottomNav", shell_content)
        self.assertIn("/launchpad", shell_content)
        self.assertIn("hidden md:flex", shell_content)
        self.assertIn("md:pl-[232px]", shell_content)

    def test_post_route_hardening_helpers_wired(self) -> None:
        helpers = ROUTE_HELPERS_PATH.read_text(encoding="utf-8")
        self.assertIn("parseJsonObjectBody", helpers)
        self.assertIn("requireNonBlankString", helpers)
        approve_route = APPROVE_ROUTE_PATH.read_text(encoding="utf-8")
        self.assertIn("parseJsonObjectBody", approve_route)
        self.assertIn("requireNonBlankString", approve_route)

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


if __name__ == "__main__":
    unittest.main()
