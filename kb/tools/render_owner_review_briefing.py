#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a 30-minute owner review briefing package from loop roadmap artifacts."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


AGENDA = [
    {"timebox": "0-5 min", "topic": "确认当前 loop 状态", "output": "确认哪些准备层已完成,哪些等待输入。"},
    {"timebox": "5-12 min", "topic": "P0 资源决策", "output": "DeepSeek Key、测试店授权、脱敏数据、owner review 是否批准。"},
    {"timebox": "12-20 min", "topic": "P1 队列排序", "output": "真实材料入库和 Catalog discovery 前置确认的优先级。"},
    {"timebox": "20-25 min", "topic": "证据台账", "output": "明确每个批准项需要留下的证据和边界。"},
    {"timebox": "25-30 min", "topic": "下周 loop 指派", "output": "确认 owner、下一 gate 和完成口径。"},
]


BOUNDARY = {
    "provider_call": False,
    "shopify_access": False,
    "ad_platform_access": False,
    "ga4_gsc_access": False,
    "wms_3pl_access": False,
    "customer_system_access": False,
    "external_write": False,
    "production_side_effect": "none",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render owner review briefing package.")
    parser.add_argument("--roadmap-json", type=Path, required=True)
    parser.add_argument("--dashboard-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("input JSON must be an object")
    return data


def decision_rows(roadmap: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for ask in roadmap.get("asks", []):
        if not isinstance(ask, dict):
            continue
        route_to = ask.get("loop_next_gate", "next loop gate")
        if ask.get("ask_id") == "ask-g-governance":
            route_to = "owner review cadence active + next loop assigned"
        rows.append(
            {
                "ask_id": ask["ask_id"],
                "priority": ask["priority"],
                "decision_owner": ask["decision_owner"],
                "requested_decision": ask["resource_needed"],
                "business_value": ask["business_value"],
                "approval_boundary": ask["approval_boundary"],
                "decision_status": "pending_owner_review",
                "route_to": route_to,
            }
        )
    return rows


def evidence_ledger(decisions: list[dict[str, Any]], roadmap: dict[str, Any]) -> list[dict[str, Any]]:
    ask_evidence = {
        ask["ask_id"]: ask["evidence_required"]
        for ask in roadmap.get("asks", [])
        if isinstance(ask, dict) and "ask_id" in ask
    }
    return [
        {
            "record_id": f"owner-review-evidence-{idx:02d}",
            "ask_id": row["ask_id"],
            "evidence_required": ask_evidence.get(row["ask_id"], "owner review evidence"),
            "status": "pending",
            "privacy_check": "no secret, no customer PII, no full token/cookie/header",
        }
        for idx, row in enumerate(decisions, start=1)
    ]


def assignments(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "assignment_id": f"next-week-{idx:02d}",
            "owner": row["decision_owner"],
            "loop_or_gate": row["route_to"],
            "task": row["requested_decision"],
            "due": "next_owner_review",
            "status": "pending_owner_confirmation",
        }
        for idx, row in enumerate(decisions, start=1)
    ]


def build_payload(roadmap: dict[str, Any], dashboard: dict[str, Any]) -> dict[str, Any]:
    decisions = decision_rows(roadmap)
    return {
        "status": "owner_review_briefing_ready",
        "date": date.today().isoformat(),
        "meeting_status": "pending_owner_review",
        "source_roadmap_status": roadmap.get("status"),
        "source_dashboard_status": dashboard.get("status"),
        "loop_count": dashboard.get("loop_count"),
        "waiting_external_input_count": dashboard.get("waiting_external_input_count"),
        "agenda": AGENDA,
        "decision_rows": decisions,
        "evidence_ledger": evidence_ledger(decisions, roadmap),
        "next_week_assignments": assignments(decisions),
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering Owner Review 会议包",
        f"date: {payload['date']}",
        "status: owner_review_briefing_ready",
        "meeting_status: pending_owner_review",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering Owner Review 会议包",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源路线图 | `{payload['source_roadmap_status']}` |",
        f"| 来源总控面板 | `{payload['source_dashboard_status']}` |",
        f"| 总 loop 数 | `{payload['loop_count']}` |",
        f"| 等待外部输入 | `{payload['waiting_external_input_count']}` |",
        f"| 会议状态 | `{payload['meeting_status']}` |",
        "",
        "## 2. 30 分钟议程",
        "",
        "| 时间 | 主题 | 产出 |",
        "|---|---|---|",
    ]
    for item in payload["agenda"]:
        lines.append(f"| {item['timebox']} | {item['topic']} | {item['output']} |")

    lines.extend(
        [
            "",
            "## 3. 决策表",
            "",
            "| 优先级 | ask_id | 决策 owner | 请求决策 | 业务价值 | 边界 | 状态 |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for row in payload["decision_rows"]:
        lines.append(
            f"| {row['priority']} | `{row['ask_id']}` | {row['decision_owner']} | {row['requested_decision']} | {row['business_value']} | {row['approval_boundary']} | `{row['decision_status']}` |"
        )

    lines.extend(
        [
            "",
            "## 4. 会后证据台账",
            "",
            "| record_id | ask_id | 需要证据 | 隐私检查 | 状态 |",
            "|---|---|---|---|---|",
        ]
    )
    for item in payload["evidence_ledger"]:
        lines.append(
            f"| `{item['record_id']}` | `{item['ask_id']}` | {item['evidence_required']} | {item['privacy_check']} | `{item['status']}` |"
        )

    lines.extend(
        [
            "",
            "## 5. 下周 loop 指派",
            "",
            "| assignment_id | owner | loop/gate | task | due | status |",
            "|---|---|---|---|---|---|",
        ]
    )
    for item in payload["next_week_assignments"]:
        lines.append(
            f"| `{item['assignment_id']}` | {item['owner']} | {item['loop_or_gate']} | {item['task']} | `{item['due']}` | `{item['status']}` |"
        )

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

    lines.extend(
        [
            "",
            "## 7. 会议结论填写区",
            "",
            "- 已批准事项:",
            "- 待补充材料:",
            "- 下周优先 loop:",
            "- 边界确认:",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    roadmap = load_json(args.roadmap_json)
    dashboard = load_json(args.dashboard_json)
    payload = build_payload(roadmap, dashboard)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
