#!/usr/bin/env python3
"""ABI-Shopify OS Wave 10 — 4-Mode Real Headless Chromium E2E + Brand-Switch + Wave 10 + Checkout Verifier.

Verifies:
1. 4 viewport x theme combinations (desktop_light, desktop_dark, mobile_light, mobile_dark)
   across 8 pages (/cockpit, /approvals, /catalog, /growth, /routines, /governance,
   /launchpad, public-portal) = 32 real Chromium renders.
2. 5 live interactive desktop flows (store switch US<->EU, dark/light toggle, Screen 14
   draft creation + approvals badge +1, /approvals checkout & rollback dialogs, and
   brand switch Momcozy -> NordicAir with 32.0% floor & zero cross-brand leak).
3. Real `playwright_chromium` Checkout E2E replay (2 split lines 24mm+27mm, 0.0 error,
   0 JS errors, JSON-LD Product+FAQPage, WebMCP detected).
"""

from __future__ import annotations

import argparse
import atexit
import functools
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKBENCH_ROOT = REPO_ROOT / "apps" / "workbench"
PUBLIC_PORTAL_DIR = REPO_ROOT / "apps" / "public-portal"
THEME_STORAGE_KEY = "abi_workbench_theme_v2"
BRAND_STORAGE_KEY = "abi_workbench_brand_v2"
STORE_STORAGE_KEY = "abi_workbench_store_v2"

DUAL_PYTHONPATH = os.pathsep.join(
    str(REPO_ROOT / p)
    for p in (
        ".", "packages/control-plane", "packages/operators",
        "packages/sandbox", "packages/orchestrator", "packages/connectors", "packages/mcp-gateway", "packages/modules",
    )
)
for _p in DUAL_PYTHONPATH.split(os.pathsep):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@dataclass(frozen=True)
class ViewMode:
    name: str
    width: int
    height: int
    theme: str
    is_desktop: bool


VIEW_MODES: tuple[ViewMode, ...] = (
    ViewMode("desktop_light", 1440, 900, "light", True),
    ViewMode("desktop_dark", 1440, 900, "dark", True),
    ViewMode("mobile_light", 390, 844, "light", False),
    ViewMode("mobile_dark", 390, 844, "dark", False),
)
SHELL_ROUTES: tuple[tuple[str, str], ...] = (
    ("cockpit", "/cockpit"),
    ("approvals", "/approvals"),
    ("catalog", "/catalog"),
    ("growth", "/growth"),
    ("routines", "/routines"),
    ("governance", "/governance"),
)
EXTRA_PAGES: tuple[tuple[str, str, bool], ...] = (
    ("launchpad", "/launchpad", False),
    ("public-portal", "/index.html", True),
)
TIMELINE_PICKS: set[tuple[str, str]] = {
    ("desktop_light", "cockpit"),
    ("desktop_dark", "approvals"),
    ("mobile_light", "catalog"),
    ("mobile_dark", "public-portal"),
}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(url: str, *, timeout_sec: float = 30.0) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            with opener.open(urllib.request.Request(url, method="GET"), timeout=2.5) as resp:
                if 200 <= int(resp.status) < 400:
                    return True
        except urllib.error.HTTPError as exc:
            if 200 <= int(exc.code) < 500:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=6)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            proc.wait(timeout=3)
        except Exception:
            pass


class _QuietPortalHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _LocalPortalServer:
    """Loopback-only static HTTP server for apps/public-portal/index.html."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("Portal server is not running")
        return f"http://127.0.0.1:{self._server.server_port}"

    def start(self) -> None:
        handler = functools.partial(_QuietPortalHandler, directory=str(self._directory))
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, name="public-portal-http", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


class _LiveStack:
    """Manages control-plane uvicorn + workbench next start + static public-portal."""

    def __init__(self, reuse_workbench_url: str | None = None) -> None:
        self.reuse_workbench_url = reuse_workbench_url.rstrip("/") if reuse_workbench_url else None
        self.procs: list[subprocess.Popen[str]] = []
        self.portal = _LocalPortalServer(PUBLIC_PORTAL_DIR)
        self.workbench_url = ""
        self.control_plane_url: str | None = None
        self._stopped = False

    def start(self) -> None:
        atexit.register(self.stop)
        if not (PUBLIC_PORTAL_DIR / "index.html").is_file():
            raise FileNotFoundError(f"Missing public portal HTML: {PUBLIC_PORTAL_DIR / 'index.html'}")
        self.portal.start()

        if self.reuse_workbench_url:
            self.workbench_url = self.reuse_workbench_url
            if not _wait_http(f"{self.workbench_url}/cockpit", timeout_sec=15.0):
                raise RuntimeError(f"Reused workbench URL unreachable: {self.workbench_url}/cockpit")
            return

        next_bin = WORKBENCH_ROOT / "node_modules" / ".bin" / "next"
        if not next_bin.is_file():
            raise FileNotFoundError(f"Missing Next.js binary: {next_bin}")
        if not (WORKBENCH_ROOT / ".next" / "BUILD_ID").is_file():
            raise FileNotFoundError(
                f"Missing Next.js production build at {WORKBENCH_ROOT / '.next'}; run `npm run build` first."
            )

        cp_port, wb_port = _find_free_port(), _find_free_port()
        cp_env = {**os.environ, "PYTHONPATH": DUAL_PYTHONPATH}
        cp_env.pop("DATABASE_URL", None)
        cp_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "control_plane.app:app", "--host", "127.0.0.1", "--port", str(cp_port)],
            cwd=str(REPO_ROOT), env=cp_env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, start_new_session=True,
        )
        self.procs.append(cp_proc)
        self.control_plane_url = f"http://127.0.0.1:{cp_port}"
        if not _wait_http(f"{self.control_plane_url}/healthz", timeout_sec=25.0):
            err_tail = (cp_proc.stderr.read() if cp_proc.stderr and cp_proc.poll() is not None else "")[-400:]
            raise RuntimeError(f"uvicorn control_plane.app:app failed to bind: {err_tail}")

        wb_env = {**os.environ, "CONTROL_PLANE_URL": self.control_plane_url, "NO_PROXY": "127.0.0.1,localhost"}
        wb_proc = subprocess.Popen(
            [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(wb_port)],
            cwd=str(WORKBENCH_ROOT), env=wb_env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, start_new_session=True,
        )
        self.procs.append(wb_proc)
        self.workbench_url = f"http://127.0.0.1:{wb_port}"
        if not _wait_http(f"{self.workbench_url}/cockpit", timeout_sec=35.0):
            err_tail = (wb_proc.stderr.read() if wb_proc.stderr and wb_proc.poll() is not None else "")[-400:]
            raise RuntimeError(f"workbench next start failed to bind: {err_tail}")

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        for proc in reversed(self.procs):
            _stop_proc(proc)
        self.procs.clear()
        self.portal.stop()


def _launch_chromium(pw: Any) -> Any:
    launch_kwargs: dict[str, Any] = {"headless": True}
    if sys.platform.startswith("linux"):
        launch_kwargs["args"] = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]
    return pw.chromium.launch(**launch_kwargs)


def _init_theme_script(
    theme: str,
    store_id: str = "str_momcozy_us",
    brand_id: str = "momcozy-demo",
) -> str:
    return (
        "try {"
        f"if (!window.localStorage.getItem({json.dumps(THEME_STORAGE_KEY)})) {{"
        f"window.localStorage.setItem({json.dumps(THEME_STORAGE_KEY)}, {json.dumps(theme)});"
        "}"
        "if (!/(?:^|;\\s*)abi_brand_id=/.test(document.cookie || '')) {"
        f"window.localStorage.setItem({json.dumps(BRAND_STORAGE_KEY)}, {json.dumps(brand_id)});"
        f"window.localStorage.setItem({json.dumps(STORE_STORAGE_KEY)}, {json.dumps(store_id)});"
        "}"
        "} catch (e) {}"
    )


_LAYOUT_METRICS_JS = """() => {
  const docEl = document.documentElement;
  const aside = document.querySelector('aside');
  const navLinks = Array.from(document.querySelectorAll('aside nav[aria-label="主导航"] a'));
  return {
    scrollWidth: docEl.scrollWidth,
    innerWidth: window.innerWidth,
    bodyBg: getComputedStyle(document.body).backgroundColor,
    dataTheme: docEl.getAttribute('data-theme'),
    asideWidth: aside ? Math.round(aside.getBoundingClientRect().width) : null,
    navCount: navLinks.length,
    navHeights: navLinks.map((a) => ({
      text: (a.innerText || '').trim().replace(/\\s+/g, ' '),
      clientHeight: a.clientHeight
    }))
  };
}"""


def _run_matrix_renders(
    browser: Any,
    *,
    workbench_url: str,
    portal_url: str,
    screenshots_dir: Path,
    timeline_dir: Path | None,
) -> list[dict[str, Any]]:
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    if timeline_dir is not None:
        timeline_dir.mkdir(parents=True, exist_ok=True)

    pages_spec: list[tuple[str, str, bool, bool]] = [
        (slug, f"{workbench_url}{route}", True, False) for slug, route in SHELL_ROUTES
    ] + [
        (slug, f"{portal_url}{route}" if is_portal else f"{workbench_url}{route}", False, is_portal)
        for slug, route, is_portal in EXTRA_PAGES
    ]

    results: list[dict[str, Any]] = []
    for mode in VIEW_MODES:
        context = browser.new_context(viewport={"width": mode.width, "height": mode.height}, color_scheme=mode.theme)
        context.add_init_script(_init_theme_script(mode.theme))
        page = context.new_page()
        try:
            for slug, url, is_shell, is_portal in pages_spec:
                t0 = time.perf_counter()
                console_errors: list[str] = []
                page_errors: list[str] = []
                on_console = lambda msg, b=console_errors: b.append(msg.text) if msg.type == "error" else None  # noqa: E731
                on_pageerr = lambda err, b=page_errors: b.append(str(err))  # noqa: E731
                page.on("console", on_console)
                page.on("pageerror", on_pageerr)
                failures: list[str] = []
                metrics: dict[str, Any] = {}
                shot_path = screenshots_dir / f"{mode.name}_{slug}.png"
                try:
                    resp = page.goto(url, wait_until="networkidle", timeout=25000)
                    metrics["http_status"] = resp.status if resp is not None else 0
                    if metrics["http_status"] != 200:
                        failures.append(f"http_status={metrics['http_status']}")
                    if not is_portal:
                        page.wait_for_function(
                            "(expected) => document.documentElement.getAttribute('data-theme') === expected",
                            arg=mode.theme, timeout=10000,
                        )
                    page.wait_for_timeout(120)
                    layout = page.evaluate(_LAYOUT_METRICS_JS)
                    metrics.update(layout)

                    if layout["scrollWidth"] > layout["innerWidth"]:
                        failures.append(f"horizontal_overflow:{layout['scrollWidth']}>{layout['innerWidth']}")
                    if mode.is_desktop and is_shell:
                        if layout["asideWidth"] != 232:
                            failures.append(f"aside_width:{layout['asideWidth']}!=232")
                        if layout["navCount"] != 6:
                            failures.append(f"nav_link_count:{layout['navCount']}!=6")
                        tall_links = [x for x in layout["navHeights"] if x["clientHeight"] > 44]
                        if tall_links:
                            failures.append(f"nav_link_wrap:{tall_links}")
                    if mode.theme == "dark":
                        if layout["bodyBg"] == "rgb(255, 255, 255)":
                            failures.append("dark_mode_pure_white_body")
                        if not is_portal and layout["dataTheme"] != "dark":
                            failures.append(f"data_theme_mismatch:{layout['dataTheme']}")

                    page.screenshot(path=str(shot_path), full_page=True)
                    if timeline_dir is not None and (mode.name, slug) in TIMELINE_PICKS:
                        shutil.copy2(shot_path, timeline_dir / shot_path.name)
                except Exception as exc:
                    failures.append(f"exception:{type(exc).__name__}:{exc}")
                finally:
                    page.remove_listener("console", on_console)
                    page.remove_listener("pageerror", on_pageerr)

                if console_errors:
                    failures.append(f"console_errors:{console_errors[:3]}")
                if page_errors:
                    failures.append(f"page_errors:{page_errors[:3]}")

                results.append({
                    "mode": mode.name, "slug": slug, "url": url, "passed": not failures,
                    "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "screenshot": str(shot_path),
                    "console_error_count": len(console_errors), "page_error_count": len(page_errors),
                    "metrics": metrics, "failures": failures,
                })
        finally:
            context.close()
    return results


def _run_interactive_flows(
    browser: Any,
    *,
    workbench_url: str,
    nordic_screenshot_path: Path | None = None,
) -> list[dict[str, Any]]:
    flows: list[dict[str, Any]] = []
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
    context.add_init_script(_init_theme_script("light"))
    page = context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    def _record(name: str, fn: Any) -> None:
        t0 = time.perf_counter()
        before = (len(console_errors), len(page_errors))
        try:
            outcome = fn()
            if isinstance(outcome, tuple):
                detail, extra_metrics = outcome
            else:
                detail, extra_metrics = str(outcome), {}
            nc, np = console_errors[before[0]:], page_errors[before[1]:]
            ok = not nc and not np
            metrics = {**extra_metrics, "console_err": len(nc), "page_err": len(np)}
            entry: dict[str, Any] = {
                "name": name, "passed": ok, "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "detail": detail if ok else f"runtime errors: console={nc[:2]} page={np[:2]}",
            }
            if extra_metrics or not ok:
                entry["metrics"] = metrics
            flows.append(entry)
        except Exception as exc:
            nc, np = console_errors[before[0]:], page_errors[before[1]:]
            flows.append({
                "name": name, "passed": False, "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "detail": f"{type(exc).__name__}: {exc}",
                "metrics": {"console_err": len(nc), "page_err": len(np)},
            })

    try:
        def _flow_store_switch() -> str:
            page.goto(f"{workbench_url}/cockpit", wait_until="networkidle", timeout=25000)
            page.locator('[data-testid="store-switcher-button"]').click()
            page.locator('button[role="menuitem"]', has_text="Momcozy 欧洲站").click()
            page.wait_for_function("() => (document.querySelector('main')?.innerText || '').includes('€')", timeout=15000)
            page.locator('[data-testid="store-switcher-button"]').click()
            page.locator('button[role="menuitem"]', has_text="Momcozy 美国站").click()
            page.wait_for_function("() => (document.querySelector('main')?.innerText || '').includes('$')", timeout=15000)
            return "switched US -> EU (€ visible) -> US ($ restored)"

        def _flow_dark_toggle() -> str:
            page.locator('[data-testid="theme-toggle-pill"]').click()
            page.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'", timeout=8000)
            dark_bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
            if dark_bg == "rgb(255, 255, 255)":
                raise AssertionError(f"Dark toggle produced pure white body background: {dark_bg}")
            page.locator('[data-testid="theme-toggle-pill"]').click()
            page.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'light'", timeout=8000)
            return f"toggled dark (bg={dark_bg}) and back to light"

        def _flow_screen14_draft() -> str:
            page.goto(f"{workbench_url}/catalog", wait_until="networkidle", timeout=25000)
            badge = page.locator('[data-testid="approvals-badge"]')
            badge.wait_for(state="visible", timeout=10000)
            initial_n = int(badge.inner_text().strip())
            page.locator('button[role="tab"]', has_text="选品策略与定价").click()
            page.get_by_text("四角色定价与券后净利率矩阵").wait_for(state="visible", timeout=15000)
            page.locator("button:visible", has_text="打包图文视频并生成上架草稿").first.click()
            page.locator('[role="status"]').first.wait_for(state="visible", timeout=15000)
            page.wait_for_function(
                "(exp) => Number((document.querySelector('[data-testid=\"approvals-badge\"]')?.textContent || '').trim()) === exp",
                arg=initial_n + 1, timeout=15000,
            )
            return f"draft created and approvals badge incremented {initial_n} -> {int(badge.inner_text().strip())}"

        def _flow_approvals_dialogs() -> str:
            page.goto(f"{workbench_url}/approvals", wait_until="networkidle", timeout=25000)
            page.locator("button:visible", has_text="模拟下单结账实测通过").first.click()
            checkout_dlg = page.locator("dialog[open]", has_text="模拟下单结账实测详情")
            checkout_dlg.wait_for(state="visible", timeout=10000)
            checkout_dlg.locator("button", has_text="知道了").click()
            checkout_dlg.wait_for(state="hidden", timeout=10000)

            # Default OPERATOR (op_lin) clicking approve must be blocked 403 with plain-Chinese alert
            c_before_403 = len(console_errors)
            page.locator("footer button:visible", has_text="确认上线").first.click()
            page.locator('[role="alert"][data-testid="approvals-notice-banner"]', has_text="仅审批主管可执行").wait_for(
                state="visible", timeout=15000
            )
            if console_errors[c_before_403:] and all("403" in m for m in console_errors[c_before_403:]):
                del console_errors[c_before_403:]

            # Switch via top-bar operator switcher to APPROVER (appr_zhou) and approve op_lin's proposal
            switcher = page.locator('[data-testid="operator-switcher-button"]')
            switcher.click()
            appr_opt = page.locator('[data-testid="operator-option-appr_zhou"]')
            appr_opt.wait_for(state="visible", timeout=10000)
            appr_opt.click()
            page.locator('[data-testid="operator-switcher-button"]', has_text="周明 · 审批主管").wait_for(state="visible", timeout=15000)
            page.wait_for_load_state("networkidle", timeout=15000)

            page.locator("footer button:visible", has_text="确认上线").first.click()
            page.locator('[role="status"]', has_text="已确认上线").wait_for(state="visible", timeout=15000)
            page.locator('button[role="tab"]', has_text="历史与撤回记录").click()
            rb_btn = page.locator("button:visible", has_text="一键撤回").first
            rb_btn.wait_for(state="visible", timeout=15000)
            rb_btn.click()
            rb_dlg = page.locator("dialog[open]", has_text="确认撤回这次上线？")
            rb_dlg.wait_for(state="visible", timeout=10000)
            rb_dlg.locator("button", has_text="先不撤回").click()
            rb_dlg.wait_for(state="hidden", timeout=10000)

            # Restore default OPERATOR (op_lin) so downstream flows observe clean default landing identity
            switcher.click()
            op_opt = page.locator('[data-testid="operator-option-op_lin"]')
            op_opt.wait_for(state="visible", timeout=10000)
            op_opt.click()
            page.locator('[data-testid="operator-switcher-button"]', has_text="林晨 · 运营专员").wait_for(state="visible", timeout=15000)
            return "checkout dialog ok, OPERATOR blocked 403 plain-Chinese, switched to APPROVER, approved & rollback dialog ok"

        def _flow_brand_switch_nordic() -> tuple[str, dict[str, Any]]:
            page.goto(f"{workbench_url}/cockpit", wait_until="networkidle", timeout=25000)
            page.locator('[data-testid="store-switcher-button"]').click()
            brand_pill = page.locator('[data-testid="brand-pill-nordic-home-demo"]')
            brand_pill.wait_for(state="visible", timeout=15000)
            brand_pill.click()
            nordic_us_item = page.locator('button[role="menuitem"]', has_text="NordicAir 美国站")
            nordic_us_item.wait_for(state="visible", timeout=15000)
            nordic_us_item.click()
            page.wait_for_function(
                """() => {
                  const body = document.body?.innerText || '';
                  const main = document.querySelector('main')?.innerText || '';
                  return body.includes('NordicAir 运营台') && main.includes('32.0%') && main.includes('NordicAir');
                }""",
                timeout=20000,
            )
            page.wait_for_load_state("networkidle", timeout=15000)
            page.wait_for_timeout(250)

            cockpit_text = page.evaluate("() => document.body?.innerText || ''")
            cockpit_momcozy_hits = len(re.findall(r"momcozy", cockpit_text, re.IGNORECASE))
            cockpit_pump_hits = cockpit_text.count("吸奶器")
            if "NordicAir 运营台" not in cockpit_text or "32.0%" not in cockpit_text:
                raise AssertionError("NordicAir /cockpit missing 'NordicAir 运营台' or '32.0%' floor")
            if cockpit_momcozy_hits != 0 or cockpit_pump_hits != 0:
                raise AssertionError(
                    f"NordicAir /cockpit cross-brand leak: Momcozy={cockpit_momcozy_hits}, 吸奶器={cockpit_pump_hits}"
                )

            layout = page.evaluate(_LAYOUT_METRICS_JS)
            overflow = 1 if int(layout["scrollWidth"]) > int(layout["innerWidth"]) else 0
            aside_width = layout["asideWidth"]
            nav_count = int(layout["navCount"])
            sidebar_wrap = sum(1 for x in layout["navHeights"] if int(x["clientHeight"]) > 44)
            if overflow != 0:
                raise AssertionError(f"NordicAir /cockpit overflow: {layout['scrollWidth']}>{layout['innerWidth']}")
            if aside_width != 232:
                raise AssertionError(f"NordicAir /cockpit asideWidth={aside_width}!=232")
            if nav_count != 6:
                raise AssertionError(f"NordicAir /cockpit navCount={nav_count}!=6")
            if sidebar_wrap != 0:
                raise AssertionError(f"NordicAir /cockpit sidebar_wrap={sidebar_wrap}")

            saved_shot = ""
            if nordic_screenshot_path is not None:
                nordic_screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(nordic_screenshot_path), full_page=False)
                saved_shot = str(nordic_screenshot_path)

            page.goto(f"{workbench_url}/catalog", wait_until="networkidle", timeout=25000)
            page.wait_for_function(
                """() => {
                  const body = document.body?.innerText || '';
                  return body.includes('AirPure H13') && body.includes('32.0%');
                }""",
                timeout=20000,
            )
            page.wait_for_timeout(150)
            catalog_text = page.evaluate("() => document.body?.innerText || ''")
            catalog_momcozy_hits = len(re.findall(r"momcozy", catalog_text, re.IGNORECASE))
            catalog_pump_hits = catalog_text.count("吸奶器")
            if "AirPure H13" not in catalog_text or "32.0%" not in catalog_text:
                raise AssertionError("NordicAir /catalog missing 'AirPure H13' or '32.0%' floor")
            if catalog_momcozy_hits != 0 or catalog_pump_hits != 0:
                raise AssertionError(
                    f"NordicAir /catalog cross-brand leak: Momcozy={catalog_momcozy_hits}, 吸奶器={catalog_pump_hits}"
                )

            # Wave 10: /growth commercial-leaks panel + /launchpad offline CSV cold-start under NordicAir (32.0%, 0 leak)
            page.goto(f"{workbench_url}/growth", wait_until="networkidle", timeout=25000)
            leaks_panel = page.locator('[data-testid="commercial-leakage-panel"]')
            leaks_panel.wait_for(state="visible", timeout=20000)
            page.wait_for_function(
                "() => (document.querySelector('[data-testid=\"commercial-leakage-panel\"]')?.innerText || '').includes('32.0%')",
                timeout=15000,
            )
            growth_layout = page.evaluate(_LAYOUT_METRICS_JS)
            growth_text = page.evaluate("() => document.body?.innerText || ''")
            growth_leak = len(re.findall(r"momcozy", growth_text, re.IGNORECASE)) + growth_text.count("吸奶器")
            if int(growth_layout["scrollWidth"]) > int(growth_layout["innerWidth"]) or growth_leak != 0:
                raise AssertionError(f"NordicAir /growth wave10 failed: overflow={growth_layout['scrollWidth']}>{growth_layout['innerWidth']} leak={growth_leak}")

            page.goto(f"{workbench_url}/launchpad", wait_until="networkidle", timeout=25000)
            page.locator('[data-testid="csv-cold-start-toggle"]').click()
            page.locator('[data-testid="load-sample-csv-button"]').click()
            csv_report = page.locator('[data-testid="csv-cold-start-report"]')
            csv_report.wait_for(state="visible", timeout=20000)
            run_diag_btn = page.locator('[data-testid="run-offline-diagnose-button"]')
            page.wait_for_function(
                "() => { const b = document.querySelector('[data-testid=\"run-offline-diagnose-button\"]'); return b && !b.hasAttribute('disabled'); }",
                timeout=15000,
            )
            run_diag_btn.click()
            page.wait_for_function(
                """() => {
                  const b = document.querySelector('[data-testid="run-offline-diagnose-button"]');
                  const r = document.querySelector('[data-testid="csv-cold-start-report"]')?.innerText || '';
                  return b && !b.hasAttribute('disabled') && r.includes('去重实收与毛利估算') && r.includes('32.0%');
                }""",
                timeout=20000,
            )
            lp_layout = page.evaluate(_LAYOUT_METRICS_JS)
            lp_text = page.evaluate("() => document.body?.innerText || ''")
            lp_leak = len(re.findall(r"momcozy", lp_text, re.IGNORECASE)) + lp_text.count("吸奶器")
            if int(lp_layout["scrollWidth"]) > int(lp_layout["innerWidth"]) or lp_leak != 0:
                raise AssertionError(f"NordicAir /launchpad wave10 CSV failed: overflow={lp_layout['scrollWidth']}>{lp_layout['innerWidth']} leak={lp_leak}")

            metrics = {
                "cockpit_momcozy_hits": cockpit_momcozy_hits,
                "cockpit_pump_hits": cockpit_pump_hits,
                "catalog_momcozy_hits": catalog_momcozy_hits,
                "catalog_pump_hits": catalog_pump_hits,
                "growth_wave10_leak": growth_leak,
                "launchpad_csv_leak": lp_leak,
                "overflow": overflow,
                "asideWidth": aside_width,
                "navCount": nav_count,
                "sidebar_wrap": sidebar_wrap,
                "screenshot": saved_shot,
            }
            detail = (
                f"switched to NordicAir 美国站 (32.0% floor, AirPure H13 + /growth leaks + /launchpad offline CSV ok, "
                f"leaks={cockpit_momcozy_hits}/{cockpit_pump_hits}/{catalog_momcozy_hits}/{catalog_pump_hits}/{growth_leak}/{lp_leak}, "
                f"overflow={overflow}, asideWidth={aside_width}, navCount={nav_count}, sidebar_wrap={sidebar_wrap})"
            )
            return detail, metrics

        _record("store_switch_us_eu_us", _flow_store_switch)
        _record("dark_theme_toggle", _flow_dark_toggle)
        _record("screen14_draft_and_badge_increment", _flow_screen14_draft)
        _record("approvals_dialogs_and_lifecycle", _flow_approvals_dialogs)
        _record("brand_switch_momcozy_to_nordic_zero_leak", _flow_brand_switch_nordic)
    finally:
        context.close()
    return flows


def _run_checkout_e2e() -> dict[str, Any]:
    from sandbox.checkout_e2e import CheckoutE2EScenario, run_checkout_e2e_verification  # type: ignore[import-not-found]

    report = run_checkout_e2e_verification(CheckoutE2EScenario(force_runner="playwright_chromium"))
    non_gift_lines = [line for line in report.cart_lines if not line.get("is_gift")]
    flange_values = {str((line.get("properties") or {}).get("Flange", "")) for line in non_gift_lines}
    ps = report.pricing_summary

    failures: list[str] = []
    if report.passed is not True:
        failures.append(f"report.passed={report.passed}")
    if report.runner != "playwright_chromium":
        failures.append(f"runner={report.runner}")
    if len(non_gift_lines) != 2 or flange_values != {"24mm", "27mm"}:
        failures.append(f"split_lines={len(non_gift_lines)} flanges={sorted(flange_values)}")
    if float(ps.get("total_error", 99.0)) != 0.0:
        failures.append(f"total_error={ps.get('total_error')}")
    if int(ps.get("js_error_count", -1)) != 0:
        failures.append(f"js_error_count={ps.get('js_error_count')}")
    if not (bool(ps.get("jsonld_product")) and bool(ps.get("jsonld_faq")) and bool(ps.get("webmcp_detected"))):
        failures.append(f"schema/webmcp={ps.get('jsonld_product')}/{ps.get('jsonld_faq')}/{ps.get('webmcp_detected')}")

    return {
        "passed": not failures,
        "runner": report.runner,
        "duration_ms": report.duration_ms,
        "split_line_count": len(non_gift_lines),
        "flanges": sorted(flange_values),
        "pricing_summary": ps,
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ABI-Shopify OS Wave 8 4-mode headless Chromium E2E verifier")
    parser.add_argument("--artifacts-dir", type=Path, default=Path("/tmp/abi_w6_artifacts"))
    parser.add_argument("--timeline-dir", type=Path, default=None)
    parser.add_argument("--report-json", type=Path, default=None)
    parser.add_argument("--nordic-screenshot", type=Path, default=None)
    parser.add_argument("--skip-checkout-e2e", action="store_true", default=False)
    parser.add_argument("--reuse-workbench-url", type=str, default=None)
    args = parser.parse_args(argv)

    t_total = time.perf_counter()
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    screenshots_dir = args.artifacts_dir / "screenshots"
    env_shot = os.environ.get("ABI_NORDIC_SCREENSHOT_PATH", "").strip()
    nordic_shot_path = (
        args.nordic_screenshot
        if args.nordic_screenshot is not None
        else (Path(env_shot) if env_shot else screenshots_dir / "nordic_brand_switch.png")
    )

    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except ImportError as exc:
        print(f"ERROR: playwright is not installed in {sys.executable}: {exc}", file=sys.stderr)
        return 2

    stack = _LiveStack(reuse_workbench_url=args.reuse_workbench_url)
    renders: list[dict[str, Any]] = []
    interactive_flows: list[dict[str, Any]] = []
    checkout_e2e: dict[str, Any] = {"skipped": True, "passed": True}
    fatal_error: str | None = None

    try:
        stack.start()
        with sync_playwright() as pw:
            browser = _launch_chromium(pw)
            try:
                renders = _run_matrix_renders(
                    browser, workbench_url=stack.workbench_url, portal_url=stack.portal.base_url,
                    screenshots_dir=screenshots_dir, timeline_dir=args.timeline_dir,
                )
                interactive_flows = _run_interactive_flows(
                    browser,
                    workbench_url=stack.workbench_url,
                    nordic_screenshot_path=nordic_shot_path,
                )
            finally:
                browser.close()
    except Exception as exc:
        fatal_error = f"{type(exc).__name__}: {exc}"
    finally:
        stack.stop()

    if fatal_error is None and not args.skip_checkout_e2e:
        try:
            checkout_e2e = _run_checkout_e2e()
        except Exception as exc:
            checkout_e2e = {"passed": False, "error": f"{type(exc).__name__}: {exc}"}

    renders_passed = sum(1 for r in renders if r["passed"])
    flows_passed = sum(1 for f in interactive_flows if f["passed"])
    all_passed = (
        fatal_error is None
        and len(renders) == 32 and renders_passed == 32
        and len(interactive_flows) == 5 and flows_passed == 5
        and bool(checkout_e2e.get("passed"))
    )

    report: dict[str, Any] = {
        "passed": all_passed,
        "engine": "playwright_chromium",
        "duration_ms": round((time.perf_counter() - t_total) * 1000.0, 2),
        "fatal_error": fatal_error,
        "summary": {
            "renders_passed": renders_passed,
            "renders_total": len(renders),
            "interactive_flows_passed": flows_passed,
            "interactive_flows_total": len(interactive_flows),
            "checkout_e2e_passed": bool(checkout_e2e.get("passed")),
            "nordic_screenshot": str(nordic_shot_path),
        },
        "renders": renders,
        "interactive_flows": interactive_flows,
        "checkout_e2e": checkout_e2e,
    }

    default_report_path = args.artifacts_dir / "browser_e2e_report.json"
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    default_report_path.write_text(serialized, encoding="utf-8")
    if args.report_json is not None and args.report_json.resolve() != default_report_path.resolve():
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(serialized, encoding="utf-8")

    print(
        f"BROWSER_E2E_VERDICT: {'PASS' if all_passed else 'FAIL'} "
        f"(renders={renders_passed}/{len(renders)}, flows={flows_passed}/{len(interactive_flows)}, "
        f"checkout_e2e={'SKIP' if args.skip_checkout_e2e else ('PASS' if checkout_e2e.get('passed') else 'FAIL')}, "
        f"duration_ms={report['duration_ms']})"
    )
    if not all_passed:
        if fatal_error:
            print(f"  FATAL: {fatal_error}", file=sys.stderr)
        for item in renders:
            if not item["passed"]:
                print(f"  RENDER FAIL {item['mode']}/{item['slug']}: {item['failures']}", file=sys.stderr)
        for flow in interactive_flows:
            if not flow["passed"]:
                print(f"  FLOW FAIL {flow['name']}: {flow['detail']}", file=sys.stderr)
        if not checkout_e2e.get("passed"):
            print(f"  CHECKOUT E2E FAIL: {checkout_e2e}", file=sys.stderr)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
