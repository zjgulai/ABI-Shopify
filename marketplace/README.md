# ABI-Shopify OS v2 — 14 模块外部 Agent 分发中心（`marketplace/`）

本目录是 ABI-Shopify OS v2 的**官方 14 模块品牌中性外部 Agent 分发中心**，由 `scripts/v2/build_marketplace.py` 从 `packages/modules/` 单一事实源确定性生成，覆盖 14 个知识库节点（`m00`–`m10`、`m90`–`m92`）、24 条例行巡检 Routine 与 46 个受控 MCP 工具（30 `READ` + 16 `PROPOSE`）。

> **与 `kb/marketplace/` 共存说明**：历史知识库插件 `kb/marketplace/` 与 7 条 `kb/skills/` 相对软链原样保留、零修改；根目录 `marketplace/` 专责面向外部 Agent（Claude Code、Cursor、Gemini CLI、Codex）提供按需分发、离线入参预检与窄接口 MCP 挂载。

## 快速开始

```bash
# 1. 默认只读预览（--dry-run，0 写入，不触碰 $HOME）
bash marketplace/install.sh --target claude --modules all --dry-run

# 2. 按需挂载指定模块到隔离目录（例如 m03 + m05）
bash marketplace/install.sh --target cursor --modules m03,m05 --dest-root /tmp/abi-demo --apply

# 3. 按需启动窄接口 MCP 网关（仅暴露选定模块，未启用模块返回 MODULE_NOT_ENABLED）
python3 -m mcp_gateway --modules m03,m05
python3 -m mcp_gateway --modules m03,m05 --list-tools-json
python3 -m mcp_gateway --healthcheck

# 4. 离线入参契约校验（零第三方依赖）
python3 marketplace/skills/abi-shopify-m03-catalog-compliance/scripts/validate_input.py \
  --input payload.json --tool m03_audit_catalog_compliance
```

## 安全与治理铁律

- **最小权限边界**：仅开放 `READ` 与 `PROPOSE`；严禁 `DIRECT_WRITE` 与 8 项高危黑名单操作（删除商品、直接发布商品/主题、退款、改支付网关、篡改账本、写订单、批量删变体）。
- **三元组上下文隔离**：每次调用必须提供同归属的非空 `tenant_id`、`store_id`、`brand_id`。
- **零凭据入仓**：访问令牌与 PEM 私钥文件必须存放在仓外隔离目录。
- **确定性同步守护**：修改模块契约后运行 `python3 scripts/v2/build_marketplace.py && python3 scripts/v2/build_marketplace.py --check`。

## 14 模块 Skill 总览（单 Skill 严格 `< 4,500` tokens）

| 模块 | KB 节点 | Skill 目录名 | 默认自治 | 工具数 | Routine | 估算 Tokens |
|---|---|---|---|---|---|---|
| `m00` | `00-战略与定位` | `abi-shopify-m00-strategy-onboarding` | `L1` | 1R / 1P | — | 1484 |
| `m01` | `01-选品与市场调研` | `abi-shopify-m01-product-pricing` | `L2` | 2R / 1P | WK-06 | 1562 |
| `m02` | `02-建站与基础设施` | `abi-shopify-m02-storefront-launchpad` | `L2` | 1R / 1P | RT-04, MQ-04 | 1529 |
| `m03` | `03-商品上架与Listing` | `abi-shopify-m03-catalog-compliance` | `L2` | 1R / 2P | DL-05, DL-07, WK-02 | 1618 |
| `m04` | `04-内容与素材生产` | `abi-shopify-m04-creative-media-factory` | `L2` | 1R / 1P | WK-03 | 1531 |
| `m05` | `05-营销与引流` | `abi-shopify-m05-growth-ad-stop-loss` | `L2` | 2R / 2P | RT-03, DL-02, DL-03, DL-06 | 1650 |
| `m06` | `06-转化优化CRO` | `abi-shopify-m06-cro-aeo-geo` | `L2` | 4R / 1P | WK-01, MQ-02 | 1757 |
| `m07` | `07-数据与归因` | `abi-shopify-m07-finance-attribution` | `L2` | 2R / 1P | RT-01, DL-01, DL-08 | 1637 |
| `m08` | `08-订单履约与供应链` | `abi-shopify-m08-fulfillment-returns` | `L2` | 2R / 3P | RT-02, DL-04, WK-04, MQ-01 | 1786 |
| `m09` | `09-客户与会员运营` | `abi-shopify-m09-retention-lifecycle` | `L2` | 2R / 1P | WK-05, WK-07 | 1608 |
| `m10` | `10-自动化编排` | `abi-shopify-m10-orchestration-vigil` | `L2` | 3R / 1P | DL-09 | 1671 |
| `m90` | `90-AI能力地图` | `abi-shopify-m90-ai-capability-contract` | `L1` | 4R / 0P | — | 1714 |
| `m91` | `91-合规与风控` | `abi-shopify-m91-security-gatekeeper` | `L1` | 1R / 1P | MQ-03 | 1543 |
| `m92` | `92-组织与SOP` | `abi-shopify-m92-sop-knowledge-base` | `L0` | 4R / 0P | — | 1703 |
