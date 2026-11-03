#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke-test stakeholder response routing with synthetic replies."""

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


FIXTURE_VALUES = {
    "smoke_window": "2026-07-03 10:00-10:30 Asia/Shanghai",
    "operator": "page-operator-placeholder",
    "question_count": "5",
    "evidence_location": "tmp/pending-owner-replies/provider-smoke-evidence/",
    "development_store_domain": "abi-loop-k-dev.myshopify.com",
    "auth_owner": "shopify-admin-placeholder",
    "readonly_window": "2026-07-03 11:00-11:30 Asia/Shanghai",
    "snapshot_path": "tmp/pending-owner-replies/sanitized_ops_snapshot_v0.2.json",
    "schema_version": "abi_ops_agent_snapshot_v0.2",
    "sanitization_notes": "synthetic fixture only; no customer PII; no raw system export",
    "data_owner": "ops-data-owner-placeholder",
    "source_manifest": "tmp/pending-owner-replies/material_manifest.json",
    "material_owner": "content-owner-placeholder",
    "review_owner": "growth-review-owner-placeholder",
    "source_boundary": "synthetic fixture only; no private account export",
    "loop_c_status": "pending_real_readonly_auth",
    "agent_profile_status": "pending_owner_confirmation",
    "tool_schema_owner": "ucp-owner-placeholder",
    "discovery_window": "pending after Loop C read-only gate",
    "meeting_time": "weekly 30 min placeholder",
    "host_owner": "project-owner-placeholder",
    "evidence_ledger_path": "tmp/pending-owner-replies/owner-review-ledger/",
    "next_loop_assignment_rule": "route by validated material type and gate boundary",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke-test stakeholder response routing.")
    parser.add_argument("--intake-json", type=Path, required=True)
    parser.add_argument("--fixture-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("intake JSON must be an object")
    return data


def synthetic_reply(slot: dict[str, Any]) -> dict[str, Any]:
    required_fields = slot.get("required_response_fields", [])
    values = {field: FIXTURE_VALUES.get(field, f"{field}-placeholder") for field in required_fields}
    return {
        "response_id": slot.get("response_id"),
        "ask_id": slot.get("ask_id"),
        "message_id": slot.get("message_id"),
        "target_loop": slot.get("target_loop"),
        "target_gate": slot.get("target_gate"),
        "fixture_status": "synthetic_only",
        "provided_fields": values,
        "evidence_slot": f"tmp/loop-stakeholder-response-smoke/evidence/{slot.get('response_id')}/",
        "notes": "synthetic route smoke; not owner-provided material",
        "redaction_probe_fields": list(slot.get("forbidden_materials", [])),
    }


def build_fixture(intake: dict[str, Any]) -> dict[str, Any]:
    replies = [synthetic_reply(slot) for slot in intake.get("response_slots", []) if isinstance(slot, dict)]
    return {
        "status": "synthetic_reply_fixture_ready",
        "date": date.today().isoformat(),
        "source_intake_status": intake.get("status"),
        "reply_count": len(replies),
        "replies": replies,
        "boundary": BOUNDARY,
    }


def validate_reply(reply: dict[str, Any], slot: dict[str, Any]) -> dict[str, Any]:
    required = list(slot.get("required_response_fields", []))
    provided = reply.get("provided_fields", {})
    forbidden = set(slot.get("forbidden_materials", []))
    provided_keys = set(provided.keys()) if isinstance(provided, dict) else set()
    missing = [field for field in required if not provided.get(field)]
    forbidden_in_payload = sorted(forbidden.intersection(provided_keys))
    probe_fields = list(reply.get("redaction_probe_fields", []))
    blocked_probes = [field for field in probe_fields if field in forbidden]
    route_ready = not missing and not forbidden_in_payload
    return {
        "response_id": reply.get("response_id"),
        "ask_id": reply.get("ask_id"),
        "target_loop": slot.get("target_loop"),
        "target_gate": slot.get("target_gate"),
        "required_count": len(required),
        "missing_required_fields": missing,
        "forbidden_in_payload": forbidden_in_payload,
        "redaction_probe_count": len(probe_fields),
        "redaction_probe_blocked_count": len(blocked_probes),
        "route_status": "route_ready_fixture_only" if route_ready else "blocked_fixture_review",
        "redaction_probe_status": "blocked_by_redaction_policy" if len(blocked_probes) == len(probe_fields) else "needs_redaction_review",
    }


def build_summary(intake: dict[str, Any], fixture: dict[str, Any]) -> dict[str, Any]:
    slot_by_response = {
        slot.get("response_id"): slot
        for slot in intake.get("response_slots", [])
        if isinstance(slot, dict)
    }
    results = []
    for reply in fixture.get("replies", []):
        slot = slot_by_response.get(reply.get("response_id"), {})
        results.append(validate_reply(reply, slot))
    route_counter = Counter(item["target_loop"] for item in results)
    route_ready_count = sum(1 for item in results if item["route_status"] == "route_ready_fixture_only")
    probe_count = sum(item["redaction_probe_count"] for item in results)
    probe_blocked = sum(item["redaction_probe_blocked_count"] for item in results)
    smoke_passed = route_ready_count == len(results) and probe_count == probe_blocked
    return {
        "status": "fixture_routing_smoke_passed" if smoke_passed else "fixture_routing_review_required",
        "date": date.today().isoformat(),
        "source_intake_status": intake.get("status"),
        "fixture_status": fixture.get("status"),
        "slot_count": len(results),
        "route_ready_count": route_ready_count,
        "redaction_probe_count": probe_count,
        "redaction_probe_blocked_count": probe_blocked,
        "route_summary": [{"target_loop": target, "slot_count": count} for target, count in sorted(route_counter.items())],
        "results": results,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering Stakeholder 回复 Fixture 路由 Smoke",
        f"date: {summary['date']}",
        f"status: {summary['status']}",
        "evidence_level: fixture_dry_run",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering Stakeholder 回复 Fixture 路由 Smoke",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源 intake | `{summary['source_intake_status']}` |",
        f"| fixture 状态 | `{summary['fixture_status']}` |",
        f"| 回复槽位 | `{summary['slot_count']}` |",
        f"| 可路由槽位 | `{summary['route_ready_count']}` |",
        f"| 脱敏探针 | `{summary['redaction_probe_blocked_count']}/{summary['redaction_probe_count']}` |",
        "",
        "## 2. 路由摘要",
        "",
        "| target_loop | slot_count |",
        "|---|---|",
    ]
    for item in summary["route_summary"]:
        lines.append(f"| `{item['target_loop']}` | `{item['slot_count']}` |")

    lines.extend(
        [
            "",
            "## 3. Smoke 结果",
            "",
            "| response_id | ask_id | target_gate | route_status | redaction_probe_status |",
            "|---|---|---|---|---|",
        ]
    )
    for item in summary["results"]:
        lines.append(
            f"| `{item['response_id']}` | `{item['ask_id']}` | {item['target_gate']} | `{item['route_status']}` | `{item['redaction_probe_status']}` |"
        )

    lines.extend(
        [
            "",
            "## 4. 边界",
            "",
            "| 字段 | 值 |",
            "|---|---|",
        ]
    )
    for key, value in summary["boundary"].items():
        lines.append(f"| `{key}` | `{md_bool(value)}` |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    intake = load_json(args.intake_json)
    fixture = build_fixture(intake)
    summary = build_summary(intake, fixture)
    args.fixture_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.fixture_json.write_text(json.dumps(fixture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.out_md.write_text(render_markdown(summary), encoding="utf-8")
    args.out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.fixture_json)
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
