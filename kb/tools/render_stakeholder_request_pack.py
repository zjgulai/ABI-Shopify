#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render stakeholder request messages from the owner review briefing package."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


BOUNDARY = {
    "provider_call": False,
    "shopify_access": False,
    "ad_platform_access": False,
    "ga4_gsc_access": False,
    "wms_3pl_access": False,
    "customer_system_access": False,
    "external_write": False,
    "live_send": False,
    "production_side_effect": "none",
}


REQUEST_HINTS = {
    "ask-a-provider-smoke": {
        "subject": "请确认 DeepSeek Key 页面手动 smoke 时间窗",
        "materials": ["页面可手动输入的 DeepSeek API Key", "3-5 个标准问题 smoke 时间窗", "回答截图或摘要记录人"],
        "reply_template": "确认 smoke 时间窗、执行人和证据保存位置。",
    },
    "ask-c-test-store-auth": {
        "subject": "请确认 Shopify development store 只读授权窗口",
        "materials": ["development store 域名", "现场执行 shopify auth login 的 owner", "只读 whoami/基础数据检查窗口"],
        "reply_template": "确认测试店域名、现场授权人和只读检查时间。",
    },
    "ask-e-ops-data": {
        "subject": "请提供运营 Agent 脱敏经营快照",
        "materials": ["SKU/Listing 字段", "广告摘要", "库存履约摘要", "VOC 标签", "合规/授权字段"],
        "reply_template": "确认可提供字段、脱敏方式和交付路径。",
    },
    "ask-b-real-material": {
        "subject": "请提供下一批真实材料入库队列",
        "materials": ["字幕或视频转写", "帖子正文", "截图文字", "评论摘要", "来源链接或来源说明"],
        "reply_template": "确认材料清单、来源边界和人审 owner。",
    },
    "ask-d-catalog-discovery": {
        "subject": "请确认 Catalog discovery 前置状态",
        "materials": ["Loop C 只读授权状态", "agent profile/credentials 状态摘要", "当天 tool schema 复核 owner"],
        "reply_template": "确认 discovery 前置状态和只读验证窗口。",
    },
    "ask-g-governance": {
        "subject": "请确认每周 owner review 固定机制",
        "materials": ["固定会议时间", "参会 owner", "证据台账位置", "下周 loop 指派规则"],
        "reply_template": "确认 owner review cadence、主持人和证据归档位置。",
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render stakeholder request message pack.")
    parser.add_argument("--briefing-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("briefing JSON must be an object")
    return data


def build_messages(briefing: dict[str, Any]) -> list[dict[str, Any]]:
    evidence_by_ask = {
        item["ask_id"]: item["evidence_required"]
        for item in briefing.get("evidence_ledger", [])
        if isinstance(item, dict) and "ask_id" in item
    }
    messages = []
    for row in briefing.get("decision_rows", []):
        if not isinstance(row, dict):
            continue
        ask_id = row["ask_id"]
        hints = REQUEST_HINTS.get(ask_id, {})
        materials = hints.get("materials", [])
        lines = [
            f"主题: {hints.get('subject', '请确认 Loop Engineering 资源投入项')}",
            "",
            f"Owner: {row['decision_owner']}",
            f"请求决策: {row['requested_decision']}",
            f"业务价值: {row['business_value']}",
            f"边界: {row['approval_boundary']}",
            f"需要材料: {'; '.join(materials) if materials else '按决策表补充材料'}",
            f"验收证据: {evidence_by_ask.get(ask_id, 'owner review evidence')}",
            f"回复建议: {hints.get('reply_template', '确认 owner、材料和时间窗。')}",
        ]
        messages.append(
            {
                "message_id": f"stakeholder-request-{len(messages)+1:02d}",
                "ask_id": ask_id,
                "send_status": "draft_not_sent",
                "send_channel": "manual",
                "decision_owner": row["decision_owner"],
                "subject": hints.get("subject", "请确认 Loop Engineering 资源投入项"),
                "materials_needed": materials,
                "evidence_required": evidence_by_ask.get(ask_id, "owner review evidence"),
                "boundary": row["approval_boundary"],
                "message_text": "\n".join(lines),
            }
        )
    return messages


def build_payload(briefing: dict[str, Any]) -> dict[str, Any]:
    messages = build_messages(briefing)
    return {
        "status": "stakeholder_request_pack_ready",
        "date": date.today().isoformat(),
        "source_briefing_status": briefing.get("status"),
        "meeting_status": briefing.get("meeting_status"),
        "request_count": len(messages),
        "messages": messages,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering Stakeholder 请求包",
        f"date: {payload['date']}",
        "status: stakeholder_request_pack_ready",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering Stakeholder 请求包",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源会议包 | `{payload['source_briefing_status']}` |",
        f"| 会议状态 | `{payload['meeting_status']}` |",
        f"| 请求文本数 | `{payload['request_count']}` |",
        "",
        "## 2. 请求清单",
        "",
        "| message_id | ask_id | owner | subject | send_status |",
        "|---|---|---|---|---|",
    ]
    for msg in payload["messages"]:
        lines.append(
            f"| `{msg['message_id']}` | `{msg['ask_id']}` | {msg['decision_owner']} | {msg['subject']} | `{msg['send_status']}` |"
        )

    lines.extend(["", "## 3. 请求文本", ""])
    for msg in payload["messages"]:
        lines.extend(
            [
                f"### {msg['message_id']} · {msg['subject']}",
                "",
                "```text",
                msg["message_text"],
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## 4. 材料清单",
            "",
            "| ask_id | materials_needed | evidence_required |",
            "|---|---|---|",
        ]
    )
    for msg in payload["messages"]:
        lines.append(
            f"| `{msg['ask_id']}` | {'; '.join(msg['materials_needed'])} | {msg['evidence_required']} |"
        )

    lines.extend(
        [
            "",
            "## 5. 边界",
            "",
            "| 字段 | 值 |",
            "|---|---|",
        ]
    )
    for key, value in payload["boundary"].items():
        lines.append(f"| `{key}` | `{md_bool(value)}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    briefing = load_json(args.briefing_json)
    payload = build_payload(briefing)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
