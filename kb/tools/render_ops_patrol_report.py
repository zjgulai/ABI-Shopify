#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a read-only operating-agent patrol report from local JSON artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "synthetic_intake_passed",
    "synthetic_intake_ready_with_warnings",
    "sanitized_intake_passed",
    "sanitized_intake_ready_with_warnings",
}

TASK_LABELS = {
    "ad_roi_review": "广告 ROI 诊断",
    "activity_stock_guard": "活动库存水位",
    "listing_localization_review": "Listing 本地化",
    "voc_service_risk_review": "VOC / 客服风险",
    "compliance_claim_asset_review": "合规 / 素材授权",
}

OWNER_HINTS = {
    "ad_roi_review": "投放负责人",
    "activity_stock_guard": "供应链 / 履约负责人",
    "listing_localization_review": "Listing / 内容负责人",
    "voc_service_risk_review": "客服 / VOC 负责人",
    "compliance_claim_asset_review": "合规 / 品牌负责人",
}

VALUE_HINTS = {
    "ad_roi_review": "减少低效花费,保护预算利用率",
    "activity_stock_guard": "降低活动断货、超卖和客服压力",
    "listing_localization_review": "提升 PDP 承接和本地化转化",
    "voc_service_risk_review": "降低重复客诉和公开口碑风险",
    "compliance_claim_asset_review": "降低宣称、素材授权和平台审核风险",
}

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render a Markdown read-only patrol report from an ops snapshot and validation summary."
    )
    parser.add_argument("--snapshot", type=Path, required=True, help="Path to ops snapshot JSON.")
    parser.add_argument(
        "--summary",
        type=Path,
        required=True,
        help="Path to validate_ops_snapshot.py summary JSON.",
    )
    parser.add_argument("--out", type=Path, required=True, help="Markdown report output path.")
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def md_escape(value: Any) -> str:
    text = (
        json.dumps(value, ensure_ascii=False)
        if isinstance(value, (dict, list, bool, int, float)) or value is None
        else str(value)
    )
    return text.replace("|", "\\|").replace("\n", " ")


def task_sort_key(task: dict[str, Any]) -> tuple[int, str, str]:
    return (
        SEVERITY_ORDER.get(str(task.get("severity", "low")), 3),
        str(task.get("sku", "")),
        str(task.get("task_type", "")),
    )


def render_task_table(tasks: list[dict[str, Any]]) -> list[str]:
    if not tasks:
        return ["| 类型 | SKU | 严重度 | 证据摘要 | Owner | 允许输出 |", "|---|---|---|---|---|---|"]
    lines = [
        "| 类型 | SKU | 严重度 | 证据摘要 | Owner | 允许输出 |",
        "|---|---|---|---|---|---|",
    ]
    for task in sorted(tasks, key=task_sort_key):
        task_type = str(task.get("task_type", "unknown"))
        evidence = md_escape(task.get("evidence", {}))
        lines.append(
            "| {label} | {sku} | {severity} | `{evidence}` | {owner} | `{allowed}` |".format(
                label=TASK_LABELS.get(task_type, task_type),
                sku=md_escape(task.get("sku", "")),
                severity=md_escape(task.get("severity", "")),
                evidence=evidence,
                owner=OWNER_HINTS.get(task_type, "待分配"),
                allowed=md_escape(task.get("allowed_action", "review_only")),
            )
        )
    return lines


def render_action_backlog(tasks: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| 待人审包 | Owner | 预期价值 | 审批边界 |",
        "|---|---|---|---|",
    ]
    counts = Counter(str(task.get("task_type", "unknown")) for task in tasks)
    for task_type, count in sorted(counts.items()):
        lines.append(
            "| {label} x{count} | {owner} | {value} | 只能形成建议;执行需单独审批 |".format(
                label=TASK_LABELS.get(task_type, task_type),
                count=count,
                owner=OWNER_HINTS.get(task_type, "待分配"),
                value=VALUE_HINTS.get(task_type, "待评估"),
            )
        )
    return lines


def render_report(snapshot: dict[str, Any], summary: dict[str, Any]) -> str:
    status = str(summary.get("status", ""))
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"summary status is not renderable: {status}")
    tasks = summary.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("summary.tasks must be a list")

    boundary = summary.get("boundary", {})
    counts = summary.get("task_counts_by_type", {})
    time_window = snapshot.get("time_window", {})
    market = snapshot.get("market", "")
    currency = snapshot.get("currency", "")

    lines = [
        "---",
        'title: "运营 Agent 只读巡检报告草稿"',
        f"date: {date.today().isoformat()}",
        "status: readonly_patrol_report_draft",
        f"evidence_level: {summary.get('evidence_level', snapshot.get('evidence_level', 'unknown'))}",
        "---",
        "",
        "# 运营 Agent 只读巡检报告草稿",
        "",
        "> 本报告由本地脚本根据脱敏/合成快照生成,仅用于异常识别、证据归档和待人审动作拆分。",
        "",
        "## 1. 执行摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| Intake 状态 | `{status}` |",
        f"| Schema | `{summary.get('schema_version', snapshot.get('schema_version', 'unknown'))}` |",
        f"| 时间窗 | `{time_window.get('start', '')} -> {time_window.get('end', '')}` |",
        f"| 市场 / 币种 | `{market} / {currency}` |",
        f"| SKU 数 | `{summary.get('product_count', 0)}` |",
        f"| 候选任务数 | `{summary.get('task_count', 0)}` |",
        "",
        "## 2. 任务分布",
        "",
        "| 类型 | 数量 |",
        "|---|---:|",
    ]
    for task_type, count in sorted(counts.items()):
        lines.append(f"| {TASK_LABELS.get(task_type, task_type)} | {count} |")
    if not counts:
        lines.append("| 无 | 0 |")

    lines.extend(
        [
            "",
            "## 3. 边界",
            "",
            "| 字段 | 值 |",
            "|---|---|",
        ]
    )
    for key in [
        "synthetic",
        "real_customer_data",
        "provider_call",
        "shopify_access",
        "ad_platform_access",
        "fulfillment_system_access",
        "external_write_allowed",
        "customer_pii_included",
        "production_side_effect",
    ]:
        lines.append(f"| `{key}` | `{md_escape(boundary.get(key))}` |")

    lines.extend(
        [
            "",
            "## 4. 候选任务",
            "",
            *render_task_table(tasks),
            "",
            "## 5. 待人审包",
            "",
            *render_action_backlog(tasks),
            "",
            "## 6. 禁止升级",
            "",
            "- 本报告不调整广告预算、否词、受众或素材上线。",
            "- 本报告不写 Shopify 商品、价格、库存、页面、折扣、订单或客户数据。",
            "- 本报告不触发退款、赔付、客服承诺、EDM、短信、社媒或履约动作。",
            "- 本报告不代表真实经营优化已完成;任何动作都需要进入 action approval packet。",
            "",
            "## 7. 下一步",
            "",
            "1. 业务 owner 逐条确认候选任务是否成立。",
            "2. 对成立项补充收益估算、风险等级、执行窗口和审批文本。",
            "3. 进入 action approval packet,再讨论外部系统动作。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    snapshot = load_json(args.snapshot)
    summary = load_json(args.summary)
    report = render_report(snapshot, summary)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"render issue: {exc}", file=sys.stderr)
        raise SystemExit(1)
