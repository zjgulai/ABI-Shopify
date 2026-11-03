#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a local Loop Engineering status dashboard for the Shopify KB project."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


LOOPS: list[dict[str, Any]] = [
    {
        "loop_id": "loop-0",
        "title": "Baseline snapshot",
        "status": "local_baseline_complete",
        "evidence_level": "local_validation",
        "completed": "项目上下文、RAG/KG/site、T7 preflight 和总体方案草稿已完成。",
        "waiting_for": "none",
        "next_gate": "作为后续 loop 的状态基线。",
        "plan_markers": ["Loop 0", "shopify-loop-engineering-plan-20260701.md"],
        "progress_markers": ["Loop 0 本地状态快照通过"],
        "evidence_files": ["drafts/analysis/shopify-loop-engineering-plan-20260701.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-a",
        "title": "T5 provider 问答验收",
        "status": "local_preflight_ready_provider_pending",
        "evidence_level": "local_validation",
        "completed": "标准问题集 RAG 召回和 no-key fail-closed 验证已完成。",
        "waiting_for": "用户在页面手动输入 DeepSeek API Key。",
        "next_gate": "执行 3-5 个真实问答 smoke,服务器仍不保存 Key。",
        "plan_markers": ["Loop A local preflight", "Loop A provider smoke"],
        "progress_markers": ["Loop A / T5 provider 问答验收已启动"],
        "evidence_files": ["drafts/analysis/loop-a-provider-smoke-20260701.md"],
        "blocked_by_user_input": True,
    },
    {
        "loop_id": "loop-b",
        "title": "T6 多源真实材料入库",
        "status": "fixture_intake_ready_real_material_pending",
        "evidence_level": "fixture_dry_run",
        "completed": "synthetic fixture 已跑通离线草稿和 index 输出。",
        "waiting_for": "字幕、帖子正文、截图文字、评论摘要或可读转写。",
        "next_gate": "生成待人审草稿,人审后再入正式 KB/RAG/KG/site。",
        "plan_markers": ["Loop B intake readiness dry-run", "Loop B real material intake"],
        "progress_markers": ["Loop B / T6 多源真实材料入库进入 readiness dry-run"],
        "evidence_files": ["drafts/analysis/loop-b-t6-intake-readiness-20260701.md"],
        "blocked_by_user_input": True,
    },
    {
        "loop_id": "loop-c",
        "title": "T7 Shopify 测试店只读与受控写",
        "status": "local_pass_auth_required",
        "evidence_level": "local_validation",
        "completed": "T7 JSON preflight 与授权前置验收包已完成。",
        "waiting_for": "development store 域名和用户现场 shopify auth login。",
        "next_gate": "只读 whoami/基础数据检查,再进入 mutation preview。",
        "plan_markers": ["Loop C local readiness", "Loop C read-only auth"],
        "progress_markers": ["Loop C / T7 Shopify 测试店进入 local readiness"],
        "evidence_files": ["drafts/analysis/loop-c-t7-readiness-20260701.md"],
        "blocked_by_user_input": True,
    },
    {
        "loop_id": "loop-d",
        "title": "UCP/Catalog 接入",
        "status": "blocked_auth_packet_ready",
        "evidence_level": "docs_and_local_validation",
        "completed": "官方文档刷新、canonical KB sync 和 Catalog discovery packet 已完成。",
        "waiting_for": "Loop C 测试店只读授权、agent profile/credentials 状态和当天 tool schema 复核。",
        "next_gate": "Catalog Search/Lookup/Get Product 只读验证。",
        "plan_markers": ["Loop D official docs refresh", "Loop D Catalog discovery packet"],
        "progress_markers": ["Loop D / Catalog discovery packet 完成"],
        "evidence_files": [
            "drafts/analysis/loop-d-official-docs-refresh-20260701.md",
            "drafts/analysis/loop-d-canonical-kb-sync-20260701.md",
            "drafts/analysis/loop-d-catalog-discovery-packet-20260701.md",
        ],
        "blocked_by_user_input": True,
    },
    {
        "loop_id": "loop-e",
        "title": "运营 Agent 巡检",
        "status": "action_approval_packet_ready",
        "evidence_level": "local_validation",
        "completed": "数据接入包、只读巡检报告包和动作审批包均已完成。",
        "waiting_for": "真实或脱敏经营数据、owner 人审和逐条授权。",
        "next_gate": "真实数据 intake -> 只读巡检报告 -> 单条审批 -> 对应 runbook。",
        "plan_markers": ["Loop E action approval packet", "Loop E authorized action execution"],
        "progress_markers": ["Loop E / action approval packet 完成"],
        "evidence_files": [
            "drafts/analysis/loop-e-data-intake-packet-20260701.md",
            "drafts/analysis/loop-e-patrol-report-packet-20260701.md",
            "drafts/analysis/loop-e-action-approval-packet-20260701.md",
        ],
        "blocked_by_user_input": True,
    },
    {
        "loop_id": "loop-f",
        "title": "Loop 总控状态面板",
        "status": "loop_control_dashboard_ready",
        "evidence_level": "local_validation",
        "completed": "A-E 状态、证据等级、等待输入和下一 gate 已集中到 Markdown/JSON 面板。",
        "waiting_for": "none",
        "next_gate": "无新增外部输入时进入 Loop G owner-facing roadmap and resource ask。",
        "plan_markers": ["Loop F · control dashboard"],
        "progress_markers": ["Loop F / control dashboard 完成"],
        "evidence_files": ["drafts/analysis/loop-f-control-dashboard-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-g",
        "title": "资源投入路线图",
        "status": "resource_roadmap_ready",
        "evidence_level": "local_planning",
        "completed": "面向 owner/领导的资源投入、授权边界、业务价值和验收证据已生成。",
        "waiting_for": "none",
        "next_gate": "无新增外部输入时进入 Loop H owner review briefing package。",
        "plan_markers": ["Loop G · owner-facing roadmap and resource ask"],
        "progress_markers": ["Loop G / resource roadmap 完成"],
        "evidence_files": ["drafts/analysis/loop-g-resource-roadmap-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-h",
        "title": "Owner Review 会议包",
        "status": "owner_review_briefing_ready",
        "evidence_level": "local_planning",
        "completed": "30 分钟议程、决策表、会后证据台账和下周 loop 指派已生成。",
        "waiting_for": "none",
        "next_gate": "无新增外部输入时进入 Loop I stakeholder request message pack。",
        "plan_markers": ["Loop H · owner review briefing package"],
        "progress_markers": ["Loop H / owner review briefing 完成"],
        "evidence_files": ["drafts/analysis/loop-h-owner-review-briefing-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-i",
        "title": "Stakeholder 请求包",
        "status": "stakeholder_request_pack_ready",
        "evidence_level": "local_planning",
        "completed": "6 条 owner 请求文本、材料清单、验收证据和手动发送边界已生成。",
        "waiting_for": "none",
        "next_gate": "无新增外部输入时进入 Loop J stakeholder response intake and routing。",
        "plan_markers": ["Loop I · stakeholder request message pack"],
        "progress_markers": ["Loop I / stakeholder request pack 完成"],
        "evidence_files": ["drafts/analysis/loop-i-stakeholder-request-pack-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-j",
        "title": "Stakeholder 回复 intake",
        "status": "response_intake_template_ready",
        "evidence_level": "local_planning",
        "completed": "6 个 owner 回复槽位、字段模板、脱敏检查和路由规则已生成。",
        "waiting_for": "none",
        "next_gate": "无真实 owner 回复时进入 Loop K stakeholder response fixture routing smoke。",
        "plan_markers": ["Loop J · stakeholder response intake and routing"],
        "progress_markers": ["Loop J / stakeholder response intake and routing 完成"],
        "evidence_files": ["drafts/analysis/loop-j-stakeholder-response-intake-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-k",
        "title": "Stakeholder 回复 fixture 路由 smoke",
        "status": "fixture_routing_smoke_passed",
        "evidence_level": "fixture_dry_run",
        "completed": "6 个 synthetic 回复槽位完成字段检查、脱敏探针和 A/B/C/D/E 路由验证。",
        "waiting_for": "none",
        "next_gate": "无真实 owner 回复时进入 Loop L route-specific handoff packet templates。",
        "plan_markers": ["Loop K · stakeholder response fixture routing smoke"],
        "progress_markers": ["Loop K / stakeholder response fixture routing smoke 完成"],
        "evidence_files": ["drafts/analysis/loop-k-stakeholder-response-fixture-routing-smoke-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-l",
        "title": "Route-specific 交接包模板",
        "status": "route_handoff_templates_ready",
        "evidence_level": "local_planning",
        "completed": "A/B/C/D/E 和 owner review cadence 的 6 个交接模板已生成。",
        "waiting_for": "none",
        "next_gate": "无真实 owner 回复时进入 Loop M external input tracker and owner reply ledger。",
        "plan_markers": ["Loop L · route-specific handoff packet templates"],
        "progress_markers": ["Loop L / route-specific handoff packet templates 完成"],
        "evidence_files": ["drafts/analysis/loop-l-route-specific-handoff-templates-20260702.md"],
        "blocked_by_user_input": False,
    },
    {
        "loop_id": "loop-m",
        "title": "外部输入等待台账",
        "status": "external_input_tracker_ready",
        "evidence_level": "local_planning",
        "completed": "A/B/C/D/E 和 owner review cadence 的 6 条 owner 回复等待台账已生成。",
        "waiting_for": "none",
        "next_gate": "无真实 owner 回复时进入 Loop N external input ledger update smoke。",
        "plan_markers": ["Loop M · external input tracker and owner reply ledger"],
        "progress_markers": ["Loop M / external input tracker and owner reply ledger 完成"],
        "evidence_files": ["drafts/analysis/loop-m-external-input-tracker-20260709.md"],
        "blocked_by_user_input": False,
    },
]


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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render Loop Engineering status dashboard.")
    parser.add_argument("--plan", type=Path, default=Path(".kiro/plan/task_plan.md"))
    parser.add_argument("--progress", type=Path, default=Path(".kiro/plan/progress.md"))
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def enrich_loop(loop: dict[str, Any], plan_text: str, progress_text: str) -> dict[str, Any]:
    evidence = [{"path": item, "exists": Path(item).exists()} for item in loop["evidence_files"]]
    plan_markers = [{"marker": item, "present": item in plan_text} for item in loop["plan_markers"]]
    progress_markers = [{"marker": item, "present": item in progress_text} for item in loop["progress_markers"]]
    result = dict(loop)
    result["evidence"] = evidence
    result["plan_markers"] = plan_markers
    result["progress_markers"] = progress_markers
    result["evidence_complete"] = all(item["exists"] for item in evidence)
    result["plan_tracked"] = all(item["present"] for item in plan_markers)
    result["progress_tracked"] = all(item["present"] for item in progress_markers)
    return result


def build_payload(plan_text: str, progress_text: str) -> dict[str, Any]:
    loops = [enrich_loop(loop, plan_text, progress_text) for loop in LOOPS]
    blocked = [loop for loop in loops if loop["blocked_by_user_input"]]
    ready = [loop for loop in loops if loop["evidence_complete"] and loop["plan_tracked"] and loop["progress_tracked"]]
    return {
        "status": "loop_control_dashboard_ready",
        "date": date.today().isoformat(),
        "loop_count": len(loops),
        "ready_count": len(ready),
        "waiting_external_input_count": len(blocked),
        "recommended_next_local_loop": "Loop N: external input ledger update smoke, if no owner replies are available.",
        "loops": loops,
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering 总控状态面板",
        f"date: {payload['date']}",
        "status: loop_control_dashboard_ready",
        "evidence_level: local_validation",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering 总控状态面板",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| Loop 数 | `{payload['loop_count']}` |",
        f"| 证据齐备且已写入计划/进度 | `{payload['ready_count']}` |",
        f"| 等待外部输入 | `{payload['waiting_external_input_count']}` |",
        f"| 推荐下一本地 loop | {payload['recommended_next_local_loop']} |",
        "",
        "## 2. Loop 状态矩阵",
        "",
        "| loop_id | 标题 | 状态 | 证据等级 | 已完成 | 等待输入 | 下一 gate | 证据齐备 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for loop in payload["loops"]:
        lines.append(
            "| {loop_id} | {title} | `{status}` | `{evidence_level}` | {completed} | {waiting_for} | {next_gate} | `{evidence_complete}` |".format(
                loop_id=loop["loop_id"],
                title=loop["title"],
                status=loop["status"],
                evidence_level=loop["evidence_level"],
                completed=loop["completed"],
                waiting_for=loop["waiting_for"],
                next_gate=loop["next_gate"],
                evidence_complete=md_bool(loop["evidence_complete"]),
            )
        )

    lines.extend(
        [
            "",
            "## 3. 外部输入队列",
            "",
            "| Loop | 需要用户/外部输入 | 收到后进入 |",
            "|---|---|---|",
        ]
    )
    for loop in payload["loops"]:
        if loop["blocked_by_user_input"]:
            lines.append(f"| {loop['loop_id']} | {loop['waiting_for']} | {loop['next_gate']} |")

    lines.extend(
        [
            "",
            "## 4. 边界",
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
            "## 5. 证据文件",
            "",
            "| Loop | 文件 | 存在 |",
            "|---|---|---|",
        ]
    )
    for loop in payload["loops"]:
        for item in loop["evidence"]:
            lines.append(f"| {loop['loop_id']} | `{item['path']}` | `{md_bool(item['exists'])}` |")

    lines.extend(
        [
            "",
            "## 6. 记忆/反馈",
            "",
            "- 当前项目已经完成所有无需外部输入的准备层 loop。",
            "- 后续真实推进必须按输入类型路由,不能把本地验证升级为外部系统能力。",
            "- 每轮继续前先读 `.kiro/plan/task_plan.md` 和 `.kiro/plan/progress.md`,再按本面板判断下一动作。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    plan_text = read_text(args.plan)
    progress_text = read_text(args.progress)
    payload = build_payload(plan_text, progress_text)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
