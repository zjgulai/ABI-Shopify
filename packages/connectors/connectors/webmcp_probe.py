"""Pure-stdlib offline storefront WebMCP / AI-readiness probe."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

TARGET_AI_CRAWLERS: tuple[str, ...] = (
    "GPTBot",
    "OAI-SearchBot",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
)

_SECRET_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("shopify_token", re.compile(r"\bshp(?:at|ss)_[A-Za-z0-9_]{8,}")),
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}")),
    ("private_key", re.compile(r"BEGIN\s+[A-Z ]*PRIVATE\s+KEY")),
)
_HEADING_RE = re.compile(r"^#{1,6}\s+\S+", re.MULTILINE)
_MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(https?://[^)\s]+\)")


class WebMcpProbeInput(BaseModel):
    """Strict offline input payload for storefront WebMCP probing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    html: str
    robots_txt: str
    llms_txt: str
    store_domain: str | None = None

    @field_validator("store_domain")
    @classmethod
    def _clean_store_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("store_domain must not be blank when provided")
        return cleaned


class WebMcpProbeReport(BaseModel):
    """Structured 0–100 AI-readiness report with actionable Chinese recommendations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    store_domain: str | None
    total_score: int
    model_context_score: int
    jsonld_score: int
    robots_policy_score: int
    llms_txt_score: int
    has_model_context_api: bool
    has_webmcp_manifest: bool
    has_webmcp_tool_attr: bool
    has_jsonld_product: bool
    has_jsonld_faqpage: bool
    has_jsonld_organization: bool
    detected_jsonld_types: list[str]
    robots_crawler_status: dict[str, str]
    llms_has_headings: bool
    llms_has_links: bool
    llms_zero_secret_leak: bool
    secret_leak_detected: bool
    recommendations: list[str]


class _StorefrontHtmlScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.jsonld_blocks: list[str] = []
        self.has_webmcp_manifest = False
        self.has_webmcp_tool_attr = False
        self._in_jsonld_script = False
        self._in_script = False
        self._current_chunks: list[str] = []
        self.script_texts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if "data-webmcp-tool" in attr_map:
            self.has_webmcp_tool_attr = True
        tag_l = tag.lower()
        script_type = attr_map.get("type", "").lower().strip()
        if tag_l in ("script", "link") and "application/webmcp+json" in script_type:
            self.has_webmcp_manifest = True
        if tag_l == "script":
            self._in_script = True
            self._in_jsonld_script = script_type == "application/ld+json"
            self._current_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._current_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_script:
            content = "".join(self._current_chunks)
            if self._in_jsonld_script:
                self.jsonld_blocks.append(content)
            else:
                self.script_texts.append(content)
            self._in_script = False
            self._in_jsonld_script = False
            self._current_chunks = []


def _flatten_jsonld_nodes(obj: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if "@type" in obj:
            out.append(obj)
        graph = obj.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                _flatten_jsonld_nodes(item, out)
    elif isinstance(obj, list):
        for item in obj:
            _flatten_jsonld_nodes(item, out)


def _node_types(node: dict[str, Any]) -> set[str]:
    raw_type = node.get("@type")
    if isinstance(raw_type, str):
        return {raw_type}
    if isinstance(raw_type, list):
        return {str(t) for t in raw_type if isinstance(t, str)}
    return set()


def _parse_robots_groups(robots_txt: str) -> dict[str, list[tuple[str, str]]]:
    groups: dict[str, list[tuple[str, str]]] = {}
    current_agents: list[str] = []
    saw_rule = False

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        directive_raw, value_raw = line.split(":", 1)
        directive = directive_raw.strip().lower()
        value = value_raw.strip()

        if directive == "user-agent":
            agent_key = value.lower()
            if saw_rule:
                current_agents = [agent_key]
                saw_rule = False
            else:
                current_agents.append(agent_key)
            groups.setdefault(agent_key, [])
        elif directive in ("allow", "disallow") and current_agents:
            saw_rule = True
            for agent_key in current_agents:
                groups.setdefault(agent_key, []).append((directive, value))
    return groups


def _evaluate_crawler_policy(groups: dict[str, list[tuple[str, str]]], crawler: str) -> str:
    key = crawler.lower()
    if key in groups:
        rules = groups[key]
    elif "*" in groups:
        rules = groups["*"]
    else:
        return "MISSING"

    if not rules:
        return "ALLOW"

    best_match_len = -1
    best_directive = "allow"
    saw_any_root_rule = False
    for directive, path in rules:
        if path == "" and directive == "disallow":
            saw_any_root_rule = True
            continue
        if path.startswith("/") and "/".startswith(path):
            saw_any_root_rule = True
            length = len(path)
            if length > best_match_len or (length == best_match_len and directive == "allow"):
                best_match_len = length
                best_directive = directive
        elif path == "/":
            saw_any_root_rule = True
            if 1 > best_match_len or (1 == best_match_len and directive == "allow"):
                best_match_len = 1
                best_directive = directive

    if not saw_any_root_rule:
        return "ALLOW"
    return "ALLOW" if best_directive == "allow" else "DISALLOW"


def _detect_secret_leak(text: str) -> bool:
    return any(pattern.search(text) for _, pattern in _SECRET_LEAK_PATTERNS)


def probe_storefront_webmcp(raw_input: WebMcpProbeInput | dict[str, Any]) -> WebMcpProbeReport:
    """Evaluate storefront HTML, robots.txt, and llms.txt offline (0–100)."""
    payload = raw_input if isinstance(raw_input, WebMcpProbeInput) else WebMcpProbeInput.model_validate(raw_input)
    recommendations: list[str] = []

    scanner = _StorefrontHtmlScanner()
    scanner.feed(payload.html)
    scanner.close()

    # 1) Model Context score (0–100)
    has_model_context_api = bool(
        re.search(r"\b(?:document|navigator)\.modelContext\b", payload.html)
    )
    has_webmcp_manifest = scanner.has_webmcp_manifest or ("application/webmcp+json" in payload.html.lower())
    has_webmcp_tool_attr = scanner.has_webmcp_tool_attr

    model_context_score = 0
    if has_model_context_api:
        model_context_score += 40
    else:
        recommendations.append("请在站点脚本中声明 document.modelContext 或 navigator.modelContext 能力入口。")
    if has_webmcp_manifest:
        model_context_score += 30
    else:
        recommendations.append("请补充 application/webmcp+json 工具清单，供 AI 购物代理发现受控操作。")
    if has_webmcp_tool_attr:
        model_context_score += 30
    else:
        recommendations.append("请为关键可交互组件添加 data-webmcp-tool 语义属性。")

    # 2) JSON-LD completeness score (0–100)
    jsonld_nodes: list[dict[str, Any]] = []
    for block in scanner.jsonld_blocks:
        stripped = block.strip()
        if not stripped:
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        _flatten_jsonld_nodes(parsed, jsonld_nodes)

    detected_types: set[str] = set()
    product_nodes: list[dict[str, Any]] = []
    faq_nodes: list[dict[str, Any]] = []
    org_nodes: list[dict[str, Any]] = []
    for node in jsonld_nodes:
        types = _node_types(node)
        detected_types.update(types)
        if "Product" in types:
            product_nodes.append(node)
        if "FAQPage" in types:
            faq_nodes.append(node)
        if "Organization" in types:
            org_nodes.append(node)

    has_product = bool(product_nodes)
    has_faq = bool(faq_nodes)
    has_org = bool(org_nodes)

    jsonld_score = 0
    if has_product:
        jsonld_score += 25
        complete_product = any(
            bool(n.get("name")) and bool(n.get("offers")) and (bool(n.get("description")) or bool(n.get("sku")))
            for n in product_nodes
        )
        if complete_product:
            jsonld_score += 15
        else:
            recommendations.append("请补全 Product JSON-LD 的 name、offers 与 sku/description 字段。")
    else:
        recommendations.append("请在商品页添加结构化 Product JSON-LD 标记。")

    if has_faq:
        jsonld_score += 20
        complete_faq = any(
            isinstance(n.get("mainEntity"), list) and len(n["mainEntity"]) > 0
            for n in faq_nodes
        )
        if complete_faq:
            jsonld_score += 10
        else:
            recommendations.append("请在 FAQPage JSON-LD 中补充非空的 mainEntity 问答列表。")
    else:
        recommendations.append("请添加 FAQPage JSON-LD 以提升 AI 搜索直接问答引用率。")

    if has_org:
        jsonld_score += 20
        complete_org = any(bool(n.get("name")) and bool(n.get("url")) for n in org_nodes)
        if complete_org:
            jsonld_score += 10
        else:
            recommendations.append("请补全 Organization JSON-LD 中的品牌 name 与官网 url。")
    else:
        recommendations.append("请添加 Organization JSON-LD 明确品牌主体身份与权威域名。")

    # 3) robots.txt AI crawler policy score (0–100)
    robots_groups = _parse_robots_groups(payload.robots_txt)
    crawler_status: dict[str, str] = {}
    robots_policy_score = 0
    disallowed_bots: list[str] = []
    missing_bots: list[str] = []
    for crawler in TARGET_AI_CRAWLERS:
        status = _evaluate_crawler_policy(robots_groups, crawler)
        crawler_status[crawler] = status
        if status == "ALLOW":
            robots_policy_score += 20
        elif status == "DISALLOW":
            disallowed_bots.append(crawler)
        else:
            missing_bots.append(crawler)
    if disallowed_bots:
        recommendations.append(
            f"robots.txt 当前拦截了 AI 爬虫：{', '.join(disallowed_bots)}；建议对公开内容调整为 Allow: /。"
        )
    if missing_bots:
        recommendations.append(
            f"robots.txt 缺少明确 AI 爬虫策略：{', '.join(missing_bots)}；建议显式声明 Allow: /。"
        )

    # 4) llms.txt score (0–100)
    llms_text = payload.llms_txt.strip()
    secret_leak_detected = _detect_secret_leak(payload.llms_txt)
    llms_zero_secret_leak = not secret_leak_detected
    llms_has_headings = bool(_HEADING_RE.search(llms_text))
    llms_has_links = bool(_MARKDOWN_LINK_RE.search(llms_text))

    if secret_leak_detected:
        llms_txt_score = 0
        recommendations.append("高危：llms.txt 检测到疑似凭据或密钥片段，请立即脱敏并轮换受影响密钥。")
    elif not llms_text:
        llms_txt_score = 0
        recommendations.append("请补充 llms.txt，使用 Markdown 标题与绝对链接导航核心商品和政策页面。")
    else:
        llms_txt_score = 30
        if llms_has_headings:
            llms_txt_score += 35
        else:
            recommendations.append("请在 llms.txt 中增加清晰的 Markdown 标题层级（# / ##）。")
        if llms_has_links:
            llms_txt_score += 35
        else:
            recommendations.append("请在 llms.txt 中提供可抓取的 Markdown 绝对链接列表（[名称](https://...)）。")

    total_score = round((model_context_score + jsonld_score + robots_policy_score + llms_txt_score) / 4)

    return WebMcpProbeReport(
        store_domain=payload.store_domain,
        total_score=total_score,
        model_context_score=model_context_score,
        jsonld_score=jsonld_score,
        robots_policy_score=robots_policy_score,
        llms_txt_score=llms_txt_score,
        has_model_context_api=has_model_context_api,
        has_webmcp_manifest=has_webmcp_manifest,
        has_webmcp_tool_attr=has_webmcp_tool_attr,
        has_jsonld_product=has_product,
        has_jsonld_faqpage=has_faq,
        has_jsonld_organization=has_org,
        detected_jsonld_types=sorted(detected_types),
        robots_crawler_status=crawler_status,
        llms_has_headings=llms_has_headings,
        llms_has_links=llms_has_links,
        llms_zero_secret_leak=llms_zero_secret_leak,
        secret_leak_detected=secret_leak_detected,
        recommendations=recommendations,
    )


__all__ = [
    "TARGET_AI_CRAWLERS",
    "WebMcpProbeInput",
    "WebMcpProbeReport",
    "probe_storefront_webmcp",
]
