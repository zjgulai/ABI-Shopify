#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render draft action approval packets from local operating-agent tasks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "synthetic_intake_passed",
    "synthetic_intake_ready_with_warnings",
    "sanitized_intake_passed",
    "sanitized_intake_ready_with_warnings",
}

ACTION_BOUNDARY = {
    "external_write_allowed": False,
    "budget_change_allowed": False,
    "shopify_write_allowed": False,
    "customer_outreach_allowed": False,
    "fulfillment_action_allowed": False,
    "provider_call_allowed": False,
    "requires_separate_execution_approval": True,
}

TASK_META = {
    "ad_roi_review": {
        "label": "广告 ROI 诊断",
        "owner": "投放负责人",
        "action_type": "ad_diagnosis_review",
        "target_hint": "campaign",
        "proposed_action": "复核低 ROAS campaign 的流量意图、落地页承接、库存和素材表现;形成预算/否词/素材建议草案。",
        "risk": "预算误调、样本量不足、库存或页面问题被误判为投放问题。",
        "rollback": "审批通过前保持广告后台不变;若后续执行,回滚到执行前 budget/bid/negative keyword/creative 状态。",
        "post_check": ["ROAS", "spend", "CTR", "CVR", "orders", "inventory_days_cover"],
    },
    "activity_stock_guard": {
        "label": "活动库存水位",
        "owner": "供应链 / 履约负责人",
        "action_type": "stock_guard_review",
        "target_hint": "stock_lane",
        "proposed_action": "复核活动/投放前库存水位、预留库存、安全库存和客服峰值预案;形成补货或限量建议草案。",
        "risk": "断货、超卖、仓库拒单、客服高峰和活动承诺失真。",
        "rollback": "审批通过前保持库存和活动配置不变;若后续执行,按执行前库存口径和活动限额恢复。",
        "post_check": ["available_units", "reserved_promo_units", "days_cover", "late_orders", "support_load"],
    },
    "listing_localization_review": {
        "label": "Listing 本地化",
        "owner": "Listing / 内容负责人",
        "action_type": "listing_content_review",
        "target_hint": "pdp_or_locale",
        "proposed_action": "复核 PDP 完整率、FAQ 缺口、本地化素材和页面承接;形成内容补齐 brief。",
        "risk": "本地化误译、卖点承接不足、FAQ 缺失导致转化和客服压力。",
        "rollback": "审批通过前不改页面;若后续执行,保留改前文案、素材和 FAQ 版本。",
        "post_check": ["pdp_completion", "faq_missing_count", "localized_assets_ready", "CVR", "support_questions"],
    },
    "voc_service_risk_review": {
        "label": "VOC / 客服风险",
        "owner": "客服 / VOC 负责人",
        "action_type": "voc_risk_review",
        "target_hint": "sku_or_issue",
        "proposed_action": "复核负面 VOC、urgent 主题和客服升级路径;形成风险台账和 FAQ/履约/产品反馈草案。",
        "risk": "误判客户问题、越权承诺退款赔付、公开口碑扩散。",
        "rollback": "审批通过前不触达客户;若后续执行,保留原客服话术和升级记录。",
        "post_check": ["negative_rate", "urgent_count", "resolved_count", "faq_update_status"],
    },
    "compliance_claim_asset_review": {
        "label": "合规 / 素材授权",
        "owner": "合规 / 品牌负责人",
        "action_type": "compliance_asset_review",
        "target_hint": "claim_or_asset",
        "proposed_action": "复核宣称、风险词和素材授权覆盖;形成合规人审包和素材替换建议草案。",
        "risk": "平台审核、侵权、功效宣称、素材授权范围不清。",
        "rollback": "审批通过前不发布或替换素材;若后续执行,保留改前素材、授权记录和页面版本。",
        "post_check": ["claim_review_status", "asset_auth_coverage", "risk_terms", "approval_record"],
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render draft action approval packets from validation summary tasks."
    )
    parser.add_argument("--snapshot", type=Path, required=True, help="Path to ops snapshot JSON.")
    parser.add_argument("--summary", type=Path, required=True, help="Path to validation summary JSON.")
    parser.add_argument("--out-md", type=Path, required=True, help="Markdown packet output path.")
    parser.add_argument("--out-json", type=Path, help="Optional machine-readable packet JSON path.")
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-")
    return cleaned[:64] or "item"


def md_escape(value: Any) -> str:
    text = (
        json.dumps(value, ensure_ascii=False)
        if isinstance(value, (dict, list, bool, int, float)) or value is None
        else str(value)
    )
    return text.replace("|", "\\|").replace("\n", " ")


def build_packet(task: dict[str, Any], idx: int, summary: dict[str, Any]) -> dict[str, Any]:
    task_type = str(task.get("task_type", "unknown"))
    meta = TASK_META.get(task_type, {})
    sku = str(task.get("sku", "unknown"))
    packet_id = f"ops-approval-{idx:02d}-{slug(task_type)}-{slug(sku)}"
    owner = meta.get("owner", "待分配")
    evidence = task.get("evidence", {})
    target = {
        "sku": sku,
        "target_type": meta.get("target_hint", "business_object"),
        "task_type": task_type,
    }
    if isinstance(evidence, dict):
        if "campaign_id" in evidence:
            target["campaign_id"] = evidence["campaign_id"]
        if "platform" in evidence:
            target["platform"] = evidence["platform"]
        if "top_issues" in evidence:
            target["issue_tags"] = evidence["top_issues"]

    approval_text = (
        "同意 {owner} 仅基于本地只读巡检证据,为 {sku} 的 {label} 生成"
        "下一步执行方案;本审批包当前不授权任何外部系统写入。"
    ).format(owner=owner, sku=sku, label=meta.get("label", task_type))

    return {
        "packet_id": packet_id,
        "status": "draft_manual_review_required",
        "approved": False,
        "execution_status": "blocked_manual_approval",
        "task_type": task_type,
        "label": meta.get("label", task_type),
        "owner": owner,
        "severity": task.get("severity", "unknown"),
        "target": target,
        "evidence": evidence,
        "source_status": summary.get("status"),
        "proposed_action": meta.get("proposed_action", "复核证据并形成下一步建议草案。"),
        "expected_value": expected_value(task_type),
        "risk": meta.get("risk", "待评估"),
        "rollback": meta.get("rollback", "审批通过前不执行外部动作。"),
        "approval_text_template": approval_text,
        "post_check_fields": meta.get("post_check", []),
        "boundary": dict(ACTION_BOUNDARY),
    }


def expected_value(task_type: str) -> str:
    values = {
        "ad_roi_review": "保护预算利用率,减少低效花费。",
        "activity_stock_guard": "降低活动断货、超卖和客服峰值风险。",
        "listing_localization_review": "提升 PDP 承接和本地化转化。",
        "voc_service_risk_review": "降低重复客诉和公开口碑风险。",
        "compliance_claim_asset_review": "降低平台审核、宣称和素材授权风险。",
    }
    return values.get(task_type, "待评估")


def build_packets(summary: dict[str, Any]) -> list[dict[str, Any]]:
    status = str(summary.get("status", ""))
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"summary status is not renderable: {status}")
    tasks = summary.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("summary.tasks must be a list")
    return [build_packet(task, idx + 1, summary) for idx, task in enumerate(tasks) if isinstance(task, dict)]


def render_markdown(snapshot: dict[str, Any], summary: dict[str, Any], packets: list[dict[str, Any]]) -> str:
    time_window = snapshot.get("time_window", {})
    boundary = summary.get("boundary", {})
    lines = [
        "---",
        'title: "运营 Agent 动作审批包草稿"',
        f"date: {date.today().isoformat()}",
        "status: action_approval_packet_draft",
        f"evidence_level: {summary.get('evidence_level', snapshot.get('evidence_level', 'unknown'))}",
        "---",
        "",
        "# 运营 Agent 动作审批包草稿",
        "",
        "> 本文件只把只读巡检候选任务拆成逐条审批包。所有 packet 默认 `approved=false`, `execution_status=blocked_manual_approval`。",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| Intake 状态 | `{summary.get('status')}` |",
        f"| 时间窗 | `{time_window.get('start', '')} -> {time_window.get('end', '')}` |",
        f"| SKU 数 | `{summary.get('product_count', 0)}` |",
        f"| 审批包数 | `{len(packets)}` |",
        "",
        "## 2. 边界",
        "",
        "| 字段 | 值 |",
        "|---|---|",
    ]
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
            "## 3. 审批包清单",
            "",
            "| packet_id | 类型 | Owner | 目标 | 严重度 | 状态 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for packet in packets:
        lines.append(
            "| {packet_id} | {label} | {owner} | `{target}` | {severity} | `{status}` |".format(
                packet_id=packet["packet_id"],
                label=packet["label"],
                owner=packet["owner"],
                target=md_escape(packet["target"]),
                severity=packet["severity"],
                status=packet["status"],
            )
        )

    lines.extend(["", "## 4. 逐条审批包", ""])
    for packet in packets:
        lines.extend(
            [
                f"### {packet['packet_id']}",
                "",
                "| 字段 | 内容 |",
                "|---|---|",
                f"| 类型 | {packet['label']} |",
                f"| Owner | {packet['owner']} |",
                f"| 目标 | `{md_escape(packet['target'])}` |",
                f"| 证据 | `{md_escape(packet['evidence'])}` |",
                f"| 建议动作 | {packet['proposed_action']} |",
                f"| 预期价值 | {packet['expected_value']} |",
                f"| 风险 | {packet['risk']} |",
                f"| 回滚 | {packet['rollback']} |",
                f"| 审批文本 | `{packet['approval_text_template']}` |",
                f"| 执行后复查 | `{md_escape(packet['post_check_fields'])}` |",
                f"| approved | `{md_escape(packet['approved'])}` |",
                f"| execution_status | `{packet['execution_status']}` |",
                "",
            ]
        )

    lines.extend(
        [
            "## 5. 禁止升级",
            "",
            "- 本审批包草稿不授权任何外部系统写入。",
            "- 广告预算、否词、素材上线、库存同步、页面改版、客服触达、履约动作和站外发布都需要单独执行审批。",
            "- 若后续进入执行,必须补充真实 owner、审批时间、执行窗口、回滚记录和执行后复查证据。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    snapshot = load_json(args.snapshot)
    summary = load_json(args.summary)
    packets = build_packets(summary)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(snapshot, summary, packets), encoding="utf-8")
    if args.out_json:
        payload = {
            "status": "action_approval_packet_draft",
            "approved": False,
            "execution_status": "blocked_manual_approval",
            "boundary": dict(ACTION_BOUNDARY),
            "packet_count": len(packets),
            "packets": packets,
        }
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    if args.out_json:
        print(args.out_json)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"approval packet issue: {exc}", file=sys.stderr)
        raise SystemExit(1)
