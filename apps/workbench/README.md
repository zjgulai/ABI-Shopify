# ABI-Shopify Workbench（`@abi-shopify/workbench`）

多租户、多品牌、多店铺（`tenant_id` / `brand_id` / `store_id`）内部控制面工作台骨架，仅对接受控控制面 API（`packages/control-plane`）。

## 视觉规范

- 设计系统：`ABI-Shopify OS — 智能化设计系统`，令牌唯一来源见 `src/styles/tokens.css`。
- 色彩基调：暖奶油底 `#F2F0EB`、店铺深绿 `#1E3932`、森林绿主色 `#006241`、克制金色强调 `#CBA258` 与语义红 `#BA1A1A`。
- 严格规则：**禁用纯白与渐变**（覆盖样式、组件与文档说明）。
- 数字排版：KPI 与分母守恒公式统一使用 `.tabular-nums` 等宽数字。

## 当前骨架页面

- **01 经营驾驶舱与 360 总览**：展示 Momcozy 基准店铺 `CM3` 毛利护栏（`28.4%` vs `28.0%`）与分母守恒账本（`468 - 284 - 142 + 16 = 58`）。
- **02 审批与变更中心**：展示 `L2 待审批`、`R 级硬规则`、`E2E 验收通过`、`P0 熔断阻断` 状态徽章及 `批准并幂等写入`、`查看 Diff` 操作占位。

## 本地命令

依赖安装就绪后可执行：

```bash
npm run dev
npm run typecheck
npm run build
```

## 安全边界

- 不在前端存放 Shopify Admin 凭据、密钥或私钥路径。
- 所有写操作必须经由控制面审批与幂等账本，工作台本身不直连店铺写接口。
