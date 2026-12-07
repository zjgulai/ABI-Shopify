#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render route-specific handoff packet templates from intake and smoke artifacts."""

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


HANDOFF_RULES: dict[str, dict[str, Any]] = {
    "Loop A": {
        "handoff_id": "handoff-loop-a-provider-smoke",
        "title": "Loop A Provider Smoke 交接包",
        "real_gate": "Loop A provider smoke",
        "entry_condition": "owner provides page-manual Key smoke window without raw key value",
        "local_precheck": [
            "确认标准问题集仍可召回 KB 来源",
            "确认 Key 仅在页面手动输入",
            "确认证据保存位置和记录人",
        ],
        "evidence_required": ["question_list", "answer_screenshot_or_summary", "source_citation", "provider_call_boundary"],
        "handoff_command": "manual browser smoke after owner-provided page Key window",
        "forbidden_upgrade": ["server_key_storage", "raw_key_capture", "Shopify access"],
    },
    "Loop B": {
        "handoff_id": "handoff-loop-b-real-material-intake",
        "title": "Loop B Real Material Intake 交接包",
        "real_gate": "Loop B real material intake",
        "entry_condition": "owner provides source manifest plus manual review owner",
        "local_precheck": [
            "确认来源边界和授权状态",
            "先生成离线草稿",
            "人审后再进入正式 KB/RAG/KG/site",
        ],
        "evidence_required": ["source_manifest", "raw_material_path", "draft_markdown", "manual_review_record"],
        "handoff_command": "python3 kb/tools/t6_multisource_intake.py <source_jsonl> --out <draft_dir> --index",
        "forbidden_upgrade": ["unreviewed_formal_kb_write", "external_scrape_bypass", "private_account_export"],
    },
    "Loop C": {
        "handoff_id": "handoff-loop-c-readonly-auth",
        "title": "Loop C Test Store Read-only Auth 交接包",
        "real_gate": "Loop C read-only auth",
        "entry_condition": "owner provides development store domain and user-present CLI auth window",
        "local_precheck": [
            "先运行 T7 preflight",
            "用户现场执行 Shopify CLI auth",
            "首轮只记录 whoami/基础只读摘要",
        ],
        "evidence_required": ["preflight_summary", "whoami_summary", "read_only_query_summary", "target_store_confirmation"],
        "handoff_command": "python3 kb/tools/t7_test_store_preflight.py --store-domain <development-store.myshopify.com> --json",
        "forbidden_upgrade": ["production_store_access", "mutation_without_preview", "token_capture"],
    },
    "Loop D": {
        "handoff_id": "handoff-loop-d-catalog-discovery",
        "title": "Loop D Catalog Discovery 交接包",
        "real_gate": "Loop D Catalog read-only discovery",
        "entry_condition": "Loop C read-only gate plus agent profile/tool schema status are confirmed",
        "local_precheck": [
            "确认 Loop C 只读前置满足",
            "当天复核 tool schema 和只读范围",
            "拆分 Catalog、Cart、Checkout、Order、Payment/AP2 gate",
        ],
        "evidence_required": ["loop_c_readonly_evidence", "agent_profile_status", "tool_schema_review", "catalog_discovery_summary"],
        "handoff_command": "manual Catalog read-only discovery after owner confirms prerequisites",
        "forbidden_upgrade": ["cart_creation", "checkout_creation", "payment_or_order_action", "credential_capture"],
    },
    "Loop E": {
        "handoff_id": "handoff-loop-e-ops-data-intake",
        "title": "Loop E Ops Data Intake 交接包",
        "real_gate": "Loop E real/sanitized data intake",
        "entry_condition": "owner provides sanitized ops snapshot path and data boundary",
        "local_precheck": [
            "确认 schema_version 为 abi_ops_agent_snapshot_v0.2 或后续明确版本",
            "先跑 validate_ops_snapshot.py",
            "通过后只生成只读巡检报告和动作审批包",
        ],
        "evidence_required": ["ops_snapshot_path", "validation_summary", "sanitization_notes", "data_owner_confirmation"],
        "handoff_command": "python3 kb/tools/validate_ops_snapshot.py <ops_snapshot.json> --out <validation_summary.json>",
        "forbidden_upgrade": ["customer_pii", "business_system_write", "budget_or_inventory_change", "customer_outreach"],
    },
    "Loop F/G/H": {
        "handoff_id": "handoff-governance-cadence",
        "title": "Owner Review Cadence 交接包",
        "real_gate": "Owner review cadence active",
        "entry_condition": "owner confirms meeting cadence, host, evidence ledger, and assignment rule",
        "local_precheck": [
            "确认每周 30 分钟 owner review",
            "确认下周 loop 指派规则",
            "治理确认不替代具体系统授权",
        ],
        "evidence_required": ["meeting_time", "host_owner", "evidence_ledger_path", "next_loop_assignment_rule"],
        "handoff_command": "manual owner review scheduling and ledger update",
        "forbidden_upgrade": ["blanket_external_write_approval", "global_secret_store", "implicit_provider_or_shopify_auth"],
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render route-specific handoff packet templates.")
    parser.add_argument("--intake-json", type=Path, required=True)
    parser.add_argument("--smoke-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("input JSON must be an object")
    return data


def build_handoffs(intake: dict[str, Any], smoke: dict[str, Any]) -> list[dict[str, Any]]:
    slots = {
        slot.get("response_id"): slot
        for slot in intake.get("response_slots", [])
        if isinstance(slot, dict)
    }
    handoffs = []
    for result in smoke.get("results", []):
        if not isinstance(result, dict):
            continue
        slot = slots.get(result.get("response_id"), {})
        target_loop = result.get("target_loop")
        rule = HANDOFF_RULES.get(target_loop, {})
        required_fields = slot.get("required_response_fields", [])
        handoff = {
            "handoff_id": rule.get("handoff_id", f"handoff-{target_loop}".lower().replace(" ", "-")),
            "response_id": result.get("response_id"),
            "ask_id": result.get("ask_id"),
            "title": rule.get("title", "Manual Handoff Template"),
            "target_loop": target_loop,
            "real_gate": rule.get("real_gate", result.get("target_gate")),
            "material_type": slot.get("material_type"),
            "source_response_status": slot.get("response_status"),
            "fixture_route_status": result.get("route_status"),
            "handoff_status": "handoff_template_ready_real_input_pending",
            "entry_condition": rule.get("entry_condition", "owner reply received and redaction checked"),
            "required_response_fields": required_fields,
            "local_precheck": rule.get("local_precheck", []),
            "evidence_required": rule.get("evidence_required", []),
            "handoff_command": rule.get("handoff_command", "manual triage"),
            "forbidden_upgrade": rule.get("forbidden_upgrade", []),
            "boundary": BOUNDARY,
        }
        handoffs.append(handoff)
    return handoffs


def build_payload(intake: dict[str, Any], smoke: dict[str, Any]) -> dict[str, Any]:
    handoffs = build_handoffs(intake, smoke)
    counts = Counter(item["target_loop"] for item in handoffs)
    return {
        "status": "route_handoff_templates_ready",
        "date": date.today().isoformat(),
        "source_intake_status": intake.get("status"),
        "source_smoke_status": smoke.get("status"),
        "handoff_count": len(handoffs),
        "real_input_count": 0,
        "handoff_summary": [{"target_loop": target, "handoff_count": count} for target, count in sorted(counts.items())],
        "handoffs": handoffs,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering Route-specific 交接包模板",
        f"date: {payload['date']}",
        "status: route_handoff_templates_ready",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering Route-specific 交接包模板",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源 intake | `{payload['source_intake_status']}` |",
        f"| 来源 smoke | `{payload['source_smoke_status']}` |",
        f"| 交接模板数 | `{payload['handoff_count']}` |",
        f"| 真实输入数 | `{payload['real_input_count']}` |",
        "",
        "## 2. 模板摘要",
        "",
        "| target_loop | handoff_count |",
        "|---|---|",
    ]
    for item in payload["handoff_summary"]:
        lines.append(f"| `{item['target_loop']}` | `{item['handoff_count']}` |")

    lines.extend(
        [
            "",
            "## 3. 交接矩阵",
            "",
            "| handoff_id | ask_id | target_loop | real_gate | status |",
            "|---|---|---|---|---|",
        ]
    )
    for item in payload["handoffs"]:
        lines.append(
            f"| `{item['handoff_id']}` | `{item['ask_id']}` | `{item['target_loop']}` | {item['real_gate']} | `{item['handoff_status']}` |"
        )

    lines.extend(["", "## 4. 交接模板", ""])
    for item in payload["handoffs"]:
        lines.extend(
            [
                f"### {item['title']}",
                "",
                f"- 入口条件: {item['entry_condition']}",
                f"- 必填字段: {', '.join(item['required_response_fields'])}",
                f"- 本地预检查: {'; '.join(item['local_precheck'])}",
                f"- 证据要求: {'; '.join(item['evidence_required'])}",
                f"- 建议命令: `{item['handoff_command']}`",
                f"- 禁止升级: {', '.join(item['forbidden_upgrade'])}",
                "",
            ]
        )

    lines.extend(
        [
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
    intake = load_json(args.intake_json)
    smoke = load_json(args.smoke_json)
    payload = build_payload(intake, smoke)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
