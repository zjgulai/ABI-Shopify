# `packages/orchestrator`

工作流编排与 `waitpoints`（审批挂起、延迟复核与回调竞态缓冲）调度骨架包。

- 后续波次承接 L0/L1/L2/L3 自治等级路由、双轨门禁串联与幂等重试状态机。
- 严格遵守 `tenant_id` + `store_id` 上下文传递，不直接绕过控制面写账本。
