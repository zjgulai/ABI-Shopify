#!/usr/bin/env python3
"""Deterministic pure-stdlib static generator for ABI-Shopify Screen 07 public portal.

Generates a self-contained, zero-credential, read-only executive briefing HTML page
(`apps/public-portal/index.html` and optional `--dist-dir/index.html`).
Fails closed on any secret token, internal hostname, external URL, forbidden pure-white
or gradient style token, backend jargon, or interactive write element.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / "apps" / "public-portal" / "index.html"
DEFAULT_BRAND_PACK = "momcozy-demo"
_BRAND_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

FORBIDDEN_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("shopify-admin-token", re.compile(r"shpat_", re.IGNORECASE)),
    ("shopify-shared-secret", re.compile(r"shpss_", re.IGNORECASE)),
    ("api-sk-token", re.compile(r"(?<![a-zA-Z0-9])sk-[a-zA-Z0-9_-]+")),
    ("bearer-header", re.compile(r"\bBearer\s+", re.IGNORECASE)),
    ("myshopify-domain", re.compile(r"\.myshopify\.com\b", re.IGNORECASE)),
    ("private-key-marker", re.compile(r"PRIVATE\s+KEY", re.IGNORECASE)),
    ("internal-localhost", re.compile(r"\blocalhost\b", re.IGNORECASE)),
    ("internal-loopback-ip", re.compile(r"\b(?:127\.0\.0\.1|0\.0\.0\.0)\b")),
    ("internal-private-ip", re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")),
    ("internal-hostname-suffix", re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:internal|local|corp|lan|svc\.cluster\.local)\b", re.IGNORECASE)),
    ("internal-service-url", re.compile(r"\b(?:control-plane|orchestrator|sandbox|egress|pg16|redis7)\s*:\s*\d{2,5}\b", re.IGNORECASE)),
)

_LIGHT_CSS_VARS: tuple[tuple[str, str], ...] = (
    ("color-scheme", "light dark"), ("--cream", "#F2F0EB"), ("--cream-soft", "#EAE7E0"),
    ("--store-green", "#1E3932"), ("--forest-elevated", "#27473F"), ("--primary", "#006241"),
    ("--gold", "#CBA258"), ("--mint", "#87D7AD"), ("--hairline-cream", "#D8D4CC"),
    ("--hairline-green", "#2A4A41"), ("--muted", "#314C44"), ("--bg-page", "var(--cream)"),
    ("--bg-surface", "var(--cream-soft)"), ("--bg-card", "var(--cream)"), ("--bg-hero", "var(--store-green)"),
    ("--bg-hero-card", "var(--forest-elevated)"), ("--bg-chip", "var(--store-green)"),
    ("--bg-rank", "var(--cream-soft)"), ("--bg-rank-self", "var(--store-green)"),
    ("--ink-rank-self", "var(--cream)"), ("--bg-track", "var(--cream-soft)"), ("--bg-bar", "var(--muted)"),
    ("--bg-bar-self", "var(--primary)"), ("--ink-primary", "var(--store-green)"), ("--ink-muted", "var(--muted)"),
    ("--ink-on-hero", "var(--cream)"), ("--ink-on-hero-soft", "var(--cream-soft)"),
    ("--ink-on-gold", "var(--store-green)"), ("--ink-accent", "var(--primary)"),
    ("--border-surface", "var(--hairline-cream)"), ("--border-hero", "var(--hairline-green)"),
    ("--svg-bg", "var(--cream-soft)"), ("--svg-grid", "var(--hairline-cream)"), ("--svg-line", "var(--primary)"),
    ("--svg-dot-stroke", "var(--cream)"), ("--svg-text", "var(--store-green)"), ("--svg-axis", "var(--muted)"),
    ("--font-display", '"Crimson Pro", Georgia, "Songti SC", serif'),
    ("--font-sans", '"Merriweather Sans", -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans CJK SC", sans-serif'),
    ("--font-mono", '"Source Code Pro", ui-monospace, "SF Mono", Menlo, Consolas, monospace'),
)

_DARK_CSS_VARS: tuple[tuple[str, str], ...] = (
    ("color-scheme", "dark"), ("--gold", "#CBA258"), ("--mint", "#87D7AD"),
    ("--bg-page", "#04201A"), ("--bg-surface", "#1E3932"), ("--bg-card", "#27473F"),
    ("--bg-hero", "#1E3932"), ("--bg-hero-card", "#27473F"), ("--bg-chip", "#27473F"),
    ("--bg-rank", "#1E3932"), ("--bg-rank-self", "#87D7AD"), ("--ink-rank-self", "#04201A"),
    ("--bg-track", "#1E3932"), ("--bg-bar", "#94B1A8"), ("--bg-bar-self", "#87D7AD"),
    ("--ink-primary", "#F2F0EB"), ("--ink-muted", "#94B1A8"), ("--ink-on-hero", "#F2F0EB"),
    ("--ink-on-hero-soft", "#94B1A8"), ("--ink-on-gold", "#04201A"), ("--ink-accent", "#87D7AD"),
    ("--border-surface", "#2A4A41"), ("--border-hero", "#2A4A41"), ("--svg-bg", "#27473F"),
    ("--svg-grid", "#2A4A41"), ("--svg-line", "#87D7AD"), ("--svg-dot-stroke", "#1E3932"),
    ("--svg-text", "#F2F0EB"), ("--svg-axis", "#94B1A8"),
)

FORBIDDEN_HTML_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)), ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)), ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)), ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)), ("as-any", re.compile(r"\bas\s+any\b")),
    ("external-url", re.compile(r"(?:https?:)?//", re.IGNORECASE)), ("script-tag", re.compile(r"<\s*script\b", re.IGNORECASE)),
    ("link-tag", re.compile(r"<\s*link\b", re.IGNORECASE)), ("iframe-tag", re.compile(r"<\s*iframe\b", re.IGNORECASE)),
    ("form-tag", re.compile(r"<\s*form\b", re.IGNORECASE)), ("button-tag", re.compile(r"<\s*button\b", re.IGNORECASE)),
    ("input-tag", re.compile(r"<\s*(?:input|select|textarea)\b", re.IGNORECASE)), ("aside-tag", re.compile(r"<\s*aside\b", re.IGNORECASE)),
    ("fetch-call", re.compile(r"\bfetch\s*\(", re.IGNORECASE)), ("xhr-call", re.compile(r"\bXMLHttpRequest\b", re.IGNORECASE)),
    ("sidebar-marker", re.compile(r"\bsidebar\b", re.IGNORECASE)),
)

FORBIDDEN_JARGON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Waitpoint", re.compile(r"Waitpoint", re.IGNORECASE)), ("SCQA", re.compile(r"SCQA", re.IGNORECASE)),
    ("幂等写入", re.compile(r"幂等写入")), ("OpenRefine", re.compile(r"OpenRefine")),
    ("Key Collision", re.compile(r"Key Collision")), ("Levenshtein", re.compile(r"Levenshtein")),
    ("PG16 RLS", re.compile(r"PG16 RLS")), ("policy_field_exceptions", re.compile(r"policy_field_exceptions")),
    ("KEK+DEK", re.compile(r"KEK\+DEK")), ("pgvector", re.compile(r"pgvector")),
    ("Cron:", re.compile(r"Cron:")), ("GraphQL", re.compile(r"GraphQL", re.IGNORECASE)),
    ("WAL", re.compile(r"\bWAL\b")), ("Webhook", re.compile(r"Webhook", re.IGNORECASE)),
)


class PortalBuildError(ValueError):
    """Raised when portal input or output violates fail-closed rules."""


def _scan_patterns(text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...], label: str) -> None:
    violations: list[str] = []
    for name, pattern in patterns:
        match = pattern.search(text)
        if match:
            violations.append(f"{name}:{match.group(0)!r}")
    if violations:
        raise PortalBuildError(f"Fail-closed {label} check failed: {', '.join(violations)}")


def validate_text_safety(text: str, *, is_html: bool) -> None:
    _scan_patterns(text, FORBIDDEN_SECRET_PATTERNS, "secret/domain")
    _scan_patterns(text, FORBIDDEN_JARGON_PATTERNS, "anti-jargon")
    if is_html:
        _scan_patterns(text, FORBIDDEN_HTML_PATTERNS, "html/style")


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _validate_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    required_keys = (
        "title", "as_of_date", "hero_badge", "hero_headline", "hero_summary",
        "cards", "trend_caption", "trend_points", "competitors", "footer_disclaimer",
    )
    missing = [key for key in required_keys if key not in raw]
    if missing:
        raise PortalBuildError(f"Snapshot missing required keys: {missing}")

    cards = raw["cards"]
    if not isinstance(cards, list) or len(cards) != 3:
        raise PortalBuildError("Snapshot 'cards' must be a list of exactly 3 outcome cards")
    for card in cards:
        if not isinstance(card, dict) or not all(k in card for k in ("label", "value", "note")):
            raise PortalBuildError("Each outcome card must include label, value, and note")

    trend_points = raw["trend_points"]
    if not isinstance(trend_points, list) or len(trend_points) != 7:
        raise PortalBuildError("Snapshot 'trend_points' must contain exactly 7 inspections")
    for pt in trend_points:
        if not isinstance(pt, dict) or "date" not in pt or "score" not in pt:
            raise PortalBuildError("Each trend point must include date and score")
        score = float(pt["score"])
        if not (0.0 <= score <= 100.0):
            raise PortalBuildError(f"Trend score out of range [0, 100]: {score}")

    competitors = raw["competitors"]
    if not isinstance(competitors, list) or len(competitors) != 5:
        raise PortalBuildError("Snapshot 'competitors' must contain exactly 5 industry brands")
    for comp in competitors:
        if not isinstance(comp, dict) or "brand" not in comp or "share" not in comp:
            raise PortalBuildError("Each competitor entry must include brand and share")
        share = float(comp["share"])
        if not (0.0 <= share <= 100.0):
            raise PortalBuildError(f"Competitor share out of range [0, 100]: {share}")

    return raw


def _build_trend_svg(points: list[dict[str, Any]]) -> str:
    width, height = 760, 276
    pad_left, pad_right, pad_top, pad_bottom = 56, 40, 34, 52
    plot_w, plot_h = width - pad_left - pad_right, height - pad_top - pad_bottom

    scores = [float(p["score"]) for p in points]
    min_score = max(0.0, min(scores) - 4.0)
    max_score = min(100.0, max(scores) + 4.0)
    if max_score - min_score < 8.0:
        min_score = max(0.0, max_score - 8.0)

    def _x(idx: int) -> float:
        return pad_left + (plot_w * idx / (len(points) - 1))

    def _y(val: float) -> float:
        ratio = (val - min_score) / (max_score - min_score)
        return pad_top + plot_h * (1.0 - ratio)

    coords = [(_x(i), _y(float(p["score"])), str(p["date"]), float(p["score"])) for i, p in enumerate(points)]
    polyline_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in coords)
    area_pts = (
        f"{coords[0][0]:.1f},{pad_top + plot_h:.1f} "
        + polyline_pts
        + f" {coords[-1][0]:.1f},{pad_top + plot_h:.1f}"
    )

    grid_lines: list[str] = []
    for step in range(4):
        tick_val = min_score + (max_score - min_score) * step / 3.0
        gy = _y(tick_val)
        grid_lines.append(
            f'          <line x1="{pad_left}" y1="{gy:.1f}" x2="{width - pad_right}" y2="{gy:.1f}" '
            f'stroke="var(--svg-grid)" stroke-width="1" stroke-dasharray="4 4" />'
        )
        grid_lines.append(
            f'          <text x="{pad_left - 12}" y="{gy + 5:.1f}" text-anchor="end" '
            f'fill="var(--svg-axis)" font-size="13" font-family="Source Code Pro, monospace">{tick_val:.0f}</text>'
        )

    nodes: list[str] = []
    for i, (x, y, label, score) in enumerate(coords):
        is_latest = i == len(coords) - 1
        dot_fill = "var(--gold)" if is_latest else "var(--svg-line)"
        dot_radius = "7" if is_latest else "5.5"
        score_text = f"{score:.0f}" if score.is_integer() else f"{score:.1f}"
        nodes.append(
            f'          <circle cx="{x:.1f}" cy="{y:.1f}" r="{dot_radius}" '
            f'fill="{dot_fill}" stroke="var(--svg-dot-stroke)" stroke-width="2.5" />'
        )
        nodes.append(
            f'          <text x="{x:.1f}" y="{y - 14:.1f}" text-anchor="middle" '
            f'fill="var(--svg-text)" font-size="14" font-weight="600" '
            f'font-family="Source Code Pro, monospace">{_esc(score_text)}</text>'
        )
        nodes.append(
            f'          <text x="{x:.1f}" y="{height - 20}" text-anchor="middle" '
            f'fill="var(--svg-axis)" font-size="13" font-family="Source Code Pro, monospace">{_esc(label)}</text>'
        )

    parts = [
        f'        <svg class="trend-svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="trend-svg-title trend-svg-desc">',
        '          <title id="trend-svg-title">近 7 次全站巡检健康趋势</title>',
        '          <desc id="trend-svg-desc">展示近 7 次全站巡检健康分从期初到期末的连续变化走势。</desc>',
        f'          <rect x="0" y="0" width="{width}" height="{height}" rx="12" fill="var(--svg-bg)" />',
        *grid_lines,
        f'          <line x1="{pad_left}" y1="{pad_top + plot_h:.1f}" '
        f'x2="{width - pad_right}" y2="{pad_top + plot_h:.1f}" stroke="var(--svg-grid)" stroke-width="1.5" />',
        f'          <polygon points="{area_pts}" fill="var(--mint)" fill-opacity="0.22" />',
        f'          <polyline points="{polyline_pts}" fill="none" stroke="var(--svg-line)" '
        f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />',
        *nodes,
        "        </svg>",
    ]
    return "\n".join(parts)


def _build_competitor_rows(competitors: list[dict[str, Any]]) -> str:
    max_share = max(float(item["share"]) for item in competitors)
    scale_cap = max(max_share * 1.12, 30.0)
    rows: list[str] = []
    for rank, item in enumerate(competitors, start=1):
        brand = _esc(item["brand"])
        share = float(item["share"])
        is_self = bool(item.get("is_self", False))
        bar_pct = max(4.0, min(100.0, (share / scale_cap) * 100.0))
        row_cls = "comp-row comp-row-self" if is_self else "comp-row"
        fill_cls = "comp-bar-fill comp-bar-self" if is_self else "comp-bar-fill"
        tag = '<span class="self-pill">本品牌</span>' if is_self else ""
        rows.append(
            f'          <li class="{row_cls}">\n'
            f'            <div class="comp-brand"><span class="comp-rank">{rank}</span>'
            f'<span class="comp-name">{brand}</span>{tag}</div>\n'
            f'            <div class="comp-track" aria-hidden="true">'
            f'<div class="{fill_cls}" style="width: {bar_pct:.2f}%"></div></div>\n'
            f'            <div class="comp-value tabular-nums">{share:.1f}%</div>\n'
            f"          </li>"
        )
    return "\n".join(rows)


def render_portal_html(snapshot: dict[str, Any]) -> str:
    validated = _validate_snapshot(snapshot)
    cards_html = "\n".join(
        f'          <article class="kpi-card">\n'
        f'            <p class="kpi-label">{_esc(card["label"])}</p>\n'
        f'            <p class="kpi-value tabular-nums">{_esc(card["value"])}</p>\n'
        f'            <p class="kpi-note">{_esc(card["note"])}</p>\n'
        f"          </article>"
        for card in validated["cards"]
    )
    trend_svg = _build_trend_svg(validated["trend_points"])
    comp_rows = _build_competitor_rows(validated["competitors"])
    total_share = sum(float(c["share"]) for c in validated["competitors"])

    title = _esc(validated["title"])
    as_of = _esc(validated["as_of_date"])
    hero_badge = _esc(validated["hero_badge"])
    hero_headline = _esc(validated["hero_headline"])
    hero_summary = _esc(validated["hero_summary"])
    trend_caption = _esc(validated["trend_caption"])
    footer_disclaimer = _esc(validated["footer_disclaimer"])
    light_vars_css = "\n".join(f"        {k}: {v};" for k, v in _LIGHT_CSS_VARS)
    dark_media_css = "\n".join(f"          {k}: {v};" for k, v in _DARK_CSS_VARS)
    dark_attr_css = "\n".join(f"        {k}: {v};" for k, v in _DARK_CSS_VARS)

    rendered = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="robots" content="noindex, nofollow" />
    <meta name="referrer" content="no-referrer" />
    <title>{title}</title>
    <style>
      :root {{
{light_vars_css}
      }}

      @media (prefers-color-scheme: dark) {{
        :root:not([data-theme="light"]) {{
{dark_media_css}
        }}
      }}

      [data-theme="dark"] {{
{dark_attr_css}
      }}

      *,
      *::before,
      *::after {{
        box-sizing: border-box;
      }}

      html,
      body {{
        margin: 0;
        padding: 0;
        background-color: var(--bg-page);
        color: var(--ink-primary);
        font-family: var(--font-sans);
        line-height: 1.55;
        overflow-x: hidden;
      }}

      .tabular-nums {{
        font-variant-numeric: tabular-nums lining-nums;
      }}

      .page-shell {{
        width: 100%;
        max-width: 1120px;
        margin: 0 auto;
        padding: 20px 24px 48px;
      }}

      .topbar {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px 20px;
        padding: 14px 18px;
        margin-bottom: 24px;
        background-color: var(--bg-surface);
        border: 1px solid var(--border-surface);
        border-radius: 14px;
      }}

      .brand-group {{
        display: flex;
        align-items: center;
        gap: 10px;
        min-width: 0;
      }}

      .brand-mark {{
        width: 28px;
        height: 28px;
        flex: 0 0 28px;
        display: block;
      }}

      .brand-title {{
        margin: 0;
        font-size: 15px;
        font-weight: 700;
        color: var(--ink-primary);
        letter-spacing: 0.01em;
      }}

      .nav-and-date {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 10px 18px;
      }}

      .anchor-nav {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 14px;
      }}

      .anchor-nav a {{
        color: var(--ink-muted);
        text-decoration: none;
        font-size: 13px;
        font-weight: 600;
        padding: 4px 2px;
        border-bottom: 2px solid transparent;
      }}

      .anchor-nav a:hover,
      .anchor-nav a:focus-visible {{
        color: var(--ink-accent);
        border-bottom-color: var(--ink-accent);
        outline: none;
      }}

      .date-pill {{
        display: inline-flex;
        align-items: center;
        padding: 5px 12px;
        border-radius: 50px;
        background-color: var(--bg-card);
        border: 1px solid var(--border-surface);
        color: var(--ink-muted);
        font-family: var(--font-mono);
        font-size: 12px;
        white-space: nowrap;
      }}

      .hero {{
        background-color: var(--bg-hero);
        color: var(--ink-on-hero);
        border: 1px solid var(--border-hero);
        border-radius: 20px;
        padding: 32px;
        margin-bottom: 24px;
      }}

      .hero-badge {{
        display: inline-block;
        padding: 4px 12px;
        border-radius: 50px;
        background-color: var(--gold);
        color: var(--ink-on-gold);
        font-size: 12px;
        font-weight: 700;
        margin-bottom: 14px;
      }}

      .hero h1 {{
        margin: 0 0 12px;
        font-family: var(--font-display);
        font-size: 32px;
        font-weight: 600;
        line-height: 1.25;
        color: var(--ink-on-hero);
      }}

      .hero-summary {{
        margin: 0;
        max-width: 760px;
        font-size: 15px;
        color: var(--ink-on-hero-soft);
      }}

      .kpi-grid {{
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 16px;
        margin-top: 26px;
        padding-top: 24px;
        border-top: 1px solid var(--border-hero);
        align-items: stretch;
      }}

      .kpi-card {{
        background-color: var(--bg-hero-card);
        border: 1px solid var(--border-hero);
        border-radius: 14px;
        padding: 18px 20px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-width: 0;
      }}

      .kpi-label {{
        margin: 0 0 8px;
        font-size: 13px;
        color: var(--mint);
        font-weight: 600;
      }}

      .kpi-value {{
        margin: 0 0 8px;
        font-family: var(--font-display);
        font-size: 30px;
        font-weight: 600;
        line-height: 1.15;
        color: var(--ink-on-hero);
      }}

      .kpi-note {{
        margin: 0;
        font-size: 12.5px;
        color: var(--ink-on-hero-soft);
      }}

      .panel {{
        background-color: var(--bg-surface);
        border: 1px solid var(--border-surface);
        border-radius: 18px;
        padding: 26px 28px;
        margin-bottom: 24px;
      }}

      .panel-header {{
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        justify-content: space-between;
        gap: 8px 16px;
        margin-bottom: 18px;
      }}

      .panel-title {{
        margin: 0;
        font-family: var(--font-display);
        font-size: 24px;
        font-weight: 600;
        color: var(--ink-primary);
      }}

      .panel-sub {{
        margin: 0;
        font-size: 13px;
        color: var(--ink-muted);
      }}

      .status-chip {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 50px;
        background-color: var(--bg-chip);
        border: 1px solid var(--border-hero);
        color: var(--mint);
        font-size: 12.5px;
        font-weight: 600;
      }}

      .status-dot {{
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background-color: var(--mint);
      }}

      .trend-figure {{
        margin: 0;
      }}

      .trend-frame {{
        width: 100%;
        overflow: hidden;
        border-radius: 12px;
        border: 1px solid var(--border-surface);
        background-color: var(--svg-bg);
      }}

      .trend-svg {{
        display: block;
        width: 100%;
        height: auto;
      }}

      .trend-caption {{
        margin: 12px 0 0;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px 16px;
        font-size: 13.5px;
        font-weight: 600;
        color: var(--ink-primary);
      }}

      .trend-caption-note {{
        font-size: 12.5px;
        font-weight: 400;
        color: var(--ink-muted);
      }}

      .comp-list {{
        list-style: none;
        margin: 0;
        padding: 0;
        display: flex;
        flex-direction: column;
        gap: 10px;
      }}

      .comp-row {{
        display: grid;
        grid-template-columns: 168px minmax(0, 1fr) 64px;
        align-items: center;
        gap: 14px;
        padding: 12px 14px;
        border-radius: 12px;
        background-color: var(--bg-card);
        border: 1px solid var(--border-surface);
      }}

      .comp-row-self {{
        border-color: var(--ink-accent);
        background-color: var(--bg-card);
      }}

      .comp-brand {{
        display: flex;
        align-items: center;
        gap: 8px;
        min-width: 0;
      }}

      .comp-rank {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 22px;
        height: 22px;
        flex: 0 0 22px;
        border-radius: 50%;
        background-color: var(--bg-rank);
        border: 1px solid var(--border-surface);
        font-family: var(--font-mono);
        font-size: 12px;
        font-weight: 600;
        color: var(--ink-muted);
      }}

      .comp-row-self .comp-rank {{
        background-color: var(--bg-rank-self);
        border-color: var(--bg-rank-self);
        color: var(--ink-rank-self);
      }}

      .comp-name {{
        font-size: 14px;
        font-weight: 600;
        color: var(--ink-primary);
        white-space: nowrap;
      }}

      .self-pill {{
        display: inline-block;
        padding: 1px 7px;
        border-radius: 50px;
        background-color: var(--gold);
        color: var(--ink-on-gold);
        font-size: 11px;
        font-weight: 700;
        white-space: nowrap;
      }}

      .comp-track {{
        width: 100%;
        height: 14px;
        border-radius: 50px;
        background-color: var(--bg-track);
        border: 1px solid var(--border-surface);
        overflow: hidden;
      }}

      .comp-bar-fill {{
        height: 100%;
        border-radius: 50px;
        background-color: var(--bg-bar);
      }}

      .comp-bar-self {{
        background-color: var(--bg-bar-self);
      }}

      .comp-value {{
        text-align: right;
        font-family: var(--font-mono);
        font-size: 14px;
        font-weight: 700;
        color: var(--ink-primary);
      }}

      .comp-footnote {{
        margin: 14px 0 0;
        font-size: 12.5px;
        color: var(--ink-muted);
      }}

      .footer {{
        padding: 18px 20px;
        border-top: 1px solid var(--border-surface);
        color: var(--ink-muted);
        font-size: 12.5px;
      }}

      .footer p {{
        margin: 0 0 6px;
      }}

      .footer p:last-child {{
        margin-bottom: 0;
      }}

      @media (max-width: 760px) {{
        .page-shell {{
          padding: 14px 14px 36px;
        }}

        .topbar {{
          padding: 12px 14px;
        }}

        .brand-title {{
          font-size: 14px;
        }}

        .hero {{
          padding: 22px 18px;
          border-radius: 16px;
        }}

        .hero h1 {{
          font-size: 24px;
        }}

        .kpi-grid {{
          grid-template-columns: 1fr;
          gap: 12px;
        }}

        .kpi-value {{
          font-size: 26px;
        }}

        .panel {{
          padding: 20px 16px;
          border-radius: 16px;
        }}

        .panel-title {{
          font-size: 20px;
        }}

        .comp-row {{
          grid-template-columns: 1fr 56px;
          grid-template-areas:
            "brand value"
            "track track";
          gap: 8px 10px;
        }}

        .comp-brand {{
          grid-area: brand;
        }}

        .comp-value {{
          grid-area: value;
        }}

        .comp-track {{
          grid-area: track;
        }}
      }}
    </style>
  </head>
  <body>
    <div class="page-shell">
      <header class="topbar">
        <div class="brand-group">
          <svg class="brand-mark" viewBox="0 0 28 28" aria-hidden="true">
            <rect x="0" y="0" width="28" height="28" rx="8" fill="#1E3932" />
            <rect x="6" y="15" width="4" height="7" rx="1.5" fill="#87D7AD" />
            <rect x="12" y="11" width="4" height="11" rx="1.5" fill="#CBA258" />
            <rect x="18" y="6" width="4" height="16" rx="1.5" fill="#F2F0EB" />
          </svg>
          <p class="brand-title">{title}</p>
        </div>
        <div class="nav-and-date">
          <nav class="anchor-nav" aria-label="简报导航">
            <a href="#conclusion">核心结论</a>
            <a href="#trend">健康趋势</a>
            <a href="#benchmark">竞品对比</a>
          </nav>
          <span class="date-pill tabular-nums">数据截至 {as_of}</span>
        </div>
      </header>

      <main>
        <section id="conclusion" class="hero" aria-labelledby="conclusion-heading">
          <span class="hero-badge">{hero_badge}</span>
          <h1 id="conclusion-heading">{hero_headline}</h1>
          <p class="hero-summary">{hero_summary}</p>
          <div class="kpi-grid">
{cards_html}
          </div>
        </section>

        <section id="trend" class="panel" aria-labelledby="trend-heading">
          <div class="panel-header">
            <div>
              <h2 id="trend-heading" class="panel-title">健康趋势 · 近 7 次全站巡检</h2>
              <p class="panel-sub">连续追踪店铺体检综合得分，金色节点为最新一次巡检</p>
            </div>
            <span class="status-chip"><span class="status-dot" aria-hidden="true"></span>运行平稳</span>
          </div>
          <figure class="trend-figure">
            <div class="trend-frame">
{trend_svg}
            </div>
            <figcaption class="trend-caption">
              <span>{trend_caption}</span>
              <span class="trend-caption-note tabular-nums">统计周期：近 7 次全站巡检 · 截至 {as_of}</span>
            </figcaption>
          </figure>
        </section>

        <section id="benchmark" class="panel" aria-labelledby="benchmark-heading">
          <div class="panel-header">
            <div>
              <h2 id="benchmark-heading" class="panel-title">竞品对比 · 行业搜索曝光前五名</h2>
              <p class="panel-sub">按主要搜索入口自然与品牌词综合曝光占比统计</p>
            </div>
          </div>
          <ul class="comp-list">
{comp_rows}
          </ul>
          <p class="comp-footnote tabular-nums">注：以上前五名曝光占比合计 {total_share:.1f}%，仅作行业横向趋势参考。</p>
        </section>
      </main>

      <footer class="footer">
        <p>{footer_disclaimer}</p>
        <p class="tabular-nums">数据截至 {as_of} · 纯静态只读分享版 · 禁止搜索引擎抓取</p>
      </footer>
    </div>
  </body>
</html>
"""
    validate_text_safety(rendered, is_html=True)
    return rendered


def _packs_brands_dir() -> Path:
    env_dir = os.environ.get("ABI_PACKS_DIR", "").strip()
    root = Path(env_dir).expanduser().resolve() if env_dir else (REPO_ROOT / "packs").resolve()
    return root / "brands"


def load_brand_portal_snapshot(brand_id: str = DEFAULT_BRAND_PACK) -> dict[str, Any]:
    cleaned = brand_id.strip() if isinstance(brand_id, str) else ""
    if not cleaned or not _BRAND_ID_RE.fullmatch(cleaned):
        raise PortalBuildError(f"Invalid brand pack identifier: {brand_id!r}")
    brands_dir = _packs_brands_dir()
    brand_dir = brands_dir / cleaned
    brand_json = brand_dir / "brand.json"
    if brand_dir.is_symlink() or brand_json.is_symlink() or not brand_json.is_file():
        raise PortalBuildError(f"Brand pack JSON not found for '{cleaned}': {brand_json}")
    try:
        parsed = json.loads(brand_json.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PortalBuildError(f"Invalid brand pack JSON in {brand_json}: {exc}") from exc
    fixtures = parsed.get("demo_fixtures") if isinstance(parsed, dict) else None
    portal = fixtures.get("public_portal") if isinstance(fixtures, dict) else None
    if not isinstance(portal, dict):
        raise PortalBuildError(f"Brand pack '{cleaned}' missing demo_fixtures.public_portal object")
    validate_text_safety(json.dumps(portal, ensure_ascii=False), is_html=False)
    return portal


DEFAULT_SNAPSHOT: dict[str, Any] = load_brand_portal_snapshot(DEFAULT_BRAND_PACK)


def _load_snapshot(snapshot_path: Path | None, brand_pack: str = DEFAULT_BRAND_PACK) -> dict[str, Any]:
    if snapshot_path is None:
        return load_brand_portal_snapshot(brand_pack)
    raw_text = snapshot_path.read_text(encoding="utf-8")
    validate_text_safety(raw_text, is_html=False)
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise PortalBuildError(f"Invalid snapshot JSON in {snapshot_path}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise PortalBuildError("Snapshot JSON root must be an object")
    return parsed


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".portal_build.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _check_file(path: Path, expected: str) -> list[str]:
    if not path.is_file():
        return [f"Missing generated file: {path}"]
    errors: list[str] = []
    actual = path.read_text(encoding="utf-8")
    try:
        validate_text_safety(actual, is_html=True)
    except PortalBuildError as exc:
        errors.append(f"{path}: {exc}")
    if actual != expected:
        errors.append(f"Deterministic drift detected in {path}")
    return errors


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build or verify the Screen 07 zero-credential read-only public portal.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Target index.html path (default: apps/public-portal/index.html).")
    parser.add_argument("--dist-dir", type=Path, default=None, help="Optional dist directory to also write/check index.html.")
    parser.add_argument("--brand-pack", type=str, default=DEFAULT_BRAND_PACK, help="Brand pack ID under packs/brands/<id>/brand.json (default: momcozy-demo).")
    parser.add_argument("--snapshot-json", type=Path, default=None, help="Optional sanitized JSON snapshot overriding brand pack defaults.")
    parser.add_argument("--check", action="store_true", help="Verify target HTML matches deterministic build and passes safety checks.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        snapshot = _load_snapshot(args.snapshot_json, args.brand_pack)
        html_doc = render_portal_html(snapshot)
    except PortalBuildError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    targets = [args.output]
    if args.dist_dir is not None:
        targets.append(args.dist_dir / "index.html")

    if args.check:
        errors: list[str] = []
        for target in targets:
            errors.extend(_check_file(target, html_doc))
        if errors:
            for err in errors:
                print(f"CHECK_FAIL: {err}", file=sys.stderr)
            return 1
        print(f"PORTAL_CHECK_OK files={len(targets)} bytes={len(html_doc.encode('utf-8'))}")
        return 0

    for target in targets:
        _write_atomic(target, html_doc)
    print(f"PORTAL_BUILD_OK files={len(targets)} bytes={len(html_doc.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
