#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render an external input tracker and owner reply ledger from handoff templates."""

from __future__ import annotations

import argparse
import json
from collections import Counter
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
    "secret_capture": False,
    "pii_capture": False,
    "production_side_effect": "none",
}


TRACKER_RULES: dict[str, dict[str, str]] = {
    "Loop A": {
        "owner_group": "业务负责人 / 页面操作者",
        "priority": "P0",
        "expected_input": "页面手动 Key smoke 时间窗、操作者、问题数量、证据位置",
        "privacy_check": "不得提交 raw key;只允许记录页面手动输入和截图/摘要证据",
        "evidence_path_hint": "tmp/loop-a-provider-smoke/",
        "next_gate": "Loop A provider smoke",
    },
    "Loop B": {
        "owner_group": "内容 / 增长负责人",
        "priority": "P1",
        "expected_input": "字幕、帖子正文、截图文字、评论摘要、来源 manifest 和人审 owner",
        "privacy_check": "不得导出私域账号后台或未授权素材;原始材料先进入草稿/人审层",
        "evidence_path_hint": "tmp/loop-b-real-material-intake/",
        "next_gate": "Loop B real material intake",
    },
    "Loop C": {
        "owner_group": "Shopify 管理员 / 工程负责人",
        "priority": "P0",
        "expected_input": "development store 域名、现场 CLI auth 时间窗、只读检查证据位置",
        "privacy_check": "不得提交 token/password/private key;不得触达生产店",
        "evidence_path_hint": "tmp/loop-c-readonly-auth/",
        "next_gate": "Loop C read-only auth",
    },
    "Loop D": {
        "owner_group": "Shopify / UCP 技术 owner",
        "priority": "P1",
        "expected_input": "Loop C 只读证据、agent profile 状态、当天 tool schema 复核记录",
        "privacy_check": "不得提交 credentials;Catalog 只读与 Cart/Checkout/Order/Payment gate 分离",
        "evidence_path_hint": "tmp/loop-d-catalog-discovery/",
        "next_gate": "Loop D Catalog read-only discovery",
    },
    "Loop E": {
        "owner_group": "运营负责人 / 数据负责人",
        "priority": "P0",
        "expected_input": "脱敏经营快照路径、字段说明、脱敏说明、数据 owner 确认",
        "privacy_check": "不得提交客户 PII、支付标识、完整订单或完整客服原文",
        "evidence_path_hint": "tmp/loop-e-real-sanitized-data-intake/",
        "next_gate": "Loop E real/sanitized data intake",
    },
    "Loop F/G/H": {
        "owner_group": "项目 owner",
        "priority": "P0",
        "expected_input": "owner review 会议时间、主持人、证据台账路径、下周 loop 指派规则",
        "privacy_check": "治理确认不能替代具体系统授权或外部动作批准",
        "evidence_path_hint": "tmp/loop-owner-review/",
        "next_gate": "Owner review cadence active",
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render external input tracker from route handoff templates.")
    parser.add_argument("--handoff-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("handoff JSON must be an object")
    return data


def build_ledger_items(handoff_payload: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for handoff in handoff_payload.get("handoffs", []):
        if not isinstance(handoff, dict):
            continue
        target_loop = handoff.get("target_loop")
        rule = TRACKER_RULES.get(target_loop, {})
        item = {
            "ledger_id": f"ledger-{handoff.get('handoff_id')}",
            "handoff_id": handoff.get("handoff_id"),
            "ask_id": handoff.get("ask_id"),
            "response_id": handoff.get("response_id"),
            "target_loop": target_loop,
            "owner_group": rule.get("owner_group", "owner"),
            "priority": rule.get("priority", "P1"),
            "expected_input": rule.get("expected_input", handoff.get("entry_condition")),
            "required_response_fields": handoff.get("required_response_fields", []),
            "evidence_required": handoff.get("evidence_required", []),
            "evidence_path_hint": rule.get("evidence_path_hint", "tmp/loop-external-input-tracker/"),
            "current_status": "awaiting_owner_reply",
            "privacy_check_status": "pending_no_real_input",
            "real_input_received": False,
            "next_gate": rule.get("next_gate", handoff.get("real_gate")),
            "next_allowed_action": "wait_for_owner_reply_then_run_local_precheck",
            "blocked_actions": sorted(set(handoff.get("forbidden_upgrade", []) + [
                "provider_call_without_gate",
                "shopify_access_without_auth",
                "external_write_without_approval",
                "live_send_without_manual_action",
                "secret_or_pii_capture",
            ])),
            "privacy_check": rule.get("privacy_check", "确认不包含 secret、PII 或未授权材料"),
        }
        items.append(item)
    return items


def build_payload(handoff_payload: dict[str, Any]) -> dict[str, Any]:
    ledger_items = build_ledger_items(handoff_payload)
    status_counts = Counter(item["current_status"] for item in ledger_items)
    priority_counts = Counter(item["priority"] for item in ledger_items)
    target_counts = Counter(item["target_loop"] for item in ledger_items)
    return {
        "status": "external_input_tracker_ready",
        "date": date.today().isoformat(),
        "source_handoff_status": handoff_payload.get("status"),
        "source_handoff_count": handoff_payload.get("handoff_count"),
        "ledger_count": len(ledger_items),
        "waiting_owner_reply_count": status_counts.get("awaiting_owner_reply", 0),
        "real_input_count": 0,
        "status_summary": dict(sorted(status_counts.items())),
        "priority_summary": dict(sorted(priority_counts.items())),
        "target_loop_summary": dict(sorted(target_counts.items())),
        "ledger_items": ledger_items,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering 外部输入等待台账",
        f"date: {payload['date']}",
        "status: external_input_tracker_ready",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering 外部输入等待台账",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源交接包状态 | `{payload['source_handoff_status']}` |",
        f"| 来源交接模板数 | `{payload['source_handoff_count']}` |",
        f"| 台账条目数 | `{payload['ledger_count']}` |",
        f"| 等待 owner 回复 | `{payload['waiting_owner_reply_count']}` |",
        f"| 真实输入数 | `{payload['real_input_count']}` |",
        "",
        "## 2. 优先级摘要",
        "",
        "| priority | count |",
        "|---|---|",
    ]
    for priority, count in payload["priority_summary"].items():
        lines.append(f"| `{priority}` | `{count}` |")
    lines.extend(["", "## 3. 目标 Loop 摘要", "", "| target_loop | count |", "|---|---|"])
    for target_loop, count in payload["target_loop_summary"].items():
        lines.append(f"| `{target_loop}` | `{count}` |")
    lines.extend(
        [
            "",
            "## 4. Owner 回复等待台账",
            "",
            "| ledger_id | owner_group | priority | target_loop | current_status | privacy_check_status | next_gate |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for item in payload["ledger_items"]:
        lines.append(
            f"| `{item['ledger_id']}` | {item['owner_group']} | `{item['priority']}` | `{item['target_loop']}` | `{item['current_status']}` | `{item['privacy_check_status']}` | {item['next_gate']} |"
        )
    lines.extend(["", "## 5. 条目明细", ""])
    for item in payload["ledger_items"]:
        lines.extend(
            [
                f"### {item['ledger_id']}",
                "",
                f"- owner: {item['owner_group']}",
                f"- 预期输入: {item['expected_input']}",
                f"- 必填字段: {', '.join(item['required_response_fields'])}",
                f"- 证据要求: {', '.join(item['evidence_required'])}",
                f"- 证据路径建议: `{item['evidence_path_hint']}`",
                f"- 隐私检查: {item['privacy_check']}",
                f"- 下一 gate: {item['next_gate']}",
                f"- 允许动作: `{item['next_allowed_action']}`",
                f"- 禁止动作: {', '.join(item['blocked_actions'])}",
                "",
            ]
        )
    lines.extend(["## 6. 边界", "", "| 字段 | 值 |", "|---|---|"])
    for key, value in payload["boundary"].items():
        lines.append(f"| `{key}` | `{md_bool(value)}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    handoff_payload = load_json(args.handoff_json)
    payload = build_payload(handoff_payload)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
