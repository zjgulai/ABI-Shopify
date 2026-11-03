#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render stakeholder response intake slots and routing rules."""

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


ROUTE_RULES: dict[str, dict[str, Any]] = {
    "ask-a-provider-smoke": {
        "material_type": "provider_smoke_window",
        "target_loop": "Loop A",
        "target_gate": "Loop A provider smoke",
        "route_condition": "owner confirms page-manual Key smoke window without sending raw key value",
        "required_response_fields": ["smoke_window", "operator", "question_count", "evidence_location"],
        "acceptance_checklist": [
            "Key 只在页面手动输入,不进入仓库、聊天或服务器环境",
            "确认 3-5 个标准问题和截图/摘要记录人",
            "确认 provider call 证据等级和 no-store 边界",
        ],
        "forbidden_materials": ["raw_api_key", "server_env_key", "full request headers"],
    },
    "ask-c-test-store-auth": {
        "material_type": "test_store_readonly_window",
        "target_loop": "Loop C",
        "target_gate": "Loop C read-only auth",
        "route_condition": "owner confirms development store domain and user-present Shopify CLI auth window",
        "required_response_fields": ["development_store_domain", "auth_owner", "readonly_window", "evidence_location"],
        "acceptance_checklist": [
            "域名必须是 development store 或测试店",
            "CLI 登录由用户现场执行",
            "首轮只做 whoami/基础只读检查",
        ],
        "forbidden_materials": ["shopify_token", "password", "private_key", "production_store_secret"],
    },
    "ask-e-ops-data": {
        "material_type": "sanitized_ops_snapshot",
        "target_loop": "Loop E",
        "target_gate": "Loop E real/sanitized data intake",
        "route_condition": "owner provides sanitized ops snapshot path and data boundary",
        "required_response_fields": ["snapshot_path", "schema_version", "sanitization_notes", "data_owner"],
        "acceptance_checklist": [
            "覆盖 SKU、Listing、广告、库存履约、VOC、合规/授权字段",
            "先跑 validate_ops_snapshot.py",
            "只生成只读巡检和审批包,不执行业务系统动作",
        ],
        "forbidden_materials": ["customer_email", "phone", "address", "order_id", "payment_id", "full_ticket_text"],
    },
    "ask-b-real-material": {
        "material_type": "real_material_queue",
        "target_loop": "Loop B",
        "target_gate": "Loop B real material intake",
        "route_condition": "owner provides source material manifest and manual review owner",
        "required_response_fields": ["source_manifest", "material_owner", "review_owner", "source_boundary"],
        "acceptance_checklist": [
            "原始材料留在受控来源目录或 tmp 证据目录",
            "离线草稿先行,人审后再入正式 KB",
            "注明来源边界、授权状态和不可引用内容",
        ],
        "forbidden_materials": ["unlicensed_private_content", "account_cookie", "private_chat_export"],
    },
    "ask-d-catalog-discovery": {
        "material_type": "catalog_discovery_prerequisites",
        "target_loop": "Loop D",
        "target_gate": "Loop D Catalog read-only discovery",
        "route_condition": "owner confirms Loop C readiness plus agent profile/tool schema status",
        "required_response_fields": ["loop_c_status", "agent_profile_status", "tool_schema_owner", "discovery_window"],
        "acceptance_checklist": [
            "Catalog discovery 必须在 Loop C 只读前置满足后执行",
            "当天复核 tool schema 和只读范围",
            "cart/checkout/payment/order 保持独立 gate",
        ],
        "forbidden_materials": ["client_secret", "bearer_token", "cart_checkout_payment_instruction"],
    },
    "ask-g-governance": {
        "material_type": "owner_review_governance",
        "target_loop": "Loop F/G/H",
        "target_gate": "Owner review cadence active",
        "route_condition": "owner confirms weekly review cadence and evidence ledger location",
        "required_response_fields": ["meeting_time", "host_owner", "evidence_ledger_path", "next_loop_assignment_rule"],
        "acceptance_checklist": [
            "确认每周 30 分钟 owner review",
            "确认输入、授权、证据等级和下一 loop 指派规则",
            "治理确认不替代任何具体系统授权",
        ],
        "forbidden_materials": ["blanket_external_write_approval", "global_secret_store"],
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render stakeholder response intake and routing pack.")
    parser.add_argument("--request-pack-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("request pack JSON must be an object")
    return data


def build_intake_slots(request_pack: dict[str, Any]) -> list[dict[str, Any]]:
    slots = []
    for idx, msg in enumerate(request_pack.get("messages", []), start=1):
        if not isinstance(msg, dict):
            continue
        ask_id = msg.get("ask_id", "")
        rule = ROUTE_RULES.get(ask_id, {})
        fields = rule.get("required_response_fields", [])
        slots.append(
            {
                "response_id": f"stakeholder-response-{idx:02d}",
                "message_id": msg.get("message_id"),
                "ask_id": ask_id,
                "decision_owner": msg.get("decision_owner"),
                "subject": msg.get("subject"),
                "response_status": "awaiting_owner_reply",
                "route_status": "blocked_waiting_reply",
                "material_type": rule.get("material_type", "owner_response"),
                "target_loop": rule.get("target_loop", "manual_triage"),
                "target_gate": rule.get("target_gate", "manual_triage"),
                "route_condition": rule.get("route_condition", "owner reply received and redaction checked"),
                "required_response_fields": fields,
                "acceptance_checklist": rule.get("acceptance_checklist", []),
                "forbidden_materials": rule.get("forbidden_materials", []),
                "redaction_policy": "remove secret/token/password/private key, customer PII, full auth headers, and raw payment identifiers before intake",
                "intake_template": {field: "" for field in fields},
                "evidence_slot": "",
                "notes": "",
            }
        )
    return slots


def route_summary(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts = Counter(slot["target_loop"] for slot in slots)
    return [{"target_loop": target, "slot_count": count} for target, count in sorted(counts.items())]


def build_payload(request_pack: dict[str, Any]) -> dict[str, Any]:
    slots = build_intake_slots(request_pack)
    return {
        "status": "response_intake_template_ready",
        "date": date.today().isoformat(),
        "source_request_pack_status": request_pack.get("status"),
        "request_count": request_pack.get("request_count"),
        "response_slot_count": len(slots),
        "route_summary": route_summary(slots),
        "response_slots": slots,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_template(fields: dict[str, str]) -> str:
    return "\n".join(f"{key}: {value}" for key, value in fields.items())


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering Stakeholder 回复接收与路由包",
        f"date: {payload['date']}",
        "status: response_intake_template_ready",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering Stakeholder 回复接收与路由包",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源请求包 | `{payload['source_request_pack_status']}` |",
        f"| 请求数 | `{payload['request_count']}` |",
        f"| 回复槽位 | `{payload['response_slot_count']}` |",
        "",
        "## 2. 路由摘要",
        "",
        "| target_loop | slot_count |",
        "|---|---|",
    ]
    for item in payload["route_summary"]:
        lines.append(f"| `{item['target_loop']}` | `{item['slot_count']}` |")

    lines.extend(
        [
            "",
            "## 3. Intake 路由表",
            "",
            "| response_id | ask_id | owner | material_type | target_gate | response_status | route_status |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for slot in payload["response_slots"]:
        lines.append(
            f"| `{slot['response_id']}` | `{slot['ask_id']}` | {slot['decision_owner']} | `{slot['material_type']}` | {slot['target_gate']} | `{slot['response_status']}` | `{slot['route_status']}` |"
        )

    lines.extend(["", "## 4. 回复模板", ""])
    for slot in payload["response_slots"]:
        lines.extend(
            [
                f"### {slot['response_id']} · {slot['subject']}",
                "",
                f"- 目标路由: `{slot['target_loop']}` / {slot['target_gate']}",
                f"- 路由条件: {slot['route_condition']}",
                f"- 禁止接收: {', '.join(slot['forbidden_materials'])}",
                "",
                "```yaml",
                render_template(slot["intake_template"]),
                "evidence_slot: ",
                "notes: ",
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## 5. 验收检查",
            "",
            "| response_id | acceptance_checklist |",
            "|---|---|",
        ]
    )
    for slot in payload["response_slots"]:
        lines.append(f"| `{slot['response_id']}` | {'; '.join(slot['acceptance_checklist'])} |")

    lines.extend(
        [
            "",
            "## 6. 边界",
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
    request_pack = load_json(args.request_pack_json)
    payload = build_payload(request_pack)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
