---
title: Momcozy 商品目录飞书多维表格落库
doc_type: knowledge
module: catalog
topic: momcozy-feishu-base
status: stable
created: 2026-11-05
updated: 2026-11-05
owner: self
source: human+ai
---

# Momcozy 商品目录飞书多维表格落库

2026-11-05 把 `tmp/momcozy-intake/` 采集的 411 个 momcozy 商品写入飞书多维表格，作为 Listing 改写的底表。

> 本文记录 2026-11-05 的历史操作与统计，2026-12-09 入库未重新访问飞书核验；归档快照另行审核，不随本文发布。以下历史授权不构成重新执行许可。

## 目标表

- Base：`Shopify-Agent-知识库`；目标标识由操作者从已授权配置提供，不在仓库固定
- wiki 节点：`Zg4NwpGPDiRu1rki3nIcr3JinFb`
- 表一 `商品`：`tblQrjqOAUN9VrIe`，411 行，18 字段
- 表二 `SKU`：`tbl7rECWQ5OBeQsa`，2222 行，10 字段

原表 `数据表`（`tbl0Y4byQTRh9xdv`）未改动，保留原始 5 条记录。

## 表间关联

SKU 表「关联商品」→ 商品表，双向，反向字段名「SKU明细」，字段 id `flde3G0u8P` / `fldouGBNbK`。2222 条 SKU 的关联全部回填完成，按 `商品ID` 匹配，无孤挂记录。

商品表保留冗余的文本 `商品ID`，作为对账锚点；关联字段是给人工点进 SKU 明细用的。

## 视图

商品表「缺正文待改写」视图（`vewOedh2ME`），筛选：

```
描述字符数 <= 5  AND  图片数 >= 1
```

命中 303 条，占 411 的 73.7%。等级分布：incomplete 297、A 4、B 1、C 1。

**这个筛选口径修正过一次。** 初版写成 `描述字符数 <= 5 AND 素材等级 != incomplete`，只命中 6 条 —— 那组条件的语义是「正文缺失但被判定为素材完备」，两者互斥，交集几乎为空。正确的可开工口径是「缺正文 + 有图」，因为缺正文正是待改写的原因，而不是排除条件。

另外 1 条 `DLY - IqKSPELa` 因图片数为 0 被排除在视图外，符合预期。


## 为什么拆两张表

价格、SKU、可售状态都在变体上。摊平进主表会让 411 个商品变成 2222 行，商品级的改写状态重复 5.45 遍（2222/411），返工率统计失真。商品与变体按 `商品ID` 文本字段对应，未建 link 字段 —— 当前只做存储，跨表关联等真有筛选需求再加。

## 字段设计要点

`商品` 表 17 个字段。关键判断：

- **`素材等级`** 沿用采集阶段的 tier 口径：A 82 / B 21 / C 7 / incomplete 301。
- **`描述字符数`** 是筛选用字段。304 个商品纯文本 ≤5 字，其中 230 个原文就是 `<p></p>` 占位符。没有这个数值列，就无法按「缺正文」排序改写优先级。
- **`改写状态`** 按商品不按变体。现有 listing_packs 的粒度就是商品，变体级等出现「一个 78 变体的商品只改了一半」时再加。
- **`标签`** 用 `、` 拼接成文本，未做多选。143 个标签值里有中英混排和近义重复，做成多选会把噪声固化成枚举；先进文本，等标签体系统一后再转。
- HTML 原文不进表，只存清洗后的纯文本。原文备在 `archive/snapshots/momcozy-catalog-20261105/products-body-html-stable.json`。

## 数据现状

| 项 | 值 |
|---|---|
| 商品 | 411 |
| 变体 | 2222 |
| 图片 URL | 6950 |
| 已在 packs 中改写 | 88 |
| 缺正文（≤5 字） | 304 |
| 其中图片 ≥1、可进改写队列 | 303 |
| 类目空值 → 未分类 | 38 |
| 变体缺 SKU | 13 |

价格区间 0–1000 USD。最低价 0 的是 `DLY - IqKSPELa`，采集时就是脏数据（标题乱码、无图、无正文），未做修正，保留原样以便追溯。

## 本地备份

`archive/snapshots/momcozy-catalog-20261105/`：

- `products-stable.json` / `.csv` —— 写入飞书的商品行
- `variants-stable.json` / `.csv` —— 写入飞书的 SKU 行
- `products-body-html-stable.json` —— 描述 HTML 原文
- `products-options-stable.json` —— 选项结构
- `products_raw.json` —— 采集原始响应
- `catalog_normalized.json` —— 采集阶段归一化结果

字段口径与飞书侧一一对应，可从 JSON 直接重建表。

## 重跑

```bash
python3 -I scripts/momcozy-catalog-push-feishu.py --snapshot-dir /path/to/approved-snapshot
python3 -I scripts/momcozy-catalog-push-feishu.py --snapshot-dir /path/to/approved-snapshot --variants-only
python3 -I scripts/momcozy-catalog-push-feishu.py --snapshot-dir /path/to/approved-snapshot --skip-products 411 --skip-variants 2222
```

以上仅离线预览，不读取飞书凭据。经授权的真实写入须显式加 `--apply --base-token "$BASE_TOKEN"`，并按所选数据提供 `--product-table "$PRODUCT_TABLE"`、`--variant-table "$VARIANT_TABLE"`。目标标识由操作者从已授权配置取得。

脚本不去重；批次失败或超时后先对账确认已成功范围，再决定续跑，不能盲目重跑或先清表。

## 工具配置

`lark-cli`（`npm i -g @larksuite/cli`）已配置应用身份 `cli_aa6334b51bb81d24`，并以用户身份 `周健` 完成授权。写 Base 需要 user 身份；bot 身份没有该 Base 的权限。

## Listing 审计（2026-11-05 追加）

### 改写历史修正

此前认知为「用 Listing Agent 审了 54 个 A 类」实际是：

| 项 | 实际 |
|---|---|
| `listing_packs_A.json` | 54 个，全部 tier A（占 tier A 的 66%） |
| tier A 总数 | 82 个，另有 28 个从未处理 |
| `listing_packs_B.json` | 34 个（tier A 19 + tier B 15） |
| 已改写合计 | 88 个 |
| 从未进入任何改写流程 | 323 / 411 |

54 是「tier-A 生成改写稿」的数量，不是审计范围，也不是 A 类的全部。

### 引擎修正：渠道感知

`mas.inspector.checks.audit()` 新增 `channel_prefix` 参数（默认 `"aibobo-"`，保持原行为）。主站审计传 `None`，关闭两条只对渠道站成立的规则：

- `handle_no_channel_prefix` —— 要求 handle 带 `aibobo-` 前缀防撞 URL。momcozy.com 就是主站，411 个 handle 无一带前缀，套用是 100% 误报。
- `tags_chinese` —— 「中文标签在英文站不可读」。主站后台标签本来就是中文运营口径。

修正后平均分从 49.0（含误报）变成 83.8。

### 全量审计结果

411 个商品，平均分 83.8，中位 87，满分 36 个，低于 60 分 18 个。

| 问题 | 命中 | 占比 |
|---|---|---|
| `variant_placeholder` 变体未建结构 | 173 | 42.1% |
| `compare_at_equals_price` 划线价等于售价 | 166 | 40.4% |
| `type_title_mismatch` 类目词不在标题 | 163 | 39.7% |
| `flat_price` 多变体同价 | 128 | 31.1% |
| `desc_thin_for_price` 高价缺描述 | 111 | 27.0% |
| `type_missing` 无类目 | 38 | 9.2% |

合规侧：`block:required` 85 个（20.7%）、`block:claim` 34 个（8.3%）、`block:media` 17 个（4.1%）。合规阻断非零的商品 98 个。

### 优先级口径

`inspector` 的 `high` 不等于 P0。映射规则：

- `sku_duplicate` → P0（库存系统会把两个变体当一件货）
- `desc_thin_for_price` → P1（转化问题，不是错信息）
- 合规阻断 > 0 → P0（买家能看到违规宣称或商品残缺）
- 工作流自评的 `extra_issues` 未进对抗校验，最多提到 P1

最终：P0 108、P1 188、P2 87、P3 28。

### 建议生成策略

304 个商品无正文（纯文本 ≤5 字），对它们逐个生成建议必然重复，用模板化行动项。107 个有正文的逐个生成具体改写建议，其中 70 条经对抗式校验，69 条确认。

### 新增字段

商品表新增 9 个字段（现有 28 个）：`审计分`、`问题数`、`高危数`、`合规阻断`、`合规警告`、`主要问题`、`改善建议`、`问题清单`、`优先级`。

`优先级` 是单选（P0/P1/P2/P3），可直接做看板分组。

### 归档

`archive/snapshots/momcozy-audit-20261105/`：`audit-full-stable.json`（规则层全量）、`diagnosis-fields-stable.json`（模板建议）、`diagnosis-merged-stable.json`（合并后写入飞书的行）。

---

# 字段治理（2026-11-05 第二轮）

Base 今后作为商品主数据使用，对 39 个字段（商品 29 + SKU 10）做了一次完整治理：类型、描述、口径三项。

## 治理结果

| 项 | 治理前 | 治理后 |
|---|---|---|
| 字段数 | 27 | 29（新增 审计时间、审计批次） |
| 有字段描述 | 0 / 27 | 39 / 39 |
| 类型错误的字段 | 4 | 0 |
| 口径表 | 无 | 2 张，各 39 行 |

## 类型变更

| 字段 | 原 | 现 | 影响 |
|---|---|---|---|
| 类目 | text | 单选 44 值 | 411 条，75 条重写 |
| 素材等级 | text | 单选 4 值 | 411 条，无损失 |
| 改写状态 | text | 单选 4 值 | 411 条，无损失 |
| 标签 | text → 多选 | **回退为 text** | 见下方事故 |

`描述正文` 保持 text：飞书 text 类型只有 plain/phone/url/email/barcode 五种 style，没有多行选项。早前判断它是「应为多行文本」是错的。

## 事故：标签转多选失败并清空 364 条

`标签` 有 143 个值。转多选时提交 143 个 options，**平台静默截断到 50 个**，导致选项名不匹配的 364 条记录标签被清空。

- 根因：飞书 select 字段的 options 上限是 **50**。新建和更新测试均确认。
- 恢复：从 `pre-governance/feishu-before.ndjson` 全量重写，411/411 完全一致，0 处差异。
- 结论：143 个标签值**无法**放进多选字段。当前保持 text + `、` 分隔。若将来要转多选，必须先做标签归并到 ≤50 个值，或改用关联表。

同类风险：`类目` 转单选时也有 75 条被清空，但那是选项名不匹配（旧值不在新 options 里），按映射重写后恢复。这与标签的截断是两种不同机制，但表现相同 —— **text→select 转换不保留不匹配的值，且不报错**。

## 类目清洗

45 值 → 44 值，影响 75 个商品：

| 原值 | 新值 | 商品数 |
|---|---|---|
| baby care | Baby Care | 54 |
| Belly band | Belly Band | 9 |
| sound machine | Sound Machine | 4 |
| Bunlde | Bundles | 3 |
| Breast pads | Breast Pads | 2 |
| Baby scale | Baby Scale | 1 |
| baby nail | Baby Nail | 1 |
| nursing cup | Nursing Cup | 1 |

`Bunlde` 并入已有的 `Bundles`，是净合并。全量映射写进「字段口径」表的清洗映射列。

## 审计时效

新增 `审计时间`（datetime）与 `审计批次`（text），回填 411 条：`2026-11-05 12:00` / `audit-v1-20261105`。审计字段是时点快照，重跑后靠这两列判断新旧。

## 两张口径表

- `字段口径` `tbl7cRS6c1HNrwbS`（人读）：表名、字段名、当前类型、口径定义、取值范围、数据来源、可写性、校验规则、清洗映射、示例值
- `字段元数据` `tbll96ZXut3zStLk`（机读）：表名、field_id、字段名、API类型、style、可写、派生、必填、口径版本、校验表达式

两表靠 `表名 + 字段名` 关联，39 行对齐，key 无差集。改口径要同时改两张 —— 这是拆表的代价，已知并接受。

## 回退源

`archive/snapshots/momcozy-catalog-20261105/pre-governance/`
- `feishu-before.ndjson` — 411 条商品记录（治理前飞书侧原值）
- `feishu-sku-page1.ndjson` / `page2.ndjson` — 2222 条 SKU 记录
- 本地 JSON/CSV 快照（894 个商品行、2222 个变体行）

治理后验收：非治理字段漂移 **0**，类目 44 值零空值，标签 411/411 与备份一致。

## 遗留

- `划线价 = 售价` 956 条，按决策**保留扣分**（low 3 分），未改判 info。
- `SKU编码` 288 种重复中 277 种是跨商品共用（同款货挂多个 listing，如 `Jelly Strip YN46` 挂 2–4 个商品），属经营事实。口径表已注明，未修改数据。
- `重量g` 1803 个为 0，源数据本就没填，未补。
