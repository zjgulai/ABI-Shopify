"""Offline Shopify Liquid strict2 sandbox validator.

Auto-detects ``ruby`` + ``liquid`` gem when installed (``ruby_liquid_strict2``);
otherwise executes a pure-Python stdlib strict2 lexer, block, filter, variable,
render-score, script, and metafield validator (``python_strict2_fallback``).

Zero network calls and zero required third-party dependencies.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ENGINE_RUBY_STRICT2 = "ruby_liquid_strict2"
ENGINE_PYTHON_FALLBACK = "python_strict2_fallback"

DEFAULT_RENDER_SCORE_LIMIT = 1000
DEFAULT_COLLECTION_SIZE_HINT = 50
METAFIELD_MAX_BYTES = 131072  # 128 KiB UTF-8

DEPRECATED_LIQUID_FILTERS: frozenset[str] = frozenset(
    {
        "img_url",
        "product_img_url",
        "collection_img_url",
        "article_img_url",
    }
)

DEFAULT_FORBIDDEN_LIQUID_FILTERS: frozenset[str] = frozenset(
    {
        "eval",
        "system",
        "exec",
        "raw_sql",
        "shell_exec",
        "popen",
        "instance_eval",
    }
)

STANDARD_SHOPIFY_GLOBALS: frozenset[str] = frozenset(
    {
        "additional_checkout_buttons",
        "address",
        "addresses",
        "all_products",
        "article",
        "articles",
        "block",
        "blog",
        "blogs",
        "brand",
        "canonical_url",
        "cart",
        "closest",
        "collection",
        "collections",
        "comment_author",
        "content_for_additional_checkout_buttons",
        "content_for_header",
        "content_for_layout",
        "country_option_tags",
        "current_page",
        "current_tags",
        "customer",
        "discount",
        "discounts",
        "font_picker",
        "fulfillment",
        "gift_card",
        "handle",
        "image",
        "images",
        "line_item",
        "linklists",
        "localization",
        "market",
        "markets",
        "media",
        "metafields",
        "metaobject",
        "metaobjects",
        "now",
        "order",
        "page",
        "page_description",
        "page_image",
        "page_title",
        "pages",
        "policy",
        "powered_by_link",
        "predictive_search",
        "product",
        "products",
        "recipient",
        "recommendations",
        "request",
        "routes",
        "search",
        "section",
        "sections",
        "selling_plan",
        "selling_plan_group",
        "settings",
        "shop",
        "sort_by",
        "tax_line",
        "template",
        "theme",
        "variant",
        "variants",
    }
)

_LIQUID_LITERALS: frozenset[str] = frozenset({"true", "false", "nil", "null", "blank", "empty"})

_BLOCK_OPEN_TAGS: frozenset[str] = frozenset(
    {
        "if",
        "unless",
        "for",
        "case",
        "capture",
        "form",
        "tablerow",
        "paginate",
        "comment",
        "raw",
        "schema",
        "stylesheet",
        "javascript",
        "style",
        "doc",
    }
)
_OPAQUE_BODY_TAGS: frozenset[str] = frozenset(
    {"comment", "raw", "schema", "stylesheet", "javascript", "style", "doc"}
)
_BRANCH_TAGS: frozenset[str] = frozenset({"else", "elsif", "when"})
_STANDALONE_TAGS: frozenset[str] = frozenset(
    {
        "assign",
        "break",
        "continue",
        "cycle",
        "decrement",
        "echo",
        "include",
        "increment",
        "layout",
        "liquid",
        "render",
        "section",
        "sections",
    }
)
_END_TAGS: frozenset[str] = frozenset(f"end{tag}" for tag in _BLOCK_OPEN_TAGS)
_KNOWN_TAGS: frozenset[str] = _BLOCK_OPEN_TAGS | _BRANCH_TAGS | _STANDALONE_TAGS | _END_TAGS

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_SCRIPT_TAG_RE = re.compile(r"<script\b((?:[^\"'>]|\"[^\"]*\"|'[^']*')*)>", re.IGNORECASE)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_ATTR_SRC_RE = re.compile(r"(?:^|\s)src\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'=<>`]+))", re.IGNORECASE)
_ATTR_DEFER_RE = re.compile(r"(?:^|\s)defer(?:\s*=|\s|$)", re.IGNORECASE)
_ATTR_ASYNC_RE = re.compile(r"(?:^|\s)async(?:\s*=|\s|$)", re.IGNORECASE)
_FOR_HEADER_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s+in\s+(.+)$", re.DOTALL)
_ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", re.DOTALL)
_PAGINATE_RE = re.compile(r"^(.+?)\s+by\s+(.+)$", re.DOTALL)
_NAMED_PARAM_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*")
_BOOL_SPLIT_RE = re.compile(r"\s+(?:and|or)\s+|==|!=|<>|<=|>=|<|>|\s+contains\s+")
_TOKEN_VAR_RE = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)"
    r"(?:\s*\[\s*([^\]]+)\s*\]|\.[A-Za-z_][A-Za-z0-9_-]*)*"
)
_ROOT_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*")
_RANGE_RE = re.compile(r"^\(\s*(-?\d+)\s*\.\.\s*(-?\d+)\s*\)$")
_DOUBLE_DOT_RE = re.compile(r"\.\.")
_LIMIT_PARAM_RE = re.compile(r"\blimit\s*:\s*(\d+)")
_MAX_MULTIPLIER = 10**12

_RUBY_PROBE_CODE = (
    "require 'liquid'; "
    "Liquid::Template.parse('{{ x }}', error_mode: :strict2, line_numbers: true); "
    "begin; Liquid::Template.parse('{{ x | }}', error_mode: :strict2, line_numbers: true); "
    "abort('strict2_unsupported'); rescue Liquid::SyntaxError; puts Liquid::VERSION; end"
)
_RUBY_AUDIT_SCRIPT = r"""
require 'json'
require 'liquid'

%w[form paginate].each do |tag_name|
  Liquid::Template.register_tag(tag_name, Class.new(Liquid::Block)) unless Liquid::Template.tags.key?(tag_name)
end
%w[schema stylesheet javascript style doc].each do |tag_name|
  Liquid::Template.register_tag(tag_name, Class.new(Liquid::Raw)) unless Liquid::Template.tags.key?(tag_name)
end
%w[section sections layout].each do |tag_name|
  Liquid::Template.register_tag(tag_name, Class.new(Liquid::Tag)) unless Liquid::Template.tags.key?(tag_name)
end

payload = JSON.parse(STDIN.read)
src = payload.fetch('template', '')
allowed = Array(payload['allowed_variables']).map(&:to_s)
score_limit = Integer(payload.fetch('render_score_limit', 1000))
issues = []
render_score = 0

begin
  template = Liquid::Template.parse(src, error_mode: :strict2, line_numbers: true)
  render_score = template.respond_to?(:render_score) ? Integer(template.render_score) : 0
  if template.respond_to?(:warnings)
    template.warnings.each do |w|
      issues << {
        'code' => 'LIQUID_SYNTAX_ERROR',
        'message' => w.message.to_s,
        'line' => w.respond_to?(:line_number) ? w.line_number : nil
      }
    end
  end
  if render_score > score_limit
    issues << {
      'code' => 'LIQUID_RENDER_SCORE_EXCEEDED',
      'message' => "Render score #{render_score} exceeds limit #{score_limit}",
      'symbol' => render_score.to_s
    }
  end
rescue Liquid::SyntaxError => e
  issues << {
    'code' => 'LIQUID_SYNTAX_ERROR',
    'message' => e.message.to_s,
    'line' => e.respond_to?(:line_number) ? e.line_number : nil
  }
rescue StandardError => e
  issues << {
    'code' => 'LIQUID_SYNTAX_ERROR',
    'message' => "#{e.class}: #{e.message}"
  }
end

STDOUT.write(JSON.generate({ 'render_score' => render_score, 'issues' => issues, 'allowed_count' => allowed.length }))
"""


# ---------------------------------------------------------------------------
# Public models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LiquidSandboxIssue:
    """Structured blocking issue reported by the Liquid strict2 sandbox."""

    code: str
    message: str
    severity: str = "error"
    line: int | None = None
    column: int | None = None
    symbol: str | None = None


@dataclass
class LiquidSandboxReport:
    """Outcome of auditing a Liquid template and optional metafield payloads."""

    passed: bool
    engine: str
    render_score: int
    render_score_limit: int
    issues: list[LiquidSandboxIssue] = field(default_factory=list)
    metafield_bytes: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Engine detection
# ---------------------------------------------------------------------------


def _ruby_subprocess_env() -> dict[str, str]:
    env = dict(os.environ)
    venv_gems = Path(sys.prefix) / "gems"
    if venv_gems.is_dir():
        gems_str = str(venv_gems)
        env["GEM_HOME"] = gems_str
        existing = [p for p in env.get("GEM_PATH", "").split(os.pathsep) if p]
        if gems_str not in existing:
            existing.insert(0, gems_str)
        env["GEM_PATH"] = os.pathsep.join(existing)
    return env


def _probe_ruby_liquid(timeout_sec: float = 3.0) -> str | None:
    """Return path to ruby executable if it can load the ``liquid`` gem with ``:strict2``."""
    ruby_bin = shutil.which("ruby")
    if not ruby_bin:
        return None
    try:
        proc = subprocess.run(
            [ruby_bin, "-e", _RUBY_PROBE_CODE],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            env=_ruby_subprocess_env(),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return ruby_bin if proc.returncode == 0 else None


def detect_liquid_engine() -> str:
    """Detect whether ``ruby`` + ``liquid`` gem is available locally."""
    if _probe_ruby_liquid() is not None:
        return ENGINE_RUBY_STRICT2
    return ENGINE_PYTHON_FALLBACK


# ---------------------------------------------------------------------------
# Shared lexical helpers (quote-aware)
# ---------------------------------------------------------------------------


def _line_col_at(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    last_nl = text.rfind("\n", 0, offset)
    col = offset + 1 if last_nl == -1 else offset - last_nl
    return line, col


def _strip_quoted_strings(expr: str) -> str:
    """Replace contents of quoted strings with spaces, preserving length and newlines."""
    out: list[str] = []
    n = len(expr)
    i = 0
    quote: str | None = None
    while i < n:
        ch = expr[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if ch == quote:
                quote = None
            out.append("\n" if ch == "\n" else " ")
        else:
            if ch in ("'", '"'):
                quote = ch
                out.append(" ")
            else:
                out.append(ch)
        i += 1
    return "".join(out)


def _has_unclosed_quote_or_delims(expr: str) -> str | None:
    """Validate balanced quotes, parentheses, and brackets."""
    quote: str | None = None
    stack: list[str] = []
    pairs = {"(": ")", "[": "]"}
    closing = {")", "]"}
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
            elif ch in pairs:
                stack.append(pairs[ch])
            elif ch in closing:
                if not stack or stack.pop() != ch:
                    return f"Unmatched delimiter '{ch}'"
        i += 1
    if quote is not None:
        return f"Unclosed string literal ({quote})"
    if stack:
        return f"Unclosed delimiter expecting '{stack[-1]}'"
    return None


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split ``text`` on ``sep`` outside quotes, parentheses, and brackets."""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch in "([":
                depth += 1
                buf.append(ch)
            elif ch in ")]":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif ch == sep and depth == 0:
                parts.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


@dataclass(frozen=True)
class _LiquidNode:
    kind: str  # "text" | "output" | "tag"
    raw: str
    offset: int
    line: int
    column: int


def _scan_liquid_nodes(source: str) -> tuple[list[_LiquidNode], list[LiquidSandboxIssue]]:
    """Tokenize Liquid source into raw text, ``{{ ... }}`` output, and ``{% ... %}`` tags."""
    nodes: list[_LiquidNode] = []
    issues: list[LiquidSandboxIssue] = []
    n = len(source)
    pos = 0

    while pos < n:
        next_out = source.find("{{", pos)
        next_tag = source.find("{%", pos)
        if next_out == -1 and next_tag == -1:
            nodes.append(_LiquidNode("text", source[pos:], pos, *_line_col_at(source, pos)))
            break

        if next_out != -1 and (next_tag == -1 or next_out < next_tag):
            start = next_out
            kind = "output"
            close_delim = "}}"
        else:
            start = next_tag
            kind = "tag"
            close_delim = "%}"

        if start > pos:
            nodes.append(_LiquidNode("text", source[pos:start], pos, *_line_col_at(source, pos)))

        line, col = _line_col_at(source, start)
        body_start = start + 2
        if body_start < n and source[body_start] == "-":
            body_start += 1

        # Find closing delimiter outside quoted strings.
        quote: str | None = None
        i = body_start
        found_end = -1
        while i < n:
            ch = source[i]
            if quote is not None:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == quote:
                    quote = None
            else:
                if ch in ("'", '"'):
                    quote = ch
                elif source.startswith(close_delim, i):
                    found_end = i
                    break
            i += 1

        if found_end == -1:
            issues.append(
                LiquidSandboxIssue(
                    code="LIQUID_SYNTAX_ERROR",
                    message=f"Unclosed Liquid {'output' if kind == 'output' else 'tag'} delimiter",
                    line=line,
                    column=col,
                    symbol="{{" if kind == "output" else "{%",
                )
            )
            break

        body_end = found_end
        if body_end > body_start and source[body_end - 1] == "-":
            body_end -= 1
        nodes.append(_LiquidNode(kind, source[body_start:body_end], start, line, col))
        pos = found_end + 2

    return nodes, issues


# ---------------------------------------------------------------------------
# Metafield and HTML script checks
# ---------------------------------------------------------------------------


def _audit_metafields(
    metafields_json: dict[str, Any] | str | None,
) -> tuple[dict[str, int], list[LiquidSandboxIssue]]:
    sizes: dict[str, int] = {}
    issues: list[LiquidSandboxIssue] = []
    if metafields_json is None:
        return sizes, issues

    parsed: Any
    if isinstance(metafields_json, str):
        try:
            parsed = json.loads(metafields_json)
        except json.JSONDecodeError as exc:
            issues.append(
                LiquidSandboxIssue(
                    code="LIQUID_SYNTAX_ERROR",
                    message=f"Invalid metafields_json payload: {exc.msg}",
                    line=exc.lineno,
                    column=exc.colno,
                    symbol="metafields_json",
                )
            )
            return sizes, issues
    else:
        parsed = metafields_json

    if isinstance(parsed, dict):
        entries = list(parsed.items())
    else:
        entries = [("__root__", parsed)]

    for key, value in entries:
        key_str = str(key)
        if isinstance(value, str):
            raw_bytes = value.encode("utf-8")
        else:
            raw_bytes = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        byte_len = len(raw_bytes)
        sizes[key_str] = byte_len
        if byte_len > METAFIELD_MAX_BYTES:
            issues.append(
                LiquidSandboxIssue(
                    code="LIQUID_METAFIELD_128KB_EXCEEDED",
                    message=(
                        f"Metafield '{key_str}' size {byte_len} bytes exceeds "
                        f"{METAFIELD_MAX_BYTES} bytes (128 KiB) limit"
                    ),
                    symbol=key_str,
                )
            )
    return sizes, issues


def _mask_html_comments(text: str) -> str:
    return _HTML_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _audit_render_blocking_scripts(html_fragments: list[tuple[str, int]]) -> list[LiquidSandboxIssue]:
    issues: list[LiquidSandboxIssue] = []
    for text, base_line in html_fragments:
        cleaned = _mask_html_comments(text)
        for match in _SCRIPT_TAG_RE.finditer(cleaned):
            attrs = match.group(1) or ""
            src_match = _ATTR_SRC_RE.search(attrs)
            if not src_match:
                continue
            src_val = next((g for g in src_match.groups() if g is not None), "").strip()
            has_defer = _ATTR_DEFER_RE.search(attrs) is not None
            has_async = _ATTR_ASYNC_RE.search(attrs) is not None
            if not (has_defer or has_async):
                line = base_line + cleaned.count("\n", 0, match.start())
                issues.append(
                    LiquidSandboxIssue(
                        code="LIQUID_RENDER_BLOCKING_SCRIPT",
                        message=(
                            f"External <script src=\"{src_val}\"> lacks 'defer' or 'async' attribute"
                        ),
                        line=line,
                        symbol=src_val or "script",
                    )
                )
    return issues


# ---------------------------------------------------------------------------
# Pure-Python strict2 semantic auditor
# ---------------------------------------------------------------------------


class _PythonStrict2Auditor:
    def __init__(
        self,
        *,
        allowed_variables: Iterable[str] | None,
        forbidden_filters: frozenset[str],
        render_score_limit: int,
        collection_size_hint: int,
    ) -> None:
        self.base_allowed = STANDARD_SHOPIFY_GLOBALS | {
            v.strip() for v in (allowed_variables or ()) if v and v.strip()
        }
        self.forbidden_filters = forbidden_filters
        self.render_score_limit = render_score_limit
        self.collection_size_hint = max(1, int(collection_size_hint))
        self.template_bound: set[str] = set()
        self.scope_stack: list[set[str]] = []
        self.block_stack: list[tuple[str, int, int, int]] = []  # (tag, line, col, prev_mult)
        self.current_mult = 1
        self.render_score = 0
        self.issues: list[LiquidSandboxIssue] = []

    def _add_issue(
        self,
        code: str,
        message: str,
        line: int | None = None,
        column: int | None = None,
        symbol: str | None = None,
    ) -> None:
        self.issues.append(
            LiquidSandboxIssue(
                code=code,
                message=message,
                severity="error",
                line=line,
                column=column,
                symbol=symbol,
            )
        )

    def _is_declared(self, name: str) -> bool:
        if name in self.base_allowed or name in self.template_bound or name in _LIQUID_LITERALS:
            return True
        return any(name in frame for frame in reversed(self.scope_stack))

    def _charge(self, cost: int = 1) -> None:
        self.render_score += max(0, cost) * self.current_mult

    def _check_variable_refs(self, expr: str, line: int, col: int) -> None:
        """Check variable roots referenced in an expression segment."""
        stripped = expr.strip()
        if not stripped:
            return
        unquoted = _strip_quoted_strings(stripped)
        if _RANGE_RE.match(stripped):
            return
        # Reject double dot outside valid range expressions like (1..5).
        if _DOUBLE_DOT_RE.search(unquoted):
            if not (unquoted.strip().startswith("(") and unquoted.strip().endswith(")")):
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid '..' token in expression '{stripped}'",
                    line=line,
                    column=col,
                    symbol="..",
                )
                return

        for chunk in _BOOL_SPLIT_RE.split(unquoted):
            chunk = chunk.strip()
            if not chunk or _NUMBER_RE.match(chunk):
                continue
            # Remove outer grouping parens for range or boolean grouping.
            if chunk.startswith("(") and chunk.endswith(")"):
                inner = chunk[1:-1].strip()
                if ".." in inner:
                    range_parts = inner.split("..", 1)
                    for rp in range_parts:
                        self._check_variable_refs(rp, line, col)
                    continue
                self._check_variable_refs(inner, line, col)
                continue

            # Parse bracket sub-expressions recursively and validate root identifier.
            for match in _TOKEN_VAR_RE.finditer(chunk):
                full = match.group(0)
                root_match = _ROOT_IDENT_RE.match(full)
                if not root_match:
                    continue
                root = root_match.group(0)
                # Skip keyword immediately followed by ':' (handled separately by callers).
                end_idx = match.end()
                if end_idx < len(chunk) and chunk[end_idx : end_idx + 1] == ":":
                    continue
                if root in _LIQUID_LITERALS or root in {"and", "or", "contains"}:
                    continue
                if not self._is_declared(root):
                    self._add_issue(
                        "LIQUID_UNDECLARED_VARIABLE",
                        f"Undeclared root variable '{root}'",
                        line=line,
                        column=col,
                        symbol=root,
                    )
                bracket_idx = full.find("[")
                while bracket_idx != -1:
                    close_idx = full.find("]", bracket_idx + 1)
                    if close_idx == -1:
                        break
                    inside = full[bracket_idx + 1 : close_idx].strip()
                    if inside and not _NUMBER_RE.match(inside):
                        self._check_variable_refs(inside, line, col)
                    bracket_idx = full.find("[", close_idx + 1)

    def _check_filtered_expression(self, expr: str, line: int, col: int) -> None:
        stripped = expr.strip()
        if not stripped:
            self._add_issue("LIQUID_SYNTAX_ERROR", "Empty Liquid expression", line=line, column=col)
            return
        delim_err = _has_unclosed_quote_or_delims(stripped)
        if delim_err:
            self._add_issue("LIQUID_SYNTAX_ERROR", delim_err, line=line, column=col)
            return

        segments = _split_top_level(stripped, "|")
        if not segments or not segments[0].strip():
            self._add_issue(
                "LIQUID_SYNTAX_ERROR",
                f"Invalid pipe syntax in '{stripped}'",
                line=line,
                column=col,
                symbol="|",
            )
            return

        self._check_variable_refs(segments[0], line, col)
        self._charge(1)

        for filt_seg in segments[1:]:
            filt_text = filt_seg.strip()
            if not filt_text:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Empty filter segment after '|' in '{stripped}'",
                    line=line,
                    column=col,
                    symbol="|",
                )
                continue
            if ":" in filt_text:
                filt_name, raw_args = filt_text.split(":", 1)
                filt_name = filt_name.strip()
                raw_args = raw_args.strip()
                if not raw_args:
                    self._add_issue(
                        "LIQUID_SYNTAX_ERROR",
                        f"Missing argument after ':' for filter '{filt_name}'",
                        line=line,
                        column=col,
                        symbol=filt_name or ":",
                    )
                    continue
                self._check_filter_args(raw_args, filt_name, line, col)
            else:
                filt_name = filt_text
                if not _IDENT_RE.match(filt_name):
                    self._add_issue(
                        "LIQUID_SYNTAX_ERROR",
                        f"Invalid filter name '{filt_name}'",
                        line=line,
                        column=col,
                        symbol=filt_name,
                    )
                    continue

            if not _IDENT_RE.match(filt_name):
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid filter name '{filt_name}'",
                    line=line,
                    column=col,
                    symbol=filt_name,
                )
                continue

            if filt_name in DEPRECATED_LIQUID_FILTERS:
                self._add_issue(
                    "LIQUID_DEPRECATED_FILTER",
                    f"Deprecated Liquid filter '{filt_name}' is blocked (use image_url instead)",
                    line=line,
                    column=col,
                    symbol=filt_name,
                )
            if filt_name in self.forbidden_filters:
                self._add_issue(
                    "LIQUID_FORBIDDEN_FILTER",
                    f"Forbidden Liquid filter '{filt_name}' is blocked by sandbox policy",
                    line=line,
                    column=col,
                    symbol=filt_name,
                )
            self._charge(1)

    def _check_filter_args(self, raw_args: str, filt_name: str, line: int, col: int) -> None:
        args = _split_top_level(raw_args, ",")
        for arg in args:
            item = arg.strip()
            if not item:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Empty argument in filter '{filt_name}'",
                    line=line,
                    column=col,
                    symbol=filt_name,
                )
                continue
            unquoted = _strip_quoted_strings(item)
            named_match = _NAMED_PARAM_RE.match(unquoted)
            val = item[named_match.end() :].strip() if named_match else item
            if named_match and not val:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Missing value for named argument in filter '{filt_name}'",
                    line=line,
                    column=col,
                    symbol=filt_name,
                )
                continue
            self._check_variable_refs(val, line, col)

    def _estimate_loop_iterations(self, iterable_expr: str, params_text: str) -> int:
        iters = self.collection_size_hint
        range_match = _RANGE_RE.match(iterable_expr.strip())
        if range_match:
            start = int(range_match.group(1))
            end = int(range_match.group(2))
            iters = max(1, abs(end - start) + 1)
        limit_match = _LIMIT_PARAM_RE.search(_strip_quoted_strings(params_text))
        if limit_match:
            limit_val = int(limit_match.group(1))
            iters = min(iters, max(0, limit_val))
        return max(1, iters)

    def _handle_tag(self, raw_tag: str, line: int, col: int) -> None:
        text = raw_tag.strip()
        if not text:
            self._add_issue("LIQUID_SYNTAX_ERROR", "Empty Liquid tag", line=line, column=col)
            return

        parts = text.split(None, 1)
        tag = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""

        if not _IDENT_RE.match(tag) or tag not in _KNOWN_TAGS:
            self._add_issue(
                "LIQUID_SYNTAX_ERROR",
                f"Unknown Liquid tag '{tag}'",
                line=line,
                column=col,
                symbol=tag,
            )
            return

        if tag in _END_TAGS:
            expected_open = tag[3:]
            if not self.block_stack or self.block_stack[-1][0] != expected_open:
                actual = self.block_stack[-1][0] if self.block_stack else "none"
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Unexpected '{tag}' (expected closing for '{actual}')",
                    line=line,
                    column=col,
                    symbol=tag,
                )
                return
            open_tag, _, _, prev_mult = self.block_stack.pop()
            if open_tag in {"for", "tablerow", "form", "paginate"}:
                self.scope_stack.pop()
            if open_tag in {"for", "tablerow"}:
                self.current_mult = prev_mult
            return

        if tag in _BRANCH_TAGS:
            if not self.block_stack:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"'{tag}' used outside a block tag",
                    line=line,
                    column=col,
                    symbol=tag,
                )
                return
            parent = self.block_stack[-1][0]
            valid_parents = {
                "else": {"if", "unless", "case", "for"},
                "elsif": {"if", "unless"},
                "when": {"case"},
            }
            if parent not in valid_parents[tag]:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"'{tag}' is not valid inside '{parent}'",
                    line=line,
                    column=col,
                    symbol=tag,
                )
                return
            if tag in {"elsif", "when"}:
                if not rest:
                    self._add_issue(
                        "LIQUID_SYNTAX_ERROR",
                        f"'{tag}' requires an expression",
                        line=line,
                        column=col,
                        symbol=tag,
                    )
                else:
                    self._check_variable_refs(rest, line, col)
                    self._charge(1)
            return

        if tag == "liquid":
            for offset, ln in enumerate(rest.splitlines()):
                stripped_ln = ln.strip()
                if not stripped_ln or stripped_ln.startswith("#"):
                    continue
                self._handle_tag(stripped_ln, line + offset, col)
            return

        if tag == "assign":
            assign_match = _ASSIGN_RE.match(rest)
            if not assign_match:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid assign syntax '{rest}'",
                    line=line,
                    column=col,
                    symbol="assign",
                )
                return
            var_name = assign_match.group(1)
            rhs = assign_match.group(2).strip()
            self._check_filtered_expression(rhs, line, col)
            self.template_bound.add(var_name)
            return

        if tag == "capture":
            if not _IDENT_RE.match(rest):
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid capture variable name '{rest}'",
                    line=line,
                    column=col,
                    symbol="capture",
                )
                return
            self.template_bound.add(rest)
            self.block_stack.append((tag, line, col, self.current_mult))
            self._charge(1)
            return

        if tag in {"for", "tablerow"}:
            header_match = _FOR_HEADER_RE.match(rest)
            if not header_match:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid {tag} header '{rest}'",
                    line=line,
                    column=col,
                    symbol=tag,
                )
                return
            loop_var = header_match.group(1)
            tail = header_match.group(2).strip()
            # Separate iterable from trailing loop params (limit:, offset:, cols:, reversed).
            param_split = re.split(
                r"\s+(?=(?:limit|offset|cols)\s*:|reversed\b)",
                tail,
                maxsplit=1,
            )
            iterable_expr = param_split[0].strip()
            params_text = param_split[1].strip() if len(param_split) > 1 else ""
            if "|" in _strip_quoted_strings(iterable_expr):
                self._check_filtered_expression(iterable_expr, line, col)
            else:
                self._check_variable_refs(iterable_expr, line, col)
            if params_text:
                param_pairs = re.findall(r"(?:limit|offset|cols)\s*:\s*[^\s,]+", params_text)
                if param_pairs:
                    self._check_filter_args(",".join(param_pairs), tag, line, col)

            iters = self._estimate_loop_iterations(iterable_expr, params_text)
            prev_mult = self.current_mult
            self.current_mult = min(_MAX_MULTIPLIER, prev_mult * iters)
            self.render_score += self.current_mult
            loop_meta = "forloop" if tag == "for" else "tablerowloop"
            self.scope_stack.append({loop_var, loop_meta})
            self.block_stack.append((tag, line, col, prev_mult))
            return

        if tag in {"if", "unless", "case"}:
            if not rest:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"'{tag}' requires a condition",
                    line=line,
                    column=col,
                    symbol=tag,
                )
            else:
                self._check_variable_refs(rest, line, col)
            self.block_stack.append((tag, line, col, self.current_mult))
            self._charge(1)
            return

        if tag == "form":
            if rest:
                self._check_filter_args(rest, "form", line, col)
            self.scope_stack.append({"form"})
            self.block_stack.append((tag, line, col, self.current_mult))
            self._charge(1)
            return

        if tag == "paginate":
            pag_match = _PAGINATE_RE.match(rest)
            if not pag_match:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid paginate syntax '{rest}'",
                    line=line,
                    column=col,
                    symbol="paginate",
                )
            else:
                self._check_variable_refs(pag_match.group(1), line, col)
                self._check_variable_refs(pag_match.group(2), line, col)
            self.scope_stack.append({"paginate"})
            self.block_stack.append((tag, line, col, self.current_mult))
            self._charge(1)
            return

        if tag in _OPAQUE_BODY_TAGS:
            self.block_stack.append((tag, line, col, self.current_mult))
            return

        if tag == "echo":
            self._check_filtered_expression(rest, line, col)
            return

        if tag in {"increment", "decrement"}:
            if not _IDENT_RE.match(rest):
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"Invalid {tag} variable '{rest}'",
                    line=line,
                    column=col,
                    symbol=tag,
                )
            else:
                self.template_bound.add(rest)
            self._charge(1)
            return

        if tag in {"render", "include"}:
            if not rest:
                self._add_issue(
                    "LIQUID_SYNTAX_ERROR",
                    f"'{tag}' requires a snippet name",
                    line=line,
                    column=col,
                    symbol=tag,
                )
                return
            self._check_filter_args(rest, tag, line, col)
            self._charge(2)
            return

        if tag in {"section", "sections", "layout"}:
            self._charge(1)
            return

        if tag == "cycle":
            if rest:
                self._check_filter_args(rest, "cycle", line, col)
            self._charge(1)

    def run(self, nodes: list[_LiquidNode]) -> tuple[int, list[LiquidSandboxIssue]]:
        html_fragments: list[tuple[str, int]] = []
        opaque_tag: str | None = None

        for node in nodes:
            if opaque_tag is not None:
                if node.kind == "tag":
                    first = node.raw.strip().split(None, 1)
                    if first and first[0] == f"end{opaque_tag}":
                        self.block_stack.pop()
                        opaque_tag = None
                continue

            if node.kind == "text":
                html_fragments.append((node.raw, node.line))
            elif node.kind == "output":
                self._check_filtered_expression(node.raw, node.line, node.column)
            elif node.kind == "tag":
                first = node.raw.strip().split(None, 1)
                tag_name = first[0] if first else ""
                self._handle_tag(node.raw, node.line, node.column)
                if tag_name in _OPAQUE_BODY_TAGS and self.block_stack and self.block_stack[-1][0] == tag_name:
                    opaque_tag = tag_name

        while self.block_stack:
            open_tag, open_line, open_col, _ = self.block_stack.pop()
            self._add_issue(
                "LIQUID_SYNTAX_ERROR",
                f"Unclosed block tag '{open_tag}' (missing 'end{open_tag}')",
                line=open_line,
                column=open_col,
                symbol=open_tag,
            )

        self.issues.extend(_audit_render_blocking_scripts(html_fragments))

        if self.render_score > self.render_score_limit:
            self._add_issue(
                "LIQUID_RENDER_SCORE_EXCEEDED",
                (
                    f"Estimated render score {self.render_score} exceeds "
                    f"limit {self.render_score_limit}"
                ),
                symbol=str(self.render_score),
            )
        return self.render_score, self.issues


# ---------------------------------------------------------------------------
# Optional real Ruby strict2 runner
# ---------------------------------------------------------------------------


def _run_ruby_liquid_strict2(
    template_source: str,
    *,
    allowed_variables: list[str],
    render_score_limit: int,
    timeout_sec: float = 5.0,
) -> tuple[int, list[LiquidSandboxIssue]]:
    ruby_bin = _probe_ruby_liquid(timeout_sec=3.0)
    if ruby_bin is None:
        raise RuntimeError(
            "Engine 'ruby_liquid_strict2' requested, but ruby + liquid gem is unavailable."
        )
    payload = json.dumps(
        {
            "template": template_source,
            "allowed_variables": allowed_variables,
            "render_score_limit": render_score_limit,
        }
    )
    proc = subprocess.run(
        [ruby_bin, "-e", _RUBY_AUDIT_SCRIPT],
        input=payload,
        capture_output=True,
        text=True,
        timeout=timeout_sec,
        env=_ruby_subprocess_env(),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ruby_liquid_strict2 subprocess failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout or "{}")
    ruby_score = int(data.get("render_score", 0))
    issues = [
        LiquidSandboxIssue(
            code=str(item.get("code", "LIQUID_SYNTAX_ERROR")),
            message=str(item.get("message", "Liquid parse error")),
            severity="error",
            line=item.get("line"),
            column=item.get("column"),
            symbol=item.get("symbol"),
        )
        for item in data.get("issues", [])
    ]
    return ruby_score, issues


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------


def audit_liquid_template(
    template_source: str,
    *,
    allowed_variables: Iterable[str] | None = None,
    metafields_json: dict[str, Any] | str | None = None,
    render_score_limit: int = DEFAULT_RENDER_SCORE_LIMIT,
    collection_size_hint: int = DEFAULT_COLLECTION_SIZE_HINT,
    forbidden_filters: Iterable[str] | None = None,
    force_engine: str | None = None,
) -> LiquidSandboxReport:
    """Audit a Shopify Liquid template and optional JSON metafields offline.

    Hard-blocking issue codes:
    - ``LIQUID_SYNTAX_ERROR``
    - ``LIQUID_DEPRECATED_FILTER``
    - ``LIQUID_UNDECLARED_VARIABLE``
    - ``LIQUID_FORBIDDEN_FILTER``
    - ``LIQUID_RENDER_SCORE_EXCEEDED``
    - ``LIQUID_RENDER_BLOCKING_SCRIPT``
    - ``LIQUID_METAFIELD_128KB_EXCEEDED``
    """
    if force_engine not in (None, ENGINE_RUBY_STRICT2, ENGINE_PYTHON_FALLBACK):
        raise ValueError(f"Unsupported Liquid engine: {force_engine!r}")

    engine = force_engine if force_engine is not None else detect_liquid_engine()
    effective_forbidden = DEFAULT_FORBIDDEN_LIQUID_FILTERS | frozenset(
        f.strip() for f in (forbidden_filters or ()) if f and f.strip()
    )
    allowed_list = sorted(STANDARD_SHOPIFY_GLOBALS | {v.strip() for v in (allowed_variables or ()) if v.strip()})

    nodes, lex_issues = _scan_liquid_nodes(template_source)
    auditor = _PythonStrict2Auditor(
        allowed_variables=allowed_variables,
        forbidden_filters=effective_forbidden,
        render_score_limit=render_score_limit,
        collection_size_hint=collection_size_hint,
    )
    py_score, py_issues = auditor.run(nodes)
    metafield_bytes, metafield_issues = _audit_metafields(metafields_json)

    all_issues: list[LiquidSandboxIssue] = []
    render_score = py_score

    if engine == ENGINE_RUBY_STRICT2:
        ruby_score, ruby_issues = _run_ruby_liquid_strict2(
            template_source,
            allowed_variables=allowed_list,
            render_score_limit=render_score_limit,
        )
        render_score = max(ruby_score, py_score)
        all_issues.extend(ruby_issues)
        seen = {(i.code, i.symbol, i.line) for i in all_issues}
        for issue in lex_issues + py_issues + metafield_issues:
            key = (issue.code, issue.symbol, issue.line)
            if key not in seen:
                all_issues.append(issue)
                seen.add(key)
    else:
        all_issues.extend(lex_issues)
        all_issues.extend(py_issues)
        all_issues.extend(metafield_issues)

    return LiquidSandboxReport(
        passed=len(all_issues) == 0,
        engine=engine,
        render_score=render_score,
        render_score_limit=render_score_limit,
        issues=all_issues,
        metafield_bytes=metafield_bytes,
    )
