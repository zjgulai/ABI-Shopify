#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render an owner-facing resource roadmap from the Loop Engineering dashboard."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


RESOURCE_ASKS: list[dict[str, Any]] = [
    {
        "ask_id": "ask-a-provider-smoke",
        "priority": "P0",
        "loop_id": "loop-a",
        "decision_owner": "业务负责人 / 页面操作者",
        "resource_needed": "页面手动输入 DeepSeek API Key,完成 3-5 个标准问题 smoke。",
        "business_value": "验证 KB 问答是否能支撑选品、建站、广告、T7 授权边界等一线问答,为内部推广提供可演示入口。",
        "value_metric": "标准问题可回答率、引用来源准确性、Key 不落库边界。",
        "approval_boundary": "只做 provider smoke;服务器不保存 Key;不连接 Shopify。",
        "evidence_required": "问题清单、回答截图/摘要、引用来源、provider call 边界记录。",
    },
    {
        "ask_id": "ask-c-test-store-auth",
        "priority": "P0",
        "loop_id": "loop-c",
        "decision_owner": "Shopify 店铺管理员 / 工程负责人",
        "resource_needed": "提供 development store 域名,用户现场执行 shopify auth login,先做只读 whoami/基础数据检查。",
        "business_value": "把当前知识库从静态作战台推进到可读测试店的运营工作台,为后续受控写和 UCP/Catalog 验证提供基础。",
        "value_metric": "只读连接通过、目标店确认、无敏感值入库、只读证据完整。",
        "approval_boundary": "只读优先;无 mutation preview 和逐次人审前不写店铺。",
        "evidence_required": "preflight 输出、whoami 摘要、只读查询摘要、目标店确认记录。",
    },
    {
        "ask_id": "ask-e-ops-data",
        "priority": "P0",
        "loop_id": "loop-e",
        "decision_owner": "运营负责人 / 数据负责人",
        "resource_needed": "提供真实或脱敏经营快照,覆盖 SKU、Listing、广告、库存履约、VOC、合规/授权字段。",
        "business_value": "让运营 Agent 从样例 readiness 进入真实巡检,产出广告 ROI、活动库存、页面本地化、VOC 和合规风险清单。",
        "value_metric": "数据通过率、任务候选数、owner review queue 覆盖率、可审批动作包数量。",
        "approval_boundary": "只读巡检和审批包;不直接改预算、库存、页面、客服、履约或站外发布。",
        "evidence_required": "ops_snapshot.json、validation_summary.json、只读巡检报告、动作审批包。",
    },
    {
        "ask_id": "ask-b-real-material",
        "priority": "P1",
        "loop_id": "loop-b",
        "decision_owner": "内容/增长负责人",
        "resource_needed": "提供字幕、帖子正文、截图文字、评论摘要或可读转写。",
        "business_value": "持续补齐跨境电商真实案例与打法,让 KB 覆盖选品、社媒、广告、CRO、履约等一线高频问题。",
        "value_metric": "新增 source 数、可人审草稿数、入库后检索命中率、专题 SOP 覆盖。",
        "approval_boundary": "离线草稿先行;人审后才进入正式 KB/RAG/KG/site。",
        "evidence_required": "原始材料、source manifest、草稿 Markdown、人审记录、重建结果。",
    },
    {
        "ask_id": "ask-d-catalog-discovery",
        "priority": "P1",
        "loop_id": "loop-d",
        "decision_owner": "Shopify / UCP 技术 owner",
        "resource_needed": "在 Loop C 只读通过后,确认 agent profile/credentials 状态和当天 tool schema。",
        "business_value": "验证商品进入 AI channel 的可发现性,为 agentic commerce 和 Shop Pay 对话成交路线做前置证据。",
        "value_metric": "品牌词/品类词/本地化查询召回、字段一致性、价格币种和政策 FAQ 覆盖。",
        "approval_boundary": "Catalog read-only discovery;cart/checkout/payment/order 另设 gate。",
        "evidence_required": "只读 discovery 响应摘要、字段一致性报告、下一 gate 决策记录。",
    },
    {
        "ask_id": "ask-g-governance",
        "priority": "P0",
        "loop_id": "loop-g",
        "decision_owner": "项目 owner / 业务负责人 / 工程负责人",
        "resource_needed": "建立每周 30 分钟 owner review:确认输入、授权、证据等级和下一条可执行 loop。",
        "business_value": "把连续试点变成可管理的资源投入机制,避免准备层长期停留,也避免越权执行。",
        "value_metric": "每周推进的 gate 数、授权等待时长、已关闭准备项、外部动作审计记录。",
        "approval_boundary": "会议和决策记录;不替代任何具体系统授权。",
        "evidence_required": "owner review 纪要、授权清单、下周 loop 指派、边界确认。",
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
    "production_side_effect": "none",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render owner-facing loop resource roadmap.")
    parser.add_argument("--dashboard-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("dashboard JSON must be an object")
    return data


def build_payload(dashboard: dict[str, Any]) -> dict[str, Any]:
    loops = {loop.get("loop_id"): loop for loop in dashboard.get("loops", []) if isinstance(loop, dict)}
    asks = []
    for ask in RESOURCE_ASKS:
        loop = loops.get(ask["loop_id"], {})
        item = dict(ask)
        item["loop_status"] = loop.get("status", "new_local_loop")
        item["loop_waiting_for"] = loop.get("waiting_for", ask["resource_needed"])
        item["loop_next_gate"] = loop.get("next_gate", "owner review and resource allocation")
        item["evidence_level"] = loop.get("evidence_level", "local_planning")
        asks.append(item)
    p0_count = sum(1 for item in asks if item["priority"] == "P0")
    return {
        "status": "resource_roadmap_ready",
        "date": date.today().isoformat(),
        "source_dashboard_status": dashboard.get("status"),
        "ask_count": len(asks),
        "p0_count": p0_count,
        "asks": asks,
        "recommended_sequence": [
            "先拿 DeepSeek Key 做 provider smoke,证明问答入口可演示。",
            "并行拿 development store 只读授权,打通测试店基础证据。",
            "同步准备脱敏经营数据,让运营 Agent 进入真实巡检。",
            "再推进真实材料入库和 Catalog read-only discovery。",
            "每周 owner review 固化授权、证据和下一个 loop。",
        ],
        "boundary": BOUNDARY,
    }


def md_bool(value: Any) -> str:
    return "true" if value is True else "false" if value is False else str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "---",
        "title: Loop Engineering 资源投入路线图",
        f"date: {payload['date']}",
        "status: resource_roadmap_ready",
        "evidence_level: local_planning",
        "production_side_effect: none",
        "---",
        "",
        "# Loop Engineering 资源投入路线图",
        "",
        "## 1. 摘要",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 来源 dashboard 状态 | `{payload['source_dashboard_status']}` |",
        f"| 资源投入项 | `{payload['ask_count']}` |",
        f"| P0 投入项 | `{payload['p0_count']}` |",
        "",
        "## 2. 资源投入矩阵",
        "",
        "| 优先级 | ask_id | 对应 loop | 决策 owner | 需要投入 | 打开的业务价值 | 评价指标 | 边界 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for ask in payload["asks"]:
        lines.append(
            "| {priority} | `{ask_id}` | `{loop_id}` / `{loop_status}` | {decision_owner} | {resource_needed} | {business_value} | {value_metric} | {approval_boundary} |".format(
                **ask
            )
        )

    lines.extend(
        [
            "",
            "## 3. 推荐推进顺序",
            "",
        ]
    )
    for idx, item in enumerate(payload["recommended_sequence"], start=1):
        lines.append(f"{idx}. {item}")

    lines.extend(
        [
            "",
            "## 4. 验收证据",
            "",
            "| ask_id | 需要证据 |",
            "|---|---|",
        ]
    )
    for ask in payload["asks"]:
        lines.append(f"| `{ask['ask_id']}` | {ask['evidence_required']} |")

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

    lines.extend(
        [
            "",
            "## 6. 管理层决策清单",
            "",
            "- 是否批准页面手动 Key 做 provider smoke。",
            "- 是否安排 Shopify 测试店 owner 完成只读授权。",
            "- 是否安排运营/数据负责人提供脱敏经营快照。",
            "- 是否安排内容/增长负责人提供真实材料队列。",
            "- 是否建立每周 owner review,把授权、证据和下一 loop 固化。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    dashboard = load_json(args.dashboard_json)
    payload = build_payload(dashboard)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_markdown(payload), encoding="utf-8")
    args.out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out_md)
    print(args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
