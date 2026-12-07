---
title: Loop C T7 Shopify 测试店 Readiness 验收包
date: 2026-07-01
status: local_pass_auth_required
verification_level: local_validation_only
boundary: no-shopify-login-no-store-read-write-no-secret-output
loop_id: loop-c-t7-readiness
---

# Loop C T7 Shopify 测试店 Readiness 验收包

## 1. 本轮目标

在没有测试店现场授权前,把 T7 从“概念上可执行”推进到“授权前置可复用”:确认本机环境、项目资产、目标域名格式和后续审批文本都已就绪。

本轮不追求真实 Shopify 读写。真实只读连接和受控写入必须等待用户提供 development store 并现场完成 `shopify auth login`。

## 2. 五组件落地

| 组件 | 本轮定义 | 当前结果 |
|---|---|---|
| 目标 | 完成 T7 授权前 readiness,为测试店只读连接和受控写入建立证据门禁。 | 已完成本地 preflight;真实授权仍待用户。 |
| 状态 | `blocked_auth_preflight_ready` -> `local_pass_auth_required`。 | 本机检查通过,但未登录 Shopify。 |
| 动作 | 运行 `t7_test_store_preflight.py --json`,沉淀授权/审批/证据边界。 | 已生成 JSON 证据到 `tmp/loop-c-t7-readiness-smoke/preflight.json`。 |
| 评价 | 本地工具版本、项目资产、测试店域名格式、敏感环境变量名状态和安全边界。 | 全部 local requirements / local assets 通过;敏感环境变量 set 列表为空。 |
| 记忆/反馈 | 摘要回写 `.kiro/plan/progress.md`;后续真实授权再进入 Runbook 台账。 | 本轮只回写计划状态,不写正式店铺证据。 |

## 3. 执行证据

命令:

```bash
python3 kb/tools/t7_test_store_preflight.py \
  --store-domain abi-t7-smoke-20260701.myshopify.com \
  --json > tmp/loop-c-t7-readiness-smoke/preflight.json
```

结果摘要:

| 项目 | 结果 |
|---|---|
| status | `local_pass_auth_required` |
| store_domain | `abi-t7-smoke-20260701.myshopify.com` |
| Node.js | `v22.22.0`,通过 `>=22.12.0` |
| npm / npx | `10.9.4`,通过 |
| Git | `2.53.0`,通过 `>=2.28.0` |
| Python | `3.12.13`,通过 |
| 本地资产 | marketplace、T7 Runbook、T7 前置包、`kb_data.js` 均存在 |
| sensitive_env_names_set | `[]` |

安全边界由脚本报告确认:

| 边界 | 值 |
|---|---|
| network_calls | `false` |
| shopify_login | `false` |
| shopify_read | `false` |
| shopify_write | `false` |
| secret_values_printed | `false` |

## 4. 事实、推断与不确定项

**事实**

- 本地 T7 preflight 已通过,状态为 `local_pass_auth_required`。
- 本轮没有执行 `shopify auth login`。
- 本轮没有访问 Shopify 网络端点,没有读取或写入任何店铺。
- 本轮没有输出 token/password/private key/API key 值。

**推断**

- 本机环境已经足够支撑下一步人工授权后的只读连接检查。
- T7 的下一个高价值动作不是继续写文档,而是拿到 development store 并完成现场登录。

**不确定项**

- `abi-t7-smoke-20260701.myshopify.com` 目前只作为格式合法的目标域名样例,不能证明该测试店已存在。
- Shopify CLI/Dev MCP 的实时授权 UI、scope 和命令行为可能变化;真实授权前应再次按官方文档复核。

## 5. 下一步门禁

进入真实只读连接前,用户需要给出:

```text
同意在 {store_domain} 测试店执行 T7 只读连接检查。
```

进入低风险写入前,用户需要给出:

```text
同意仅在 {store_domain} 测试店,对 {target} 执行本次 mutation: {planned_change};禁止生产店写入和资金动作。
```

没有上述明确授权时,Loop C 只能保持在 `local_pass_auth_required`。

## 6. 状态迁移

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| `local_pass_auth_required` | `test_store_readonly_authorized` | 用户提供真实 development store,现场完成 `shopify auth login`,只读 whoami/基础数据检查通过。 |
| `test_store_readonly_authorized` | `mutation_preview_ready` | 已读取目标测试对象并生成字段级 preview 和回滚方案。 |
| `mutation_preview_ready` | `controlled_write_approved` | 用户逐次批准本次低风险 mutation。 |
| `controlled_write_approved` | `controlled_write_verified` | 写入执行、写后只读复查、回滚或保留决定完成。 |
