# Shopify ABI & MAS 控制面仓库

面向 Momcozy 单店试点与 DTC 独立站经营的**双平面协同架构仓库**：一等核心为 `src/mas/` 多智能体受控执行与审批控制面；支撑底座为 `kb/` 14 节点标准作业程序（SOP）、RAG+KG 检索与只读经营门户。

## 目录拓扑与职责边界

| 目录 | 定位与核心职责 | 读写与安全边界 |
|---|---|---|
| `src/mas/` | **一等核心 · MAS 生产控制面**：`core/`（DRAFT 准入与创建内核、游标分页、账本）、`listing_mcp/`（3 工具窄接口 MCP）、`review/`（`:8099` 内部审批台与 84 条合规预检）、4 个只读巡检器（`inspector`/`seo`/`dedup`/`site`）与 `status.py` 返工率计量 | 仅允许创建 `status=DRAFT` 商品并读回校验；无 `publish`/`delete` 外部工具；状态一律由 JSONL 账本实时派生 |
| `kb/` | **知识底座与只读经营台**：`00..10` 与 `90..92` 节点 SOP、`_rag/` 切块与向量检索、`_kg/` 领域图谱、`site/` 静态经营门户与 DeepSeek 代理、`marketplace/` Claude/Codex 插件（`kb/skills/` 通过软链指向单一源） | 公网门户零 Shopify Token，仅消费脱敏静态快照 `kb/site/data/mas_snapshot.json`；`kb/10-*` 内 Loop A–M 资产处于冻结兼容态 |
| `deploy/` | 容器化与网关配置：`deploy/mas/`（非 root、只读根文件系统、仅绑回环 `127.0.0.1:8099`）与 `deploy/nginx/` | 凭据置于仓外 `secrets/` 或 `~/.config/`，严禁入库 |
| `scripts/` | 运维发布、基线校验、规则迁移、飞书主数据与日报同步脚本 | 默认 dry-run 或显式参数驱动，禁止硬编码个人私钥路径 |
| `tests/` | 全仓统一标准库 `unittest` 契约、归因、准入闸门、分页与静态安全回归测试 | 离线零网络依赖、可注入时钟确定性运行 |
| `docs/` | 稳定态架构全景（`architecture/`）、部署手册（`deployment/`）、合规基线与周复盘（`knowledge/`） | 仅存放已定稿文档 |
| `graphify-out/` | `/graphify` 生成的代码-文档联合架构图谱（`GRAPH_REPORT.md`、`graph.html`、`graph.json`） | 架构探查与跨模块依赖追踪优先入口 |
| `drafts/` · `reports/` · `archive/` | 活跃方案草稿、有效里程碑/日报记录、冷归档快照与退役脚本 | 严禁混入 `*(1)*` 副本、工具缓存或裸密钥 |

## 运维脚本边界

- `scripts/lark_daily_report.py` 配合 `--file report.json` 仅离线预览，不读取凭据；`--list` 会只读联网，`--apply` 才写入并回读。
- `scripts/momcozy-catalog-push-feishu.py --snapshot-dir /path/to/approved-snapshot` 默认离线统计；写入需 `--apply`、目标 Base 和所选数据的目标表。工具不去重，失败后先对账。
- `scripts/shopify-bot-event-listener.sh` 默认不连接；授权后通过环境提供订阅事件名 `EVENT_KEY` 并显式 `--apply`，才监听并自动回复私聊。
- 商品快照、历史报告和原始语料不随脚本发布；`archive/scripts/` 内脚本与调度清单仅作历史留档，不安装或重新启用。

## 快速验证门禁

```bash
# 1. 运行全仓统一单测与安全契约门禁
PYTHONPATH=src python3 -m unittest discover -s tests -v

# 2. 校验知识库、领域图谱与合规规则基线
python3 scripts/kb_baseline.py --check

# 3. 校验飞书日报工具离线自检
python3 -I scripts/lark_daily_report.py --selftest
```
