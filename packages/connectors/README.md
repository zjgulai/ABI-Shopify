# `packages/connectors`

外部平台连接器适配层骨架（Shopify Admin GraphQL 等）。

## 核心约束

- 商品列表查询必须使用游标分页契约（`$first` + `$after` + `pageInfo { hasNextPage endCursor }`），严禁单页固定拉取导致静默漏检。
- 店铺凭据仅允许以信封密文（`CredentialEnvelope`）形态传递，由独立 KMS / 密钥管理服务解密，禁止明文落盘或硬编码默认值。

## Wave 3：飞书/Lark Waitpoint 审批卡片与竞态缓冲（`lark_waitpoint.py`）

- `build_waitpoint_approval_card(proposal)`：离线生成飞书交互卡片 JSON（摘要、变更前后对比、3 盏绿灯、预计月度影响、剩余有效时间，以及 `确认上线` [`APPROVE`]、`打回重写` [`RETURN_FOR_REWRITE`]、`拒绝` [`REJECT`] 三个操作按钮），严格清洗展示文案（无原始 JSON、无代码路径、无内部表/列名）。
- `compute_lark_callback_signature(timestamp, raw_payload, secret)`：基于 `f"{timestamp}\n{raw_payload}"` 计算确定性 HMAC-SHA256 十六进制签名。
- `WaitpointRaceBuffer`：按 `(tenant_id, store_id, proposal_id)` 隔离的线程安全竞态缓冲器，支持 `to_json_list` / `load_json_list` / `from_json_list` 与 PG16 `waitpoints.callback_race_buffer_json` 无缝互转。
- `handle_waitpoint_callback(...)`：先校验非空密钥、时间戳防重放窗口与恒定时间 HMAC 签名（失败抛出 `LarkCallbackAuthError`），再按 `callback_id` 去重（已处理返回 `IDEMPOTENT_REPLAY` 且零额外写入）；目标提案/等待点尚未落库或 `race_simulate=True` 时安全暂存并返回 `BUFFERED_RACE`。
- `drain_waitpoint_race_buffer(...)`：目标提案/等待点就绪后按 FIFO 幂等回放已校验事件，确保每个唯一 `callback_id` 至多产生 1 条台账写入。
