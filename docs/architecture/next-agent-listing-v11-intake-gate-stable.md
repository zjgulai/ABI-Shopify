---
title: 下一个 Agent 方案 — Listing v1.1 准入闸门（不新增岗位）
doc_type: architecture
module: mas
topic: next-agent-intake-gate
status: stable
created: 2026-11-03
updated: 2026-11-03
owner: self
source: human+ai
---

# 下一个 Agent：是 Listing 自己（v1.1），不是新岗位

> 结论先行：**不新建第二个岗位 Agent。** 下一个交付是 Listing Agent v1.1 ——
> 把合规闸门从「创建后人工打回」前移到「创建前机器准入」，并修好返工率计量。
>
> 依据：契约 §9 原文「不达标的后果不是『再等等』，而是该 Agent 的契约需要重写」，
> 而当前返工率不可计算、14 天窗口未启动。

---

## 1. 为什么不是新 Agent（三条实测证据）

### 1.1 任务前提本身不成立：33.3% 不是有效计量

| 事实 | 实测 |
|---|---|
| 决策账本 | 3 条：2 approve（note 自标「浏览器端测试写入」「服务端校验验证」）+ 1 reject |
| 唯一真实审查 | 只有那条 reject |
| `run_kind` 字段 | **全部缺失**，无法区分 bulk_import / test / real |
| 14 天窗口 | 未启动 |

3 条决策、其中 2 条自标测试 —— 33.3% 不构成任何质量结论。用这个数去设计下一个 Agent，方向必然错。

### 1.2 唯一 reject 是上游素材致因，不是 Agent 文案能力

被拒商品 `3 Mode Adjustable Kneading Lactation Massager`（GID `10406555320575`），
其文案与上游资料包 `tmp/momcozy-intake/listing_packs_A_channel.json` 的 `description_html`
**逐字节相同**（Agent 忠实执行，没有改写）。违规短语原样存在于 pack：
`Deeply Relieve Blockage`、`relieve clogged ducts`、`dislodge the clogged ducts`、
`help with the engorgement`、`loosen stubborn ducts and relieve engorgement`。

根因是 **gate 在创建之后**：

- `src/mas/listing_mcp/server.py:27-45` 的 create 路径**完全没有调用 precheck**
- 契约 §6 要求「任何一项不过 → 不进入 pending_review，直接回退并附原因」，但
  `src/mas/review/app.py:356-363` 只在 **approve** 时 deny，blocked 商品照样能进队列

坏 pack 因此能变成 DRAFT，再由人 reject。把这次 reject 记成「Agent 不会写文案」，
会把下一个 Agent 的设计带偏到一个错误方向上。

### 1.3 54-pack 基线：6 blocked / 48 pass（独立复现）

```bash
# 用 _source.handle + 补齐 media 节点后跑 precheck
blocked 6 / 54
命中规则分布: H06×1  H31×1  H10×2  H25×2  H27×2  H04×2  H13×2  H24×2
```

| handle | blocks | rules |
|---|---|---|
| `aibobo-v3-double-electric-breast-pump` | 1 | H06 |
| `aibobo-momcozy-womens-medical-compression-socks-...` | 1 | H31 |
| `aibobo-breastfeeding-essentials-postpartum-kit-73pieces` | 3 | H10 H25 H27 |
| `aibobo-momcozy-dinerpal-high-chair-and-soft-cushion` | 3 | H04 H13 H24 |
| `aibobo-momcozy-dinerpal-high-chair` | 3 | H04 H13 H24 |
| `aibobo-momcozy-3-in-1-kneading-lactation-massager` | 3 | H10 H25 H27 |

**注意**：`kb/site/data/mas_snapshot.json` 里写的是「2 个阻断」，那是 `generated_at=2026-10-31T04:51:01Z`
的陈旧快照，早于 cold 规则修复。`54/2` 与实测 `54/6` 的差异本身就是「静态快照当生产事实」这条坑的又一实例。

上游素材的硬阻断率约 11%（6/54）。合规风险主要在**上游资料**，不在 Listing 的生成。

### 1.4 §9 的五个候选岗位，前置依赖全部未解锁

| 岗位 | 前置依赖 | 现状 |
|---|---|---|
| 选品 01 | 外部数据源 | 未接入 |
| 建站 02 | Dev MCP | 无 |
| 广告 05 | Meta/Google API 凭据 | 无 |
| 履约 08 | 订单 scope | 无 |
| 客服/会员 09 | 真实咨询量 | 无 |

即使扩编公式为真，也没有可立即建的业务岗位。

---

## 2. 为什么另外三个方案不如它

**只读证据接线派**（把 inspector/seo/dedup 接进审批卡）
`src/mas/inspector/checks.py:1` 明写「不判合规，合规在 review/precheck.py」——
唯一真实 reject 的致因不在它们的任何检查面内。接线提高单卡证据，但**不降返工率**。
且收益被高估：45/54 的 SEO medium+ 只有 `seo_desc_missing` 一条。以后可做，不是现在。

**新建 T0 intake Agent 派**
直接违反扩编门槛。且 T0 只读 Agent **无法阻断写路径**——要阻断就必须站在 `create_draft` 前面，
那它就是 Listing 契约的一部分，不可能是独立岗位。独立名册项还会与现有 precheck + 审批卡重复。

**只加 gate 不重写契约派**
执行内核对，但拒绝改计量。结果 gate 上线了，`status.py` 仍输出 33.3%，第二个 Agent 永远不可判定。
§9 要求的是重写契约，不是只加一段代码。

---

## 3. Listing v1.1 设计

### 3.0 契约重写范围

`drafts/analysis/mas-listing-agent-contract-draft-20261029.md` 的 §5–§9：

- **§5** 职责加「资料包准入」；输出分 `created`/`blocked`；run 字段加
  `pack_id` / `run_kind` / `outcome` / `precheck{block_count, rule_ids, rules_sha256}`；
  明确「title/description_html/vendor/product_type/tags/options/variants/media 必须与 pack 逐字一致；
  handle 可生成；**不得改写、润色、补写功效词**」
- **§6** 执行位置写明在 `core.draft.create_draft` 第一次 GraphQL 之前；
  precheck 加载/编译失败 **fail closed**；hard 不过 → 0 次 Shopify 写
- **§7** reject 必须带原因码，否则 `/api/decide` 返回 400
- **§8** 改成第 3.3 节的可执行公式
- **§9** 换成第 4 节的判定表达式

### 3.1 准入闸门（核心代码）

在 `src/mas/core/draft.py` 的 `create_draft` 开头，第一次 Shopify 写之前：

```python
chk = precheck.run(precheck_view(payload))
blocks = [f for f in chk["findings"] if f["level"] == "block"]
if blocks:
    ids = sorted({f.get("rule_id") or f.get("rule") or "" for f in blocks})
    log({"tool": "create_draft_product", "ok": True, "outcome": "blocked",
         "phase": "intake_gate", "task_id": task_id, "pack_id": payload.pack_id,
         "block_count": len(blocks), "rule_ids": ids,
         "rules_sha256": chk["rules_sha256"],
         "duration_ms": int((time.time() - started) * 1000)})
    return {"ok": False, "created": False, "blocked": True, "task_id": task_id,
            "pack_id": payload.pack_id, "block_count": len(blocks),
            "rule_ids": ids, "rules_sha256": chk["rules_sha256"],
            "findings": blocks[:20],
            "note": "预检阻断，未创建任何 Shopify 商品"}
```

**关键约定**：blocked 的 `ok` 必须是 **True**、`outcome="blocked"`。
这是 gate **正常工作**，不是执行失败——否则会被 `status.compute` 的 `failures` 计入，
把「拦下了坏 pack」统计成「Agent 故障」。

`precheck_view(payload)` 必须不截断变体矩阵（`zip(product_options, option_values)` 会静默截断）。

### 3.2 涉及文件

| 文件 | 改动 |
|---|---|
| `src/mas/core/models.py` | `pack_id: str \| None = None`（可选，调用方提供） |
| `src/mas/core/ledger.py` | `log()` 写 `run_kind`；`log_failure()` 写 `outcome="failed"` |
| `src/mas/review/precheck.py` | `RULES_SHA256`；`run()` 返回 `rules_sha256`；修变体矩阵比对分支 |
| `src/mas/core/draft.py` | 新增 `precheck_view`；`create_draft` 开头跑 gate |
| `src/mas/listing_mcp/server.py` | 只改 docstring：blocked 返回，**不要改写文案重试**；工具面仍 3 个 |
| `src/mas/review/store.py` | 一次解析并复制 `producing_agent`/`run_kind`/`pack_id` |
| `src/mas/review/app.py` | 校验原因码（在 Shopify 调用前）；`review_seconds` clamp 0..86400 |
| `src/mas/review/index.html` | 原因码 select；reject 未选中止；roster 显示窗口指标 |
| `src/mas/status.py` | 重写计量段（见 3.3） |

### 3.3 返工率口径（必须写死，不能两解）

- proposal = 14 天窗口内、`run_kind=real`、按 product_id 去重的**第一次决定**
- agent 返工率只算 `reject_reason_code=agent`
- reason code 收敛为 4 个：`agent` / `upstream` / `human:preference` / `other`
  （文案/价格/图片具体是哪一项写进 note，不再各设一个码）
- `human:preference` 计入提案但**不**计入返工分子
- 窗口不完整 / 任一周提案 <5 / `review_seconds` 缺失 → `rework_rate=None`，
  **不得输出 33.3% 这类数字**
- 周级公式为准：某周恰好 5 个提案时 1 个 agent 打回就是 0.20，不满足 `<0.20`

---

## 4. 什么条件下才真的建第二个岗位 Agent

```python
from mas import status

s = status.compute("listing")

listing_ready = (
    s["proposals_in_window"] >= 10
    and s["week_proposals"][0] >= 5
    and s["week_proposals"][1] >= 5
    and s["week_rework_rates"][0] is not None and s["week_rework_rates"][0] < 0.20
    and s["week_rework_rates"][1] is not None and s["week_rework_rates"][1] < 0.20
    and s["upstream_rejects"] == 0
    and s["unclassified_rejects"] == 0
    and s["avg_daily_review_seconds"] is not None
    and s["avg_daily_review_seconds"] < 900
)

candidate_prereqs_ok = False   # 选品实时数据 / 建站 Dev MCP / 广告凭据 / 订单 scope / 客服咨询量

assert s["expansion_ready"] == listing_ready
may_build_second_agent = listing_ready and candidate_prereqs_ok
assert may_build_second_agent is False, "当前不满足，禁止写第二个 agents.json 条目"
```

**口径固定项**：
- gate 阻断不计入提案，也不计入返工分子/分母
- 任何 1 条 `upstream` 打回 = gate 漏检 → `expansion_ready=False`
- 任何 1 条 `other` = 未归类 → `False`

**已知残余漏洞**：单人自用店可以把 agent 打回标成 `human:preference` 从而人为降低返工率。
对策只有「`human_rejects` 在 dashboard 明示 + 该原因必须写 note + 每周抽检」，没有第二人复核。

---

## 5. 分阶段执行

### 阶段 0：基线可构建 + 账本同源（0.5–1 天）

MAS 目录大量未提交/未跟踪，干净 clone 的 Docker build 会失败。必须先提交。

账本同源是硬前提——容器 `/data` 与宿主 `~/.shopify-mas` 分裂的话，新决策永远 `run_kind=unknown`：

```yaml
services:
  mas:
    user: "${UID:-1000}:${GID:-1000}"
    volumes:
      - ${HOME}/.shopify-mas:/data
    environment:
      MAS_RUN_LOG: /data/runs.jsonl
      MAS_REVIEW_LOG: /data/review_decisions.jsonl
```

删掉命名卷 `mas_data` 对 `/data` 的挂载。

验收：
```bash
docker build -f deploy/mas/Dockerfile -t shopify-mas:test .   # exit 0
docker run --rm --entrypoint python shopify-mas:test -c "import mas.core.draft, mas.review.precheck; print('OK')"
python3 src/mas/listing_mcp/test_contract.py                   # OK
python3 src/mas/test_attribution.py                            # OK
```

另需：恢复 Shopify token（当前 401，token 恢复前窗口不能启动）。

### 阶段 1：Listing v1.1（3–5 天）

按 §3.2 表执行 + 补测试：

| 测试文件 | 内容 |
|---|---|
| `src/mas/review/test_precheck.py`（新） | 6 个 known pack：massager 3（H10/H25/H27）、KIT 3、两个 high-chair 各 3、socks 1（H31）、V3 1（H06）、clean 0 |
| `src/mas/review/fixtures/precheck-known-cases.json`（新） | 上述 6 个，tracked |
| `src/mas/test_intake_gate.py`（新） | blocked → `created=False` 且 graphql 调用 **0 次**；clean → `ok=True`/`status=DRAFT` |
| `src/mas/test_attribution.py`（改） | 窗口不达标 → `rework_rate=None`；2 提案 → None |

验收：
```bash
PYTHONPATH=src python3 src/mas/review/test_precheck.py
PYTHONPATH=src python3 src/mas/test_intake_gate.py
PYTHONPATH=src python3 -c "from mas import status; s=status.compute('listing'); \
  assert s['proposals_in_window']==0 and s['rework_rate'] is None and s['expansion_ready'] is False"
```

注意：54-pack 基线依赖未跟踪的 `tmp/momcozy-intake/listing_packs_A_channel.json`，
只能做**一次性基线**，不能作为常驻门禁。常驻门禁用 6 个 tracked fixture。

### 阶段 2：跑 14 天窗口 + 扩编判定（14 天 + 1 天）

部署阶段 1；宿主设 `MAS_RUN_KIND=real`；token 恢复后跑第一条真实 pack。
`bulk_import` / `test` 不得写 real。窗口锚点 = 第一条 `run_kind=real` 的提案（人工决定）。

第 14 天：
- `expansion_ready=False` → 按 §9 重写 §5–§8，**不是**等待、换模型、加 Agent
- `expansion_ready=True` → 只说明 Listing 达标；下一步是**补候选岗位的前置依赖**，
  不是直接写第二个 `agents.json` 条目

---

## 6. 未做与风险

- **未实现**：本文是方案，阶段 0/1/2 均未执行，没改任何代码。
- **Shopify token 401**：未跑真实 create/decide；gate 只能用 monkeypatch 验证「blocked 路径 graphql 0 次」。
- **fail-closed 会误挡**：14 条 soft P0 未归类，H22/H25/H26/H27/H37 已知误杀仍在。
  误挡只能改 `rules.json` 并重跑测试，**不提供绕过开关**（绕过开关会让 gate 形同虚设）。
- **54-pack 基线绑定当前 rules.json**，规则一变基线就变。
- **我自己验证过程中的一个教训**：首次跑基线时把 media 映射成空节点，得到 30 条 `'media'` 误命中、
  `blocked 0/54`；补齐后才与独立复现一致。**任何 precheck 基线都必须先确认映射的输入结构完整**，
  否则会得到自相矛盾的结论。

相关：[[mas-phase1-decisions]]、`docs/knowledge/weekly-retro-20261102.md`
