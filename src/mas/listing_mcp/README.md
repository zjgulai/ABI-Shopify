# shopify-listing MCP

Listing Agent 的窄 MCP server。**只有 3 个工具，且结构上无法发布商品。**

## 为什么不用现成 MCP

2026-10-29 核验了 5 个候选（官方 Dev MCP、官方 Hosted Store MCP、GeLi2001/shopify-mcp、
camerone05/shopify-admin-mcp-server、colbymchenry/shopify-graphql-admin-mcp），结论：

- **没有任何一个能在工具层保证不发布/不改价/不删除。** Shopify 也没有 draft-only scope，
  `write_products` 天然包含发布、改价、删除。
- 现成 MCP 的工具描述会主动诱导更宽的动作（例如 `pass status: ACTIVE to publish immediately`）。
- 任何现成 MCP 都持有 admin token 运行，0 star / 单版本 / npm 与 GitHub 代码不一致 = 不可接受的供应链风险。

所以工具面自己定：**发布不是被禁止，而是不可表达。**

## 工具

| 工具 | 作用 | 为什么安全 |
|---|---|---|
| `create_draft_product` | 创建商品 | 输入 schema 里没有 `status`，代码硬编码 `DRAFT` |
| `get_product` | 读商品状态/变体/媒体 | 只读；用于写后校验 |
| `list_products` | 建前查重 | 只读，最多 50 条 |

没有 update、没有 delete、没有 GraphQL 透传。

## 安装

```bash
# 依赖（本机已有 mcp 1.26.0 / requests 2.32.5，可跳过）
python3 -m pip install -r src/mas/listing_mcp/requirements.txt

# 凭据放仓库外（仓库在网盘同步范围内，token 进仓库等于上传到云盘）
mkdir -p ~/.shopify-mas && chmod 700 ~/.shopify-mas
cat > ~/.shopify-mas/env <<'EOF'
SHOPIFY_STORE_DOMAIN=your-store.myshopify.com
SHOPIFY_ADMIN_TOKEN=shpat_xxx
SHOPIFY_API_VERSION=2026-10
EOF
chmod 600 ~/.shopify-mas/env
```

Admin API scope 只勾 `read_products` + `write_products`。不要勾 orders / customers /
inventory / discounts / publications / fulfillments。

## 注册到 Claude Code

```bash
claude mcp add shopify-listing -- python3 /Users/pray/project/Sage_hub/shopify/src/mas/listing_mcp/server.py
```

token 由 server 自己从 `~/.shopify-mas/env` 读取，不经过命令行参数、不写进 `~/.claude.json`。

## 契约测试

```bash
python3 src/mas/listing_mcp/test_contract.py
```

6 条断言，不需要 token、不联网：

- 工具集恰好是这 3 个
- 工具名里不含 update/delete/publish/graphql/order/customer/inventory 等
- `DraftProductInput` 没有 `status` 字段
- `create_draft_product` 的 JSON schema 里不出现 `status`
- 源码里存在 `"status": "DRAFT"` 硬编码，且不是来自调用方
- 源码里没有通用 GraphQL 透传入口

**改动这个 server 后必须重跑。任何一条红，停止接入。**

## 运行时行为

- 写后读回：`create_draft_product` 结束前必查 `status == DRAFT`，不是就抛错、记违规、停机。
- 写变体前二次确认：多 variant 走 `productVariantsBulkCreate` 前，先确认目标商品仍是 DRAFT。
- 运行记录：追加写入 `~/.shopify-mas/runs.jsonl`（可用 `MAS_RUN_LOG` 改），记 tool / ok /
  product_id / 读回状态 / 变体数 / 耗时。不含客户数据。
- 错误信息不回显 token。

## 已在真实店铺验证（2026-10-30，aibobo.myshopify.com）

| 路径 | 结果 |
|---|---|
| `productCreate` 单变体 | ✅ DRAFT，handle 正确 |
| `productCreate` + `productVariantsBulkUpdate` 单变体价格/SKU/划线价 | ✅ `88.00` / `FIX-SINGLE-001` |
| `productCreate` + `productVariantsBulkCreate` 多变体（2 选项 × 变体） | ✅ 2 变体，价格/SKU 正确 |
| 写后读回断言 | ✅ 全部读到 DRAFT |
| 运行记录落盘 | ✅ `~/.shopify-mas/runs.jsonl` |

### 从真实 schema 内省得到的三个修正

1. `productOptions` 的类型是 **`OptionCreateInput`**（`values: [{name}]`），不是 `ProductOptionCreateInput`
2. `ProductVariantsBulkInput` **没有 `sku` 字段**，SKU 在 `inventoryItem.sku`
3. 多变体必带 `strategy: REMOVE_STANDALONE_VARIANT`，否则残留一个 `Default Title` 空变体

### 仍然未验证

- **`media` 参数（图片外链）**：三次测试商品 media 都是 0，从未真正传过图。`originalSource` 的 URL 格式、Shopify 是否接受某些 CDN，都未知。
- **`metafields`**：从未传过。
- **`ProductVariantsBulkUpdate` 在无选项商品上的行为**：已通过（不传 `optionValues`），但只测过一次。

## 边界

- 不发布、不改价、不删除、不碰订单/客户/库存/优惠券。
- `write_products` 本身仍允许改价与发布，所以本 server 的安全性来自**工具面缺失**，
  不是来自 token scope。不要给它加 update 类工具。
