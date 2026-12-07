---
title: ABI 智能化独立站与 MAS 全产品逐页重构优化方案
doc_type: prd
module: product
topic: impeccable-page-refactor
status: stable
created: 2026-11-03
updated: 2026-11-03
owner: self
source: human+ai
---

# ABI 智能化独立站与 MAS 全产品逐页重构优化方案

## 1. 背景与根因诊断（基于 Impeccable 扫描与源码实测）

当前仓库包含 **4 套前端界面资产**（共 24 个页面/视图）：

1. **产品 1 · ABI 经营作战台（`kb/site/index.html`）**：左侧栏 + Hash 路由单页应用，含 **19 个业务视图**（`#/command` 至 `#/install`）。
2. **产品 2 · MAS 上架审批队列与巡检控制台（`src/mas/review/index.html`）**：`:8099` 内部暗色控制台（1 个主队列 + 5 个 Agent 折叠面板）。
3. **产品 3 · 全产品架构全景蓝图（`docs/architecture/architecture-shopify-abi-mas-panorama-stable.html`）**：由 `@rokoai/arch-diagram` 生成的可交互架构页及高清导出图。
4. **产品 4 · 每日项目成果总结页（`reports/Shopify-项目成果总结-*.html`）**：由 `scripts/daily-shopify-achievement-report.sh` 每日生成的 HTML 报告（3 个页面）。

### 1.1 三大核心根因

- **`[事实]` 根因一：Emoji 缺乏构建期清洗边界，污染整条数据链路**
  - `kb/site/kb_data.js` 实测含有 **410 个 emoji 字符（48 个码点）**，分布在 14 个节点 `README.md` 标题、46 篇专题文档正文、53 个 RAG chunk、84/84 个覆盖矩阵单元格（`✅`/`🟡`/`⬜`）、10 条信息源状态、11 条工具选型记录中。
  - `kb/_rag/chunks.jsonl` 另有 **208 处 emoji**（`build_rag.py` 无清洗逻辑）。
  - 渲染层 `kb/site/app.js:51` 硬编码了文档图标，`app.js:75` 的 `coverClass()` 直接依赖 emoji 字符判断样式；`src/mas/review/index.html:238,385` 硬编码了 `✓` / `✕` / `↗`；`kb/site/server.py:63` 在后端问答路径重建 system prompt 时未禁止模型输出 emoji。
- **`[事实]` 根因二：视觉系统属于“半成品绿色 + 模板化 AI 套路（AI Slop）”**
  - `impeccable detect` 机械扫描直接命中的反模式：
    - `gradient-text`（`kb/site/app.css:24` Hero 标题绿到靛蓝渐变文字）；
    - `kicker-above-heading`（全站 **23 处 `.eyebrow`** 小标签压在每个 `h2` 标题正上方，属于 `impeccable` 明令禁止项）；
    - `skipped-heading`（`index.html:59` `<h1>` 后直接跳到 `:70` `<h3>执行状态快照</h3>`，缺失 `<h2>`）；
    - `cramped-padding`（`shell.css:82-89` `.topbar` 子元素贴死底边框）；
    - `low-contrast`（`src/mas/review/index.html:25` `.filters button.on` 白字压 `#5b8cff` 对比度仅 `3.2:1`，低于 WCAG AA `4.5:1`；`reports/Shopify-项目成果总结-20261102.html` 11 处 `#0e9f6e` on `#d9f7e8` 仅 `3.0:1`）；
    - `dark-glow`（`src/mas/review/index.html:108` `.dot.running` 零偏移绿色发光阴影 `0 0 6px`）。
  - **卡片套卡片（Nested Cards）**：全站至少 7 处（`.snapshot > .snap`、`.ops-main > .ops-kpi`、`.journey-detail > .detail-box`、`.config-panel > .deploy-status-card/.auth-stage/.auth-check/.runbook-card`、`#detail > .tsel > .c`、MAS `.roster > .zone > .op`），且所有卡片无差别叠加 `0.5px border + border-radius + box-shadow`。
  - **色彩割裂**：`tokens.css` 中性色仍是冷蓝灰 Radix Slate（`#fcfcfd` / `#60646c`），节点卡是蓝/绿/紫/青/琥珀/藏青 6 色彩虹盘，路线图徽章用 `--indigo`，MAS 审批台用 `#5b8cff` 蓝黑主题，日报 HTML 用 `#2563eb` 皇家蓝。
- **`[事实]` 根因三：单页改侧栏 Hash 路由后，遗留 3 个 P0 级交互阻断 Bug**
  1. **跨视图 `scrollIntoView()` 全部失效（P0）**：`index.html` 与 `app.js` 中 4 个 Hero CTA、9 个 `.mini-link`、6 个 `.lane`、7 个经营路径“询问”、26 个 SOP 卡片的 52 个“检索/询问”按钮，全部调用 `document.getElementById(...).scrollIntoView()` 或 `doSearchWith()` / `askQuery()`。因为目标视图处于 `.view[hidden]`（`display: none`），点击后页面毫无反应，URL hash 也不切换。
  2. **文档弹窗与图片灯箱 DOM 丢失（P0）**：`build_site_shell.py` 生成的新 `kb/site/index.html` 漏掉了 `#modal` / `#mbody` 与 `#lightbox` / `#lbimg` 容器，导致点击任意节点的 132 篇专题文档、README 按钮或架构图直接抛出 `TypeError: Cannot set properties of null (setting 'innerHTML')`。
  3. **数据资产搜索框报错（P0）**：`kb/site/index.html:295` 绑定了 `oninput="renderAssetTable()"`，但 `assets.js` IIFE 内部函数名为 `renderTable` 且未暴露到全局，每次输入均抛 `ReferenceError: renderAssetTable is not defined`。

---

## 2. 全局设计底座重构方案（零 Emoji + 绿色品牌体系 + Impeccable 5 大指令）

### 2.1 全链路零 Emoji 根治方案（Data + Build + Render + Runtime）

| 层级 | 目标文件与行号 | 改造方案 | 验收命令 |
|---|---|---|---|
| **源文件层** | `kb/00..10,90..92/README.md:12`<br/>`kb/_meta/信息源清单.md:12-21`<br/>`kb/_meta/覆盖矩阵.md:5,10,14-27,29`<br/>`kb/90-AI能力地图/*.md` 等 | 1. 14 个节点 `README.md` 标题去掉前缀 emoji；<br/>2. `覆盖矩阵.md` 与 `信息源清单.md` 将 `✅`/`🟡`/`⬜`/`❌` 替换为结构化文字 `已覆盖` / `部分` / `待补` / `未通过`。 | `grep -rnP '[\x{1F000}-\x{1FAFF}\x{2600}-\x{27BF}\x{2B00}-\x{2BFF}]' kb/` 返回 0 行 |
| **构建编译层** | `kb/_build/build_site_data.py:114-124,633-645`<br/>`kb/_build/build_rag.py` | 1. 在 `build_site_data.py` 与 `build_rag.py` 顶部统一接入 `strip_emoji()` 递归清洗函数；<br/>2. 将 `coverageMatrix` 单元格在构建期归一化为枚举 `{state: 'ok'\|'partial'\|'none', label: '已覆盖'\|'部分'\|'待补'}`；<br/>3. 构建末尾加 `assert not EMOJI_RE.search(out_str)` 硬门禁。 | `python3 kb/_build/build_rag.py && python3 kb/_build/build_site_data.py` 零报错通过 |
| **前端渲染层** | `kb/site/app.js:23,51,75`<br/>`src/mas/review/index.html:238,385`<br/>`scripts/daily-shopify-achievement-report.sh` | 1. 删除 `app.js:51` 的文档 emoji，改为纯文本或单色 1.5px 描边内联 SVG；<br/>2. `app.js:75` `coverClass()` 改为枚举匹配；<br/>3. `src/mas/review/index.html:385` 将 `✓`/`✕` 改为 `<span class="mark keep">保留</span>` / `<span class="mark remove">移除</span>`；<br/>4. `esc()` 内置 `stripEmoji()` 兜底。 | 渲染后 DOM 全量扫描 0 emoji |
| **大模型运行时** | `kb/site/app.js:447,450,461`<br/>`kb/site/server.py:63,72` | 在前端直连与后端 `server.py` 的 system prompt 中同时追加“严禁输出任何 emoji 表情符号”，并在返回写入 `textContent` 前过 `stripEmoji()`。 | `/api/chat` 响应 0 emoji |

---

### 2.2 森林绿（Botanical / Forest Emerald）全站品牌色彩体系（`/impeccable colorize` & `/impeccable polish`）

彻底废弃冷调蓝灰（Radix Slate）与五彩斑斓的节点彩虹色（`--indigo`、`--navy`、`--teal`、`--blue`），将中性色向鼠尾草暖绿偏移，主色定为高对比森林绿，语义色统一控制在同一明度与色温下。

#### A. 浅色主站 `kb/site/tokens.css` 完整 Token 替换表

```css
:root {
  /* 1. 鼠尾草暖绿中性阶（Sage-tinted Neutrals） */
  --bg:             #fafbf8;  /* 页面画布底色：微暖植物白 */
  --bg-subtle:      #f2f5ef;  /* 分区/侧栏/表头底色 */
  --surface:        #e7ede3;  /* 控件/标签浅底 */
  --surface-hover:  #dce5d7;  /* 悬停态 */
  --surface-active: #cfdcc8;  /* 选中态 */

  --border-subtle:  #dce3d7;  /* 内部 hairline 分隔线 */
  --border:         #c6d1bf;  /* 容器外边框 */
  --border-strong:  #9fb096;  /* 强调/悬停边框 */

  --card-white:     #ffffff;
  --code-bg:        #111c15;  /* 深林墨绿代码块底 */
  --code-fg:        #e6efe8;  /* 14.2:1 对比度 */

  --text:           #142218;  /* 森林墨黑正文（压 --bg 15.6:1） */
  --text-subtle:    #526356;  /* 次要文字（压 --bg 5.8:1，压 --surface 4.7:1） */
  --text-muted:     #526356;

  /* 2. 森林绿主品牌阶（Forest Emerald Brand） */
  --accent:         #1b6b47;  /* 主按钮实心底（压白字 6.48:1，彻底解决 hover 低对比） */
  --accent-hover:   #124d33;  /* 悬停深林绿（压白字 9.85:1） */
  --accent-text:    #165e3e;  /* 浅底上的品牌文字/链接（压 --bg 7.45:1） */
  --accent-on-bg:   #0f3d28;  /* 浅绿底上的高对比文字（压 --accent-bg 10.6:1） */
  --accent-bg:      #e2f1e8;  /* 浅绿高亮底 */
  --accent-border:  #88b99a;  /* 品牌描边 */

  /* 3. 同轴六阶绿色节点组（替代原蓝/紫/青/琥珀彩虹节点） */
  --node-1-bg: #e2f1e8; --node-1-line: #88b99a; --node-1-solid: #14593b; /* 00-01 战略/选品：深翠绿 */
  --node-2-bg: #e6f2e6; --node-2-line: #94bf97; --node-2-solid: #1f6642; /* 02-04 建站/上架/素材：森林绿 */
  --node-3-bg: #ebf3e6; --node-3-line: #a3c493; --node-3-solid: #2d6e3e; /* 05-06 营销/转化：苔藓绿 */
  --node-4-bg: #e4f1ee; --node-4-line: #8ebcb2; --node-4-solid: #1d6459; /* 07-09 数据/履约/会员：松石绿 */
  --node-5-bg: #eff2e2; --node-5-line: #b8c28c; --node-5-solid: #4d6628; /* 10 自动化编排：橄榄绿 */
  --node-6-bg: #eaeeea; --node-6-line: #a7b5a9; --node-6-solid: #2b4233; /* 90-92 横切治理：冷杉灰绿 */

  /* 4. 语义状态色（仅用于真实状态，绝不作装饰） */
  --warn:          #b7791f; --warn-text:   #85550f; --warn-on-bg:   #452d0b; --warn-bg:   #f7eed8; --warn-border:   #dec082;
  --danger:        #b4433a; --danger-text: #993129; --danger-on-bg: #4a1713; --danger-bg: #f9e6e4; --danger-border: #dfa39d;
  --info:          #246359; --info-text:   #1d574e; --info-on-bg:   #0f302b; --info-bg:   #e1efec; --info-border:   #93bdb5;

  /* 5. 侧栏与遮罩 */
  --nav-bg:        #f2f5ef; --nav-surface: #e7ede3; --nav-hover: #dce5d7; --nav-active: #cfdcc8;
  --nav-text:      #142218; --nav-text-dim:#526356; --nav-text-hi: #0a140d; --nav-border: #dce3d7;
  --overlay:       rgba(12, 26, 18, 0.62);
  --overlay-strong:rgba(8, 18, 12, 0.90);
  --scrim:         rgba(20, 34, 24, 0.42);
}
```

#### B. 深色审批台 `src/mas/review/index.html` 完整 Token 替换表

将 `#5b8cff` 蓝黑主题统一为深色森林绿控制台（Dark Forest Console），消除 `3.2:1` 低对比度与 `dark-glow`：

```css
:root {
  --bg:         #0b130e;  /* 深林夜色画布 */
  --panel:      #111c15;  /* 一级面板底色 */
  --panel-sub:  #0e1711;  /* 二级内嵌底色（替代硬编码 #12151b） */
  --line:       #223328;  /* 森林暗绿分隔线 */
  --ink:        #e6efe8;  /* 主文字（14.8:1） */
  --dim:        #8da394;  /* 次要文字（5.9:1） */
  --ok:         #4cc38a;  /* 通过/运行中 */
  --warn:       #dfa646;  /* 警告 */
  --bad:        #e56b5f;  /* 阻断/打回 */
  --accent:     #1f7a54;  /* 实心选中按钮底（配 #fff 白字对比度 5.3:1，通过 AA） */
  --accent-ink: #72cf9f;  /* 暗底上的链接与高亮文字（压 --panel 对比度 8.9:1） */
}
```

#### C. 静态架构图调色板 `kb/_build/diag_common.py` 与日报模板同步

- 更新 `diag_common.py:14-17` 常量为上述森林绿体系，并在脚本尾部直接同步输出到 `kb/site/assets/architecture.png` 与 `panorama.png`。
- 更新 `scripts/daily-shopify-achievement-report.sh` 提示词中的 CSS 模板：去掉 `#2563eb` 蓝紫渐变头、去掉 `.side-tab` 的 `border-left: 4px`，将 `#0e9f6e` 低对比绿字替换为 `#124d33` on `#e2f1e8`（`10.6:1`）。

---

### 2.3 五大 Impeccable 维度全局准则

1. **`/impeccable typeset`（字体与字阶重建）**
   - 废除 `12/14/21px` 三档折叠与 `--fs-xl: var(--fs-lg)` 假别名，建立 **6 档角色字阶**：
     - `--fs-display: clamp(28px, 3.6vw, 36px)`（仅用于 `#/command` Hero 主标题 `h1`，`line-height: 1.18`，`text-wrap: balance`）
     - `--fs-xl: 22px`（各视图主标题 `h1`/`h2.t`，`line-height: 1.28`，`font-weight: 600`）
     - `--fs-lg: 18px`（一级面板标题，如“执行状态快照”、Modal 文档标题）
     - `--fs-md: 16px`（所有卡片标题 `h3`，彻底与 `14px` 正文拉开层级）
     - `--fs-sm: 14px`（正文、导航、输入框、列表项，`line-height: 1.65`，正文行宽锁定 `36em–42em`）
     - `--fs-xs: 12px`（仅限表头、胶囊状态码、时间戳，严禁用于大段说明正文）
     - `--fs-metric: 28px`（KPI 与统计大数字，全局强制 `font-variant-numeric: tabular-nums`）
   - **修复标题跳级**：`#/command` 的 `<div class="snapshot"><h3>` 改为 `<h2>`；`#ops` 区块补齐 `<h2 class="t">经营看板</h2>`；`.step h4` 与 `.ph h4` 改为 `<h3>`；MAS 审批台商品卡内的 `<h3>图片/描述/变体</h3>` 改为 `<p class="field-label">`（取消中文 `uppercase` 与正字距）。

2. **`/impeccable distill`（砍除冗余与 AI 装饰套路）**
   - **全局砍掉 23 个 `.eyebrow`**：所有标题上方的 12px 灰色小标签全部删除，让标题自己说话。
   - **全局砍掉静态卡片阴影與悬浮位移**：`--shadow-sm` 设为 `none`，所有流内卡片仅靠背景色差（`--bg-subtle` 分区上的 `--card-white` 或 `1px solid var(--border)`）确立边界；删除 `.step:hover`、`.node:hover` 的 `translateY(-3px)`，改为 `150ms` 边框色切换 `border-color: var(--accent)`。
   - **全局砍掉渐变字与装饰渐变**：删除 `.hero h1 .g` 的 `background-clip: text`；删除 `#chatlog`、`.npc`、`.a-thumb-empty` 的渐变背景；删除 MAS `.dot.running` 的发光阴影与 `header` 毛玻璃。
   - **全局收敛免责声明**：将散落在 `#/config`（6 处）、`#/readiness`、`#/evidence`、`#/chat`、`#/install`、`footer` 的“不登录 Shopify / 不保存密钥 / 写入需人审”合并为侧栏底部或顶栏右侧的 **1 条全局安全边界条（Boundary Bar）**，各视图内删除重复说教。

3. **`/impeccable layout`（消除卡套卡与网格失衡）**
   - **严禁卡片套卡片（Card-in-Card Ban）**：建立 **Section（无框分区）→ Panel（带框容器，最多一层）→ Row/Item（无框，仅用 `border-top: 1px solid var(--border-subtle)` 分隔）** 三级结构。
   - 将以下 7 处内层子卡全部拍平为无框分隔行或 `<dl>` 定义列表：
     1. `#/command`：`.snapshot` 内的 `.snap`
     2. `#/command`：`.ops-main` 内的 `.ops-kpi`
     3. `#/journeys` & `#/tech`：`.journey-detail` / `.tech-detail` 内的 `.detail-box`
     4. `#/flow`：`#detail` 内的 `.tsel .c`
     5. `#/config`：`.config-panel` 内的 `.deploy-status-card`、`.auth-stage`、`.auth-check`、`.runbook-card`
     6. `src/mas/review/index.html`：`.card` 内的 `.desc` / `.find`
     7. `src/mas/review/index.html`：`.roster` 内的 `.zone > .op`
   - **侧栏导航重分组（19 项从 2 组拆为 4 组）**：
     - 组 1 `经营与增长`：总览（`#/command`）、经营路径（`#/journeys`）、增长作战（`#/growth`）、路线图（`#/road`）
     - 组 2 `流程与知识`：流程与节点（`#/flow`）、SOP 库（`#/sop`）、能力地图（`#/caps`）、知识检索（`#/kb`）、问答助手（`#/chat`）
     - 组 3 `技术与风控`：技术选型（`#/tech`）、工程仓库（`#/repos`）、风控闸（`#/risk`）、执行准备度（`#/readiness`）、证据台账（`#/evidence`）
     - 组 4 `智能体与资产`：Agent 名册（`#/agents`）、数据资产（`#/assets`）、安装与接入（`#/install`）、配置与授权（`#/config`）、工具包（`#/toolkit`）

4. **`/impeccable polish`（P0 交互修复、A11y 与状态闭环）**
   - 全部跨视图跳转改为原生 `<a href="#/...">` 或统一路由函数 `go(view, callback)`；
   - 补齐 `#modal` 与 `#lightbox` DOM 容器并支持 `Esc` 关闭与焦点归还；
   - 修复 `assets.js` 搜索框事件绑定；
   - 状态枚举收敛为 5 个视觉语义档（`ok` 已就绪、`live` 已上线、`warn` 待授权/人审、`bad` 阻断、`mute` 规划中/待补）。

---

## 3. 逐页（24 个视图/页面）重构优化清单

### 第一部分：`kb/site` 经营作战台（19 个视图 + 全局 Shell）

#### 00. 全局外壳（Sidebar + Topbar + Footer + Overlays）
- **文件与行号**：`kb/site/index.html:14-53,338-350`、`kb/site/shell.css:1-112`、`kb/site/shell.js:1-81`
- **问题诊断（Critique）**：
  1. `.topbar` 高度写死 `48px` 且垂直 `padding: 0`，触发 `cramped-padding`；
  2. 侧栏 16+3 严重失衡，激活态只有灰底无品牌锚点，且缺 `aria-current="page"`；
  3. 缺失 `#modal` 和 `#lightbox` 节点，导致全站弹窗崩溃。
- **重构动作**：
  - **Layout**：`.topbar` 改为 `min-height: 52px; padding: var(--s2) max(var(--s5), calc((100% - 1180px)/2))`；侧栏重构为上述 4 个语义分组（每组 4–5 项），`.sb-item` 垂直内边距提至 `8px`，激活态加左侧品牌竖线 `box-shadow: inset 3px 0 0 var(--accent)`。
  - **Polish**：在 `</main>` 后补回 `#modal` 与 `#lightbox`；`shell.js` 切换视图时设置 `aria-current="page"`，并将未知 hash 归一到 `#/command`。

---

#### 视图 01：`#/command`（总览）
- **文件与行号**：`kb/site/index.html:55-81`、`kb/site/app.js:30-33,78-91`、`kb/site/app.css:22-45,93-102`
- **问题诊断（Critique）**：
  1. **P0 死链**：4 个 Hero CTA 按钮、1 个“来源覆盖 →”、6 个 `.lane` 卡片全部调用 `scrollIntoView()`，点击无反应；
  2. **AI Slop**：Hero 标题绿到蓝紫渐变字（`gradient-text`）、双径向渐变背景、2 个 `.eyebrow`、`<h1/>` 直接跳 `<h3/>`（`skipped-heading`）；
  3. **信息过载与卡套卡**：右侧 `.snapshot` 塞入 **17 张 `.snap` 子卡**，把首屏撑到 `1358px` 高，左侧留白 `905px`；下方 `#ops` 的两张 `.ops-main` 大卡写满内部构建日志式说明，挡在 6 个核心入口 `.lane` 之前。
- **重构动作**：
  - **Distill**：
    - 删除 2 个 `.eyebrow`；
    - Hero 右侧“执行状态快照”从 17 项精简为 **4 项核心门禁指标**（本地知识库、RAG/KG 引擎、MAS 5 生产 Agent、T7 测试店门禁），其余 13 项 Loop 细项归入 `#/readiness`；
    - Hero CTA 从 4 个砍为 2 个（主按钮 `<a class="btn" href="#/journeys">选择经营路径</a>` + 次按钮 `<a class="btn ghost" href="#/flow">查看全产品架构</a>`）；
    - 删除 `#ops` 中两张冗余的 `.ops-main` 说明卡，将 4 个统计数字合并进 Hero 底部指标带，让 6 个核心工作台入口（`.lane`）直接上提至首屏可见。
  - **Layout**：`.snapshot` 内的 4 项改为无边框 `<dl>` 分隔行（消除卡套卡）；`.command-grid` 改为 `align-items: start`，首屏高度控制在 `520px` 以内。
  - **Typeset**：Hero `h1` 使用 `--fs-display`（纯色 `--text`，品牌词用实色 `--accent-text`），`<div class="snapshot"><h3>` 改为 `<h2>`，`#ops` 补 `<h2 class="t">核心作业模块</h2>`。
  - **Polish**：6 个 `.lane` 改为 `<a class="lane" href="#/...">`，补齐键盘焦点环。

---

#### 视图 02：`#/journeys`（经营路径）
- **文件与行号**：`kb/site/index.html:82-89`、`kb/site/app.js:55-63`、`kb/site/app.css:103-117`
- **问题诊断（Critique）**：
  1. 卡片内已经打印了 `outputs` 前 3 项，下方 `#journeyDetail` 又重复打印一遍；
  2. 卡片本身可点击，内部又放一个同功能的“进入路径”按钮；
  3. 页面初始默认展开第 1 条详情，但第一张卡片没有任何选中态（`.is-active`），看不出当前详情属于谁；
  4. “查看授权状态 →”与“询问此路径”按钮点击失效（跨视图 `scrollIntoView`）。
- **重构动作**：
  - **Distill**：删除 `.eyebrow`；删除卡片内的 `outputs` 预览行和多余的“进入路径”按钮。
  - **Layout**：改为**左列表（`340px`）+ 右侧粘性详情面板（`1fr`）**的主从双栏工作台（Master-Detail Layout），不再让用户在卡片网格与底部详情之间上下折返滚动；右侧详情内的 4 个 `.detail-box` 去掉外框和浅底，改为 `2×2` hairline 分隔区（消除卡套卡）。
  - **Typeset**：路径卡标题升至 `16px`，详情区标题升至 `18px`。
  - **Polish**：为当前激活卡片增加 `.is-active`（左侧 `3px` 森林绿条 + `--accent-bg` 浅绿底 + `aria-selected="true"`）；修复“查看授权状态”与“询问此路径”的 Hash 路由跳转。

---

#### 视图 03：`#/tech`（技术选型）
- **文件与行号**：`kb/site/index.html:90-108`、`kb/site/app.js:65-70`、`kb/site/app.css:118-123`
- **问题诊断（Critique）**：
  1. 左侧 `.decision-panel` 用 6 个 checkbox 做过滤，无匹配计数、无重置按钮，勾选后右侧详情会自动跳变但无选中高亮；
  2. 6 张 `.tech-card` 挤在 `2` 列窄格里，下方 `.tech-detail` 又是套了 4 个 `.detail-box` 子卡的卡中卡。
- **重构动作**：
  - **Distill**：删除 `.eyebrow` 与复述标题的 `.lead`。
  - **Layout**：将左侧 6 个 checkbox 改为顶部横向单选/多选筛选胶囊条（与 `#/journeys` 筛选器统一组件），腾出整宽做**左路线卡片列表 + 右粘性架构决策卡**；消除 `.tech-detail > .detail-box` 卡套卡。
  - **Typeset & Polish**：卡片补 `.is-active` 选中态；`repoRefs` 用 `ui-monospace` 代码标签展示。

---

#### 视图 04：`#/flow`（流程与节点）
- **文件与行号**：`kb/site/index.html:109-126`、`kb/site/app.js:1-2,35-53,170-173`、`kb/site/app.css:52-87`
- **问题诊断（Critique）**：
  1. **P0 崩溃**：点击两张架构图、14 个节点中的专题文档 chip（带 `📄` emoji）或“查看完整文档”全部因缺失 `#modal`/`#lightbox` 抛错崩溃；
  2. **结构堆砌**：一页内垂直堆叠“ABI 总架构”、“全景图”、“AI 开店 10 步”（带空 `<p class="lead"></p>`）、“14 个全流程节点”四个大 Section，页面长达 `3680px`；
  3. **彩虹色污染**：14 个节点使用 `.g-b` / `.g-g` / `.g-i` / `.g-t` / `.g-a` / `.g-n` 六种色相，点击展开的 `#detail .hd` 硬编码 `#2D6CDF` / `#5C6AC4` / `#C98A00`（其中琥珀色配白字对比度仅 `2.95:1`）。
- **重构动作**：
  - **Distill**：
    - 删除 4 个 `.eyebrow` 和 `#tenstep` 的空 `.lead`；
    - 将顶部“全产品架构全景图（新）”与“业务 00→10 闭环图”、“AI 开店 10 步”整合为一个带 **分段切换器（Segmented Tabs：全产品架构全景 / 00→10 业务闭环 / 开店 10 步）** 的画布区，首屏即能看到下方 14 个核心节点！
    - 接入本次新生成的 `docs/architecture/architecture-shopify-abi-mas-panorama-stable.html`（内嵌可交互视图或 `assets/panorama-all-products.png`）。
  - **Layout**：14 个节点从拥挤的 `repeat(6, 1fr)`（排成 6+6+2）改为按 **4 大业务阶段分组**（`00-01 战略与选品`、`02-04 建站与内容`、`05-07 增长与归因`、`08-10 履约与编排` + `90-92 横切底座`）；`#detail` 展开面板内的 `.tsel .c` 去掉边框底色，改为 `2×2` 无框定义列表。
  - **Typeset & Polish**：节点卡换用 `--node-1..6` 同轴森林绿色阶；去掉 `app.js:51` 的 `📄` emoji；修复 `#modal` / `#lightbox` 弹窗。

---

#### 视图 05：`#/caps`（能力地图）
- **文件与行号**：`kb/site/index.html:127-131`、`kb/site/app.js:72`、`kb/site/app.css:89-91`
- **问题诊断（Critique）**：15 个 Shopify 原生 AI 能力被渲染成 15 张只有两行字的同构卡片（能力名 + 支撑节点文本串），既不能点击跳转到对应节点，也没有分类，信息密度极低。
- **重构动作**：
  - **Distill & Layout**：删除 `.eyebrow`；将 15 张碎卡片重构为一张 **结构化能力矩阵表（或按 Storefront / Merchandising / Marketing / Operations 四组分类的列表）**，每项的支撑节点渲染为可点击的路由标签 `<a class="chip" href="#/flow" onclick="selectNode('03')">03 商品上架</a>`。

---

#### 视图 06：`#/sop`（SOP 库）
- **文件与行号**：`kb/site/index.html:132-137`、`kb/site/app.js:138`、`kb/site/app.css:124`
- **问题诊断（Critique）**：
  1. 26 篇 SOP 用 `4` 列窄卡（每列仅 `220px`）平铺成 `2582px` 高的卡片墙；
  2. 每张卡底部都塞了“检索”和“询问”2 个按钮（共 **52 个重复按钮**），且全部因 `scrollIntoView` 失效；
  3. 没有任何按节点或按就绪状态的搜索与筛选器。
- **重构动作**：
  - **Distill**：删除 `.eyebrow`；砍掉卡片上重复的 52 个按钮，改为整行点击预览 SOP 摘要或跳转到对应检索。
  - **Layout**：顶部增加 **搜索框 + 节点/状态筛选胶囊**；主体从 4 列碎卡片改为 **高密度分组列表（按主节点 `00-04` / `05-09` / `10 Loop & T7` / `91-92 风控` 分组）**，每行展示：`SOP 标题 | 适用场景 | 交付物 tags | 关联节点 | 状态 badge`。

---

#### 视图 07：`#/growth`（增长作战）
- **文件与行号**：`kb/site/index.html:138-143`、`kb/site/app.js:93`、`kb/site/app.css:141-144`
- **问题诊断（Critique）**：7 个增长渠道塞在 `4` 列网格（`4+3` 孤儿列），每张卡内堆叠 6 个 `<p><b>...</b></p>` 段落，底部又套一个黄色 `.risk` 小色块（卡中卡），阅读视线支离破碎。
- **重构动作**：
  - **Distill & Layout**：删除 `.eyebrow`；将 4 列窄卡改为 **2 列宽面板（`grid-template-columns: repeat(2, 1fr)`）或渠道对比矩阵表**；卡片内部改用 `<dl class="kv">` 双列对齐（动作 / 输出 / 承接 / 复盘指标 / 节奏 / 风险），去掉 `.risk` 的整块黄底，改用左侧 `2px solid var(--warn)` 竖线强调。
  - **Polish**：右上角“检索证据 →”修复为 `go('kb', ...)`。

---

#### 视图 08：`#/repos`（工程仓库）
- **文件与行号**：`kb/site/index.html:144-149`、`kb/site/app.js:92`、`kb/site/app.css:134-140`
- **问题诊断（Critique）**：
  1. `.repo-grid` 强制 `repeat(5, 1fr)`，在 `1180px` 容器下每列被长仓库名（`Shopify/shopify-app-template-react-router`）撑得宽窄不一（`155px–210px`），文字严重断行；
  2. `.kind` 徽章使用旧藏青色 `--navy`。
- **重构动作**：
  - **Layout**：改为 `grid-template-columns: repeat(auto-fit, minmax(320px, 1fr))`（桌面端 3 列或上下分组表），移除 `min-height: 250px`；仓库名称直接加上 GitHub 外链 `r.url`。
  - **Typeset & Polish**：`.kind` 徽章改为 `--accent-bg` + `--accent-on-bg` 森林绿标签；Commit SHA 与目录统计使用 `ui-monospace` + `tabular-nums`。

---

#### 视图 09：`#/risk`（风控闸）
- **文件与行号**：`kb/site/index.html:150-155`、`kb/site/app.js:137`、`kb/site/app.css:160-162`
- **问题诊断（Critique）**：6 个核心风控闸平铺为普通说明卡，最重要的审批流水线 `dry_run -> preview -> explicit approval -> execute -> audit_log` 被埋在 `12px` 灰色段落里。
- **重构动作**：
  - **Distill & Typeset**：删除 `.eyebrow`；将审查流水线提炼为等宽步骤条（`dry_run → preview → approval → execute → audit_log`），字号升至 `13px`；底部 `来源` 改为可点击跳转的 SOP 链接。

---

#### 视图 10：`#/config`（配置与授权 · T7 授权作战台）
- **文件与行号**：`kb/site/index.html:156-226`、`kb/site/app.js:175-439`、`kb/site/app.css:200-233`
- **问题诊断（Critique）**：
  1. **严重冗余**：一页之内 **6 处重复**“不登录 Shopify / 不保存密钥 / 不直接写店铺”；
  2. **严重卡套卡与超长页面（`4940px`）**：顶部 5 张摘要卡放进 4 列网格（第 5 张孤儿）、5 张发布状态卡放进 `.config-panel` 里的 4 列网格（卡套卡 + 第 5 张孤儿）、6 张 `.auth-stage` 挤在 `repeat(6, 1fr)`（每列仅 `145px`）；
  3. 右侧 `#configOutputs` 一次性平铺 **10 个黑色 `.command-box` + 10 个“复制”按钮**，视觉极度疲劳；
  4. 底部本地证据台账无数据时只渲染一行孤零零的表头。
- **重构动作**：
  - **Distill**：
    - 删除 `.eyebrow` 及 5 处重复免责声明，仅在页头保留 1 条紧凑边界提示；
    - 右侧 10 个 `.command-box` 收拢为 **3 个选项卡（Tab：1. 本机 CLI 命令 / 2. 人审审批文本 / 3. 授权包 JSON）**，页面高度从 `4940px` 直接降至 `~1300px`！
  - **Layout**：
    - 顶部“配置摘要（5 项）”与“线上发布状态（5 项）”合并为顶部 1 个紧凑的双行无框状态栏（Status Strip）；
    - 6 步授权阶段从 6 张窄卡改为 **横向连线步骤条（6-Step Horizontal Stepper）**；
    - “授权前置清单”与“操作剧本”去掉内层子卡边框和底色，改为左清单、右剧本并排两栏。
  - **Polish**：修复“管理 DeepSeek Key →”跳转至 `#/chat`；证据表为空时显示标准空状态行并禁用“导出/清空”按钮。

---

#### 视图 11：`#/readiness`（执行准备度）
- **文件与行号**：`kb/site/index.html:227-232`、`kb/site/app.js:139`、`kb/site/app.css:125-126`、`kb/_build/build_site_data.py:406-426`
- **问题诊断（Critique）**：
  1. 19 张卡片平铺成 `3164px` 高，存在 **17 种不同 status code**，但视觉上只有绿/黄/红 3 色；
  2. 11 张 Loop Engineering 卡片（Loop F–M）每张都重复一模一样的 `forbidden` 列表（`provider call`、`Shopify access`、`external write`、`live send`、`secret capture`、`PII capture`），且 `requires` 直接裸露长路径与英文变量名。
- **重构动作**：
  - **Distill**：提取全页共用的“全局禁止红线”置顶展示一次，各行只展示差异化的前置条件；将 17 种细粒度状态收敛为 **3 大分组折叠区**：
    1. `待外部输入 / 现场授权（6 项，默认展开）`——用户当前真正需要推进的卡点；
    2. `本地就绪 / 已完成准备包（13 项，默认折叠为紧凑表格）`。
  - **Layout & Typeset**：去掉 19 张独立卡片边框，改为分组表格（`能力项 | 当前状态 | 缺失输入/命令 | Runbook`），页面高度从 `3164px` 压缩至 `~900px`；列表项字号从 `12px` 升至 `14px`。

---

#### 视图 12：`#/evidence`（证据台账）
- **文件与行号**：`kb/site/index.html:233-240`、`kb/site/app.js:75,140-148`、`kb/site/app.css:127,166-170`、`kb/_meta/信息源清单.md`、`kb/_meta/覆盖矩阵.md`
- **问题诊断（Critique）**：
  1. **Emoji 重灾区**：信息源表与覆盖矩阵共 94 处 `✅` / `🟡` / `⬜`；
  2. **19 个筛选胶囊刷屏**：`#evidenceFilters` 把 18 个细粒度状态码全部渲染成筛选按钮，占满 3 行；
  3. 页面垂直堆叠两张大表 + 21 张证据卡，高达 `3989px`。
- **重构动作**：
  - **Zero-Emoji**：信息源状态拆分为 `{state, label, detail}`，覆盖矩阵单元格全部改为纯文字胶囊（`<span class="cov-pill ok">已覆盖</span>` / `<span class="cov-pill mid">部分</span>` / `<span class="cov-pill none">待补</span>`）。
  - **Distill & Layout**：将 19 个筛选胶囊收敛为 **4 个核心筛选档**（`全部` / `本地已就绪` / `待授权或输入` / `待外部核验`）；21 条证据卡改为紧凑单列表格（`主张结论 | 验证状态 | 关联节点 | 证据来源`），废除网格边框线，只保留行底 `1px` 分隔线与 `sticky` 表头。

---

#### 视图 13：`#/toolkit`（工具包）
- **文件与行号**：`kb/site/index.html:241-245`、`kb/site/app.js:149`、`kb/site/app.css:171-173`
- **问题诊断（Critique）**：7 个 Skill 排在 4 列网格（`4+3` 留空），名字叫“可执行工具包入口”，但卡片上没有任何可执行按钮或复制命令，且直接把给 AI 看的 `description`（“当用户说……”）原样展示给人类。
- **重构动作**：
  - **Distill & Layout**：改为 **单列/双列行动清单**，每项包含：`Skill 名称 + 关联节点标签`、面向人的功能一句话说明、`claude` 调用示例或路径一键复制按钮、以及跳转到对应节点的链接。

---

#### 视图 14：`#/kb`（知识检索）
- **文件与行号**：`kb/site/index.html:246-254`、`kb/site/app.js:156,440-445`、`kb/site/app.css:175-183`
- **问题诊断（Critique）**：
  1. 搜索框下方直接平铺 **24 个长句预设按钮（`#searchPresets`）**，占满 5 行，把真正的搜索结果区 `#sres` 挤到下方；
  2. 初始未搜索时 `#sres` 完全空白；
  3. 搜索结果中的 Markdown 原文片段含未清洗的 emoji。
- **重构动作**：
  - **Distill & Layout**：`#searchPresets` 精简为 **6 个高频短词标签**（如 `独立站建站`、`Listing 工厂`、`全域归因`、`UCP 接入`、`T7 授权`、`社区风控`），并把 `#sres` 移到预设行上方或紧随搜索框之后；初始展示轻量引导态；检索结果标题升至 `15px`，摘要限制 `65ch` 行宽。

---

#### 视图 15：`#/chat`（DeepSeek 问答）
- **文件与行号**：`kb/site/index.html:255-265`、`kb/site/app.js:157,447-468`、`kb/site/app.css:185-198`
- **问题诊断（Critique）**：
  1. **动线倒置**：用户必须填 DeepSeek API Key 才能提问，但 `#keybox` 却被放在 `340px` 空聊天框和 **24 个预设按钮**的最底部；
  2. `#chatlog` 使用渐变背景，初始欢迎语与输入框 placeholder、下方 24 个预设按钮三次重复同一批问题；
  3. 发送请求期间按钮未禁用，可重复点击。
- **重构动作**：
  - **Layout & Distill**：将 API Key 状态条移至聊天面板**顶部**（未配置时展开输入框，已保存时折叠为一行 `API Key 已就绪（保存在本浏览器） [修改] [清除]`）；预设问题从 24 个精简为 **4 个代表性问题**；删除 `#chatlog` 渐变背景。
  - **Polish**：请求发送中禁用按钮并显示状态；前后端双重拦截回答中的 emoji。

---

#### 视图 16：`#/road`（路线图）
- **文件与行号**：`kb/site/index.html:266-274`、`kb/site/app.js:151-153`、`kb/site/app.css:234-243`
- **问题诊断（Critique）**：
  1. `.road` 与 `.np` 均写死 `grid-template-columns: repeat(4, 1fr)`，但数据只有 `P0 / P1 / P2` **3 项**，导致右侧永远空出 1/4 列；
  2. `P0/P1/P2` 阶段徽章使用蓝紫色 `--indigo`，`.npc` 卡片使用渐变背景；
  3. 当 `contentDebt` 为空时，仍在“内容债”标题下渲染一张写着“P1 已补齐当前内容债”的卡片，语义自相矛盾。
- **重构动作**：
  - **Layout & Distill**：`.road` 与 `.np` 改为 `repeat(3, 1fr)` 三列对齐；当 `contentDebt.length === 0` 时，将“内容债”改为一行绿色达标横幅（`内容债状态：04/08/09 最小专题 SOP 已全部补齐`），不再渲染空卡片；徽章换用 `--accent` 森林绿，删除 `.npc` 渐变。

---

#### 视图 17：`#/agents`（Agent 名册）
- **文件与行号**：`kb/site/index.html:275-280`、`kb/site/app.js:94-136`、`kb/site/app.css:145-157`
- **问题诊断（Critique）**：
  1. 5 个已上线生产 Agent（`src/mas/agents.json`）与 6 个规划态 Agent 共用同一个 `.agent` 卡片模板和 3 列网格，导致“建站就绪度 Agent”（含 8 条 `cannot_do`）把整行拉得极高，而未实现的规划概念却占用了与生产 Agent 相同的视觉体量；
  2. “查看工具包 →”点击失效。
- **重构动作**：
  - **Distill & Layout**：
    - **上区（5 个已上线生产 Agent）**：采用双列深度档案卡（展示 `risk_tier`、输入、产出、`tools`、`scopes`、人审点，并将冗长的 `cannot_do` 收拢为折叠项或紧凑标签）；
    - **下区（6 个规划中 Agent）**：降级为紧凑的 **单表/行式路线图列表**（`Agent 名称 | 规划职责 | 预期输入/输出 | 关联节点`），一眼区分“真正在跑的代码”与“远期规划”。

---

#### 视图 18：`#/assets`（数据资产）
- **文件与行号**：`kb/site/index.html:281-310`、`kb/site/assets.js:1-173`、`kb/site/assets.css:1-63`
- **问题诊断（Critique）**：
  1. **P0 搜索报错**：`oninput="renderAssetTable()"` 抛 `ReferenceError`；
  2. 54 个 DRAFT 商品一次性全量渲染，页面高达 `5118px`，且表头无 `position: sticky`；
  3. 缩略图空态 `.a-thumb-empty` 写了无意义的同色渐变 `linear-gradient(135deg, var(--surface), var(--surface))`。
- **重构动作**：
  - **Polish（P0 修复）**：移除 `index.html:295` 内联 `oninput`，在 `assets.js` 内绑定 `addEventListener('input', ...)`；
  - **Layout & Typeset**：为 `#assetTable thead th` 增加 `position: sticky; top: 52px; z-index: 10`，增加分页或“默认展示 20 条 + 展开全部（54）”；表头“变体 / 图片”明确为“变体数 / 图片数”，价格与数字列强制 `tabular-nums`。

---

#### 视图 19：`#/install`（安装与接入）
- **文件与行号**：`kb/site/index.html:311-336`、`kb/site/install.js:1-79`、`kb/site/assets.css:65-110`
- **问题诊断（Critique）**：
  1. `.code-block` 文字颜色误用 `color: var(--border)`（把浅灰边框色当代码文字色，可读性差）；
  2. `Listing Agent` 的 `T2 可写，不可发布` 被映射为 `.a-pill.bad`（危险红），让核心生产 Agent 看起来像报错故障；
  3. 每个 Agent 的运行命令没有“一键复制”按钮。
- **重构动作**：
  - **Polish & Typeset**：`.code-block` 文字改为 `color: var(--code-fg)`；`T2` 风险等级改为琥珀色受控写标签（`.a-pill.warn`），仅阻断故障使用红色；为每张接入卡的命令块与底部凭据初始化脚本增加“复制命令”按钮；补充 `fetch` 失败时的错误提示态。

---

### 第二部分：MAS 上架审批台与外围页面（5 个页面）

#### 页面 20：`src/mas/review/index.html`（MAS 上架审批队列 `:8099`）
- **文件与行号**：`src/mas/review/index.html:1-512`
- **问题诊断（Critique）**：
  1. **主次倒置（P1）**：DOM 顺序把 5 个 Agent 名册（`#roster`）和 4 个 T0 巡检折叠条（`#audit`、`#seo`、`#dedup`、`#site`）全部排在 `#queue`（待审商品队列）之前，首屏 `670px` 全是折叠条，核心任务“审批商品”被挤出首屏；
  2. **Impeccable Detector 实锤缺陷**：
     - `.filters button.on` 白字压 `#5b8cff` 对比度仅 **`3.2:1`**（不达标）；
     - `.dot.running` 含 `box-shadow: 0 0 6px rgba(61,220,151,.6)`（命中 `dark-glow`）；
     - `.card.done { opacity: .5 }` 把已决卡片所有文字对比度压低到 `2.4:1`；
  3. **Emoji / 符号硬编码**：第 385 行 `✓` / `✕`、第 238 行 `↗`；
  4. **卡套卡与乱字阶**：9 档零散字号（`10.5px–19px`），中文 `h3` 强行 `uppercase + letter-spacing: .06em`，`.roster > .zone > .op` 三层套卡；折叠头均为 `<div onclick>` 无键盘可访问性。
- **重构动作**：
  - **Layout（主任务置顶）**：调整 `<main>` 结构——**第一顺位直接展示 `#queue`（上架审批队列）**；将 `#roster` + `#audit` + `#seo` + `#dedup` + `#site` 整合为队列上方或右侧的 **紧凑标签页（Tabs：待审商品队列 [主] / T0 巡检报告 [4] / Agent 运行名册 [5]）**，首屏第一眼即审商品！
  - **Color & Polish**：应用 2.2 节的深色森林绿 Token（`--accent: #1f7a54` 配白字 `5.3:1`，`--accent-ink: #72cf9f` 配深底 `8.9:1`）；删除 `.dot.running` 的发光阴影；删除 `.card.done` 的 `opacity: .5`（改用暗色边框与“已决”徽章区分）；将 `✓`/`✕` 改为文字标签 `保留`/`移除`。
  - **Typeset & Distill**：字号收敛为 `12 / 13 / 14 / 16 / 20px` 五档；商品卡内的 `<h3>` 改为 `<p class="field-label">`；拍平 `.op`、`.desc`、`.find` 的内嵌卡片边框。

---

#### 页面 21：`docs/architecture/architecture-shopify-abi-mas-panorama-stable.html`（全产品架构全景页）
- **状态**：已使用 `@rokoai/arch-diagram` 完成建模、无头 Chrome 布局自检（0 碰撞、0 交叉、0 溢出）、去除 `✓` 字符并导出 2x PNG 与 Mermaid，下一步直接在 `kb/site/index.html` 的 `#/flow` 视图中作为首屏默认架构图挂载。

---

#### 页面 22–24：`reports/Shopify-项目成果总结-20261031/1101/1102.html` 及生成脚本
- **文件与行号**：`reports/Shopify-项目成果总结-20261031.html`、`20261101.html`、`20261102.html`、`scripts/daily-shopify-achievement-report.sh:25`
- **问题诊断（Critique）**：
  1. 源 Markdown（`reports/*.md`）含 `✅` emoji；
  2. HTML 报告使用 `#2563eb → #1e3a8a` 蓝紫渐变 Hero，且 `impeccable detect` 检出 11 处 `.badge-done`（`#0e9f6e` on `#d9f7e8`）对比度仅 **`3.0:1`**，以及 `.side-tab` `border-left: 4px` 装饰条；
  3. `20261102.html` 与 `20261101.html` 字节完全相同（标题仍停留在 `2026-11-01`）。
- **重构动作**：
  - 修改 `scripts/daily-shopify-achievement-report.sh` 的生成约束与内嵌 CSS 模板：强制零 emoji、切换为森林绿品牌色板（`#142218` / `#1b6b47` / `#e2f1e8`）、修复 `.badge-done` 对比度至 `10.6:1`、去除 `4px` 侧边条，并同步刷新现有 3 份 HTML 与 Markdown 报告。

---

## 4. 分阶段落地执行顺序与验证门禁（Execution Plan）

```text
Phase 1: 数据与构建层净空（Zero-Emoji & Schema 归一化）
  ├─ Step 1.1: 清洗 kb/ 下 Markdown 源文件与 _meta 表格中的 emoji，更新 build_site_data.py 与 build_rag.py
  ├─ Step 1.2: 重建 chunks.jsonl 与 kb_data.js
  └─ Verify 1: 正则扫描 kb_data.js 与 chunks.jsonl 命中 emoji 数为 0；RAG 评测保持 5/5

Phase 2: 森林绿品牌设计系统与全局 Shell 修复（Tokens + Typeset + P0 Polish）
  ├─ Step 2.1: 更新 kb/site/tokens.css（鼠尾草暖绿中性阶 + 森林绿主色 + 6 阶绿色节点 + 6 档字号）
  ├─ Step 2.2: 修复 kb/site/index.html 缺失的 #modal / #lightbox、重构 4 组侧栏、删除全站 23 个 .eyebrow
  ├─ Step 2.3: 修复 app.js / index.html 所有跨视图 scrollIntoView 死链与 assets.js 搜索框 ReferenceError
  └─ Verify 2: 浏览器实测 19 个视图路由切换、弹窗打开、资产搜索 0 控制台报错

Phase 3: 逐视图减法与去卡套卡重构（Distill + Layout）
  ├─ Step 3.1: 重构 #/command（精简 Hero 快照至 4 项、移除冗余 ops-main）、#/journeys & #/tech（主从双栏）
  ├─ Step 3.2: 重构 #/flow（挂载新全产品架构全景图 + 分段切换）、#/sop & #/readiness & #/evidence（去卡片墙改高密度分组表）
  ├─ Step 3.3: 重构 #/config（10 命令块改 3 Tab + 6 步横向 Stepper）、#/kb & #/chat（前置 Key 配置、精简预设至 4-6 个）、#/agents & #/assets & #/install
  └─ Verify 3: 页面平均高度下降 50%+，全站 0 卡套卡、0 静态卡片阴影

Phase 4: MAS 审批台与日报模板统一（Dark Forest Console & Reports）
  ├─ Step 4.1: 重构 src/mas/review/index.html（#queue 置顶、深色森林绿主题、清零 3.2:1 低对比与 dark-glow、去 ✓/✕）
  ├─ Step 4.2: 更新 diag_common.py 重出绿色系架构图，更新 daily-shopify-achievement-report.sh 与 reports/*.html
  └─ Verify 4: 运行 `~/.claude/skills/impeccable/scripts/bin/darwin-arm64/impeccable detect kb/site/ src/mas/review/ reports/` 达到 0 warnings / 0 errors
```
