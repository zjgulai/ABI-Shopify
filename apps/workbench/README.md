# ABI-Shopify Workbench（`@abi-shopify/workbench`）

多租户、多品牌、多店铺（`tenant_id` / `brand_id` / `store_id`）内部控制面工作台，遵循 **浏览器零 Shopify Token** 边界，所有读写请求经由 Next.js 16 BFF Route Handlers 统一转发或回退至服务端同构基准存储。

## 视觉与工程规范

- 设计系统：`ABI-Shopify OS — 智能化设计系统`，令牌唯一来源见 `src/styles/tokens.css`（Tailwind v4 `@theme` 映射）。
- 色彩基调：暖奶油底 `#F2F0EB`、店铺深绿 `#1E3932`、森林绿主色 `#006241`、高阶深绿 `#27473F`、克制金色强调 `#CBA258` 与语义红 `#BA1A1A`。
- 严格合规：**禁用纯白与渐变**（覆盖样式、组件、注释与文档），**禁用不安全类型断言**，**禁用外部 CDN 与远程字体拉取**。
- 排版规范：标题 `Crimson Pro`、正文 `Merriweather Sans`、金额/SKU/百分比/时间戳/倒计时/Diff 代码统一 `Source Code Pro` + `tabular-nums`。
- 控件形状：按钮、徽章与 Tab 统一 `rounded-pill`（`50px`）。

## 主路由（6 个主导航）

- `/cockpit` — **01 经营驾驶舱与 360 总览**：4 张核心 KPI 卡、深绿五卡分母守恒账本（`468 - 284 - 142 + 16 = 58`）、SCQA P1–P8 优先治理清单（`$92,650`）、10 竞品 GEO 对标、今日 P0/例程事件流、底部 4 组下钻 Tab（SCQA 总览 / 30 指标字典 / 竞品 GEO 对标 / G1–G11 覆盖矩阵）。
- `/approvals` — **02 审批与变更中心**：`Store Lock: momcozy-us.myshopify.com`、4 组筛选 Tab、左 34% 提案队列（5 项：4 L2 + 1 L3）、右 66% 深度评审台（四门禁、字段级 Dry-Run Diff、`#R-042` 赠品例外横幅、CM3 测算、驳回 / 带批注退回重写 `<dialog>` 弹窗 / 批准并幂等写入 / 一键秒级补偿回滚与 SHA-256 哈希核验）。
- `/catalog` — 商品与数据治理台（Wave 3 Ready）。
- `/growth` — 增长与声音闭环（Wave 3 Ready）。
- `/routines` — 例程与守望中心（Wave 4 Ready）。
- `/governance` — 治理与知识底座（Wave 4 Ready）。
- `/` — 重定向至 `/cockpit`。

## BFF Route Handlers（`/api/v2/*`）

设置服务端环境变量 `CONTROL_PLANE_URL` 时，BFF 自动代理至 FastAPI 控制面并注入 `x-tenant-id` / `x-store-id` 隔离头；未配置时使用服务端 `src/server/controlPlaneStore.ts`（Momcozy US 基准数据，含 `PRE_COMMIT` / `READBACK_PASSED` 双阶段追加账本、48h `DELAY_REVERIFY` Waitpoint、幂等重放与 SHA-256 补偿回滚）。

- `GET /api/v2/cockpit/overview`
- `GET /api/v2/proposals`
- `GET /api/v2/proposals/[proposalId]`
- `POST /api/v2/proposals/[proposalId]/approve`
- `POST /api/v2/proposals/[proposalId]/reject`
- `GET /api/v2/ledger`
- `POST /api/v2/ledger/[mutationId]/rollback`

## 本地命令

```bash
npm install
npm run dev
npm run typecheck
npm run build
```
