---
title: Shopify MAS 三块 UI 走查审计——分级结论与可执行方案
doc_type: analysis
module: ux-audit
topic: mas-pages-review
status: draft
created: 2026-11-10
updated: 2026-11-10
owner: self
source: ai
---

# 审计范围与证据基线

三块独立 UI，分开取证：

| 块 | 文件 | 审计状态 |
|---|---|---|
| 经营台 SPA | `kb/site/index.html`(551行) + `app.js`(51.9K) | index.html 逐行通读；app.js 仅抽查计数/检索段 |
| 审批控制台 | `src/mas/review/index.html`(641行) | 逐行通读，本轮已修 |
| 汇报呈现层 | `reports/*.html` 7 份 + `docs/architecture/architecture-shopify-abi-mas-panorama-stable.html` | 未审 |

用户画像：一人主导 Momcozy 单店试点的品牌运营负责人，非工程师。严重度按用户损失判定：P0=错误决策/丢数据/任务无法完成/被误导相信错误状态。

# 已修复（P0/P1，2026-11-10 两个子 Agent 完成，均已验证）

## 审批控制台 `src/mas/review/index.html`（+64/−32，备份 ~/.claude/file-history/20261110T2220*_）

1. 【P0】四个巡检渲染器失败态：`!a || !a.ok` 不再静默清空，改 `markPanelFailed()`（:246）写可见失败提示——「零发现」与「零数据」从此可区分（:399/:431/:470/:513）。
2. 【P0】空 `catch(e2..e6){}` 全部显式化，失败面板各写提示（:644-:660）；roster 的 `a.ok===false` 非异常路径同样标记（:643）。
3. 【P0】`decide()` 防重复：请求前禁用该卡全部 `[data-act]`，`finally` 恢复（:592/:605）；成功后 `await loadAll()` 刷新 roster 统计（:601/:626/:665）。
4. 【P0】打回二次确认，含商品标题，注明账本不可撤销（:588）；批准保持无确认。
5. 【P1】三处 `slice` 截断尾部追加「…还有 N 项未显示」（:404/:437/:524）。
6. 【P1】卡片 `.hd` 补 `aria-expanded` 同步（:288）。

语法自检：script 提取后 `node --check` 通过。

## 经营台计数虚报 `kb/site/`（备份 20261110T222343_*）

7. 【P1】index.html:404 写死「检索 1590 个知识块」，实际 `kb_data.js` chunks=795——1590 是 weekly-retro-20261102.md:182 记录的**未来重建预期**（274 docs/1590 chunks），被误写为现状，与部署视图动态计数同屏矛盾。已改为 `<span id="kbChunkCount">` + app.js:899-900 动态填充真实值。
8. 【P1】页脚「25 篇 SOP」实测 sopPlaybooks=26，已改准（:529）。

其余写死数字经实测全部吻合（19 项准备度/10 源/14 节点/21 条结论/7 Skill/5 Agent），未动。

# 遗留方案（P2/P3，未修，按优先级排序）

## P2

1. **审批台外链域名硬编码**（`src/mas/review/index.html:319` `https://aibobo.myshopify.com/admin/products/...`）。[事实] 域名与当前店铺一致——`kb/site/data/mas_snapshot.json` 全部 handle 前缀 `aibobo-`，「Momcozy 单店」指店内 Momcozy 品牌而非 momcozy 域名，故不构成点错后台。[推断] 但换店/多店时静默指错，且无任何报错。方案：提为文件顶部常量 `const STORE_ADMIN_BASE`，将来接后端 `api/agents` 返回的 store 域名。effort S。
2. **审批台无手动刷新与「最后更新时间」**。决定后 `loadAll()` 已刷新，但页面常开会过期（无轮询是正确取舍——单人使用）。方案：header 加「最后更新 HH:MM · 刷新」轻量入口。effort S。
3. **`renderRoster` 空 agents 静默空白**（:562 `innerHTML=''`）。合法空态（零 Agent）与失败不同，但视觉上无任何内容时用户不知道是「还没接 Agent」还是「坏了」。方案：空态渲染一行「尚无 Agent 接入」。effort S。
4. **lightbox 无关闭按钮**（`kb/site/index.html:541`，只能点背景或 Esc——Esc 依赖 shell.js 未确认）。方案：右上角加 × 按钮。effort S。
5. **`.mini-link` 一物两用**（`<a>` 与 `<button>` 共用类，`kb/site/index.html` 79/209/227/241/255/269/358/461）。键盘语义不同（Enter vs Space）、屏幕阅读器角色不同。方案：保持视觉，为 button 变体补 `type="button"`（已有个别有）并统一 focus 样式核对。effort S。
6. **7 处内联 style 绕过设计令牌**（kb/site/index.html 213/323/338/345/379/380/381）。多数已在用 `var(--s*)`，属半迁移状态。方案：沉淀为 2-3 个工具类。effort S，纯一致性。

## P3

7. 侧栏 19 项与 DOM 中 view 顺序错位（侧栏 tech 第 10/config 第 18；DOM tech 第 3/config 第 10）。无用户可感影响（导航靠点击），仅影响源码可维护性。
8. 审批台无 `<meta name="color-scheme">`，暗色系统下表单控件回退不一致。
9. 审批台报告渲染的 `.decided` 时间戳无相对时间（如「3 小时前」），单人场景低频查看，可不做。
10. `reports/` 文件体积 1104 起跃变 3 倍（10.5K→32-38K），是否信息过载未评估——归入未审。

# 未审范围（补审清单）

对应原审计计划中从未启动的 3 个 finder：

- **review-api**：`src/mas/review/app.py`(17.1K) 与前端 fetch 的契约——本轮前端侧失败态已修，但后端返回的 error 结构、并发 decide 的账本写入是否幂等未审。
- **reports-consistency**：`reports/` 7 份 HTML（1104 起体积跃变）+ 架构全景页，呈现一致性、数字与 kb_data 是否漂移。
- **cross-cutting**：三块 UI 的组件一致性对照（按钮/badge/空态/失败态语言是否同一家）——审批台本轮新增的 `markPanelFailed` 样式与经营台的失败态语言需对齐。

另：`kb/site/app.js`(51.9K)/`shell.js`/`app.css`(29.8K)/`tokens.css`/`assets.js` 未逐行审；`kb/site/index.html:49` sbStamp「数据加载中」的失败态未确认。

# 根目录治理违规（只报告，未处置）

- `_kb_content.md` 176.6K 位于根目录（内容型中间产物，应入 tmp/ 或 archive/）
- `.DS_Store` 与 `kb/site/.DS_Store`（应加 .gitignore）
- `reports/` 未列入根目录白名单目录（既有惯例，保持观察）
