#!/usr/bin/env python3
"""把 index.legacy.html（单文件 1001 行）重建成左侧栏 + hash 路由的站点外壳。

保留策略：所有既有 section 原样搬进视图容器，一个 id 都不删。
理由：445 行内联 JS 里 64 个函数用 getElementById(...).innerHTML 直接写入，
删掉任何元素都会让对应函数抛异常。改布局不改结构，是零风险路径。

输入：kb/site/index.legacy.html（一次性基线）
输出：kb/site/index.html
"""

from pathlib import Path
import re

SRC = Path("kb/site/index.legacy.html")
OUT = Path("kb/site/index.html")

# 侧栏：两类分组，每项 = (hash, 中文名, 该视图包含的 section id)
NAV = [
    ("知识库与架构", "", [
        ("command",  "总览",         ["command", "ops"]),
        ("journeys", "经营路径",     ["journeys"]),
        ("tech",     "技术选型",     ["tech"]),
        ("flow",     "流程与节点",   ["arch", "panorama", "tenstep", "flow"]),
        ("caps",     "能力地图",     ["caps"]),
        ("sop",      "SOP 库",       ["sop"]),
        ("growth",   "增长作战",     ["growth"]),
        ("repos",    "工程仓库",     ["repos"]),
        ("risk",     "风控闸",       ["risk"]),
        ("config",   "配置与授权",   ["config"]),
        ("readiness","执行准备度",   ["readiness"]),
        ("evidence", "证据台账",     ["evidence"]),
        ("toolkit",  "工具包",       ["toolkit"]),
        ("kb",       "知识检索",     ["kb"]),
        ("chat",     "DeepSeek 问答", ["chat"]),
        ("road",     "路线图",       ["road"]),
    ]),
    ("Agent 与数据资产", "", [
        ("agents",  "Agent 名册",   ["agents"]),
        ("assets",  "数据资产",     []),   # 新视图
        ("install", "安装与接入",   []),   # 新视图
    ]),
]


ASSETS_VIEW = """
<section><div class="wrap">
  <div class="section-head"><div>
    <div class="eyebrow">Data Assets · 只读快照</div>
    <h2 class="t">Agent 跑出来的东西</h2>
    <p class="lead">这些不是示意图。数据来自 <code>shopifymas</code> 容器的只读接口，
    在每次发布时抓成静态快照。页面不连审批台，也不含 token。</p>
  </div></div>

  <div class="stat-row" id="assetStats"></div>

  <h3 class="sub-h">商品清单（Shopify DRAFT）</h3>
  <div class="asset-toolbar">
    <input id="assetSearch" class="asset-search" placeholder="搜索标题 / SKU / handle…"
           oninput="renderAssetTable()"/>
    <div class="asset-filters" id="assetFilters"></div>
  </div>
  <div class="asset-table-wrap">
    <table class="asset-table" id="assetTable"></table>
  </div>

  <h3 class="sub-h">审计与运行</h3>
  <div class="asset-grid" id="assetReports"></div>

  <h3 class="sub-h">人审决定</h3>
  <div class="asset-grid" id="assetDecisions"></div>

  <p class="asset-note" id="assetStamp"></p>
</div></section>
"""

INSTALL_VIEW = """
<section><div class="wrap">
  <div class="section-head"><div>
    <div class="eyebrow">Install &amp; Connect</div>
    <h2 class="t">接入一个 Agent</h2>
    <p class="lead">每个 Agent 都有明确的能力边界与禁止项。这里给出的是接入命令和权限要求，
    没有一键安装脚本——复制粘贴，你始终知道装了什么。</p>
  </div></div>

  <div class="install-warn">
    <b>先读这一段。</b>所有 Agent 都直接持有 Shopify Admin token 运行。
    T0 只有读权限；T2（Listing）有写权限但工具面里没有 update / delete / publish，
    发布商品仍然只能由人在 Shopify 后台点。
  </div>

  <div id="installList" class="install-list"></div>

  <h3 class="sub-h">统一的凭据位置</h3>
  <pre class="code-block">mkdir -p ~/.shopify-mas &amp;&amp; chmod 700 ~/.shopify-mas
cat &gt; ~/.shopify-mas/env &lt;&lt;'EOF'
SHOPIFY_STORE_DOMAIN=your-store.myshopify.com
SHOPIFY_ADMIN_TOKEN=shpat_xxx
SHOPIFY_API_VERSION=2026-10
EOF
chmod 600 ~/.shopify-mas/env</pre>
  <p class="asset-note">token 不进仓库、不进命令行参数、不写进站点。</p>
</div></section>
"""

def main() -> int:
    raw = SRC.read_text(encoding="utf-8")

    # 1) 抽出原有 body（<body> 之后、最后一个 <script> 之前）
    b = raw.index("<body>") + len("<body>")
    k = raw.rindex("<script>")
    body = raw[b:k]

    # 2) 去掉旧 nav 与移动菜单（它们被侧栏取代）
    body = re.sub(r"<nav>.*?</nav>\s*", "", body, count=1, flags=re.S)
    body = re.sub(r'<div class="mobile-menu".*?</div></div>\s*', "", body, count=1, flags=re.S)

    # 3) 切出 footer，剩下的按 section 边界切片
    fm = re.search(r"<footer>.*?</footer>", body, re.S)
    footer = fm.group(0) if fm else ""
    content = body[:fm.start()] if fm else body

    # 4) 每个顶层块：<header id=...> 或 <section id=...>
    blocks = {}
    pat = re.compile(
        r'(<header[^>]*id="([a-zA-Z0-9_-]+)".*?</header>|<section[^>]*id="([a-zA-Z0-9_-]+)".*?</section>)',
        re.S,
    )
    for m in pat.finditer(content):
        blocks[m.group(2) or m.group(3)] = m.group(1)

    missing = [i for _, _, items in NAV for _, _, ids in items for i in ids if i not in blocks]
    if missing:
        print(f"! 以下 section 没找到：{missing}")
    unused = set(blocks) - {i for _, _, items in NAV for _, _, ids in items for i in ids} - {"stats", "snapshotGrid"}
    if unused:
        print(f"! 未分配视图的 section：{sorted(unused)}")

    # 5) 生成视图容器
    views_html = []
    nav_html = []
    first = True
    for grp_name, grp_sub, items in NAV:
        nav_html.append(f'<div class="sb-group"><div class="sb-group-t">{grp_name}</div>')
        for hid, label, sids in items:
            nav_html.append(
                f'<a class="sb-item" href="#/{hid}" data-view="{hid}">{label}</a>'
            )
            inner = "".join(blocks.get(s, "") for s in sids)
            if hid == "assets":
                inner = ASSETS_VIEW
            elif hid == "install":
                inner = INSTALL_VIEW
            views_html.append(
                f'<div class="view" id="view-{hid}" data-view="{hid}"'
                f'{" hidden" if not first else ""}>{inner}</div>'
            )
            first = False
        nav_html.append("</div>")

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>ABI 智能化独立站</title>
<link rel="icon" href="data:,"/>
<link rel="stylesheet" href="tokens.css"/>
<link rel="stylesheet" href="app.css"/>
<link rel="stylesheet" href="shell.css"/>
<link rel="stylesheet" href="assets.css"/>
</head>
<body>
<div class="shell">
  <aside class="sidebar" id="sidebar">
    <div class="sb-head">
      <div class="logo"><span class="dot"></span><span>ABI 智能化独立站</span></div>
    </div>
    <nav class="sb-nav">
{chr(10).join("      " + n for n in nav_html)}
    </nav>
    <div class="sb-foot">
      <span id="sbStamp" class="sb-stamp">数据快照载入中…</span>
    </div>
  </aside>
  <div class="sb-scrim" id="sbScrim" onclick="toggleSidebar(false)"></div>
  <main class="main">
    <div class="topbar">
      <button class="menu-btn" aria-label="打开导航" onclick="toggleSidebar()">≡</button>
      <div class="crumb" id="crumb">ABI指挥舱 / 总览</div>
    </div>
    <div class="views">
{chr(10).join("      " + v for v in views_html)}
    </div>
    {footer}
  </main>
</div>
<script src="kb_data.js"></script>
<script src="app.js"></script>
<script src="assets.js"></script>
<script src="install.js"></script>
<script src="shell.js"></script>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print(f"写出 {OUT}  ({len(html.splitlines())} 行)")
    print(f"视图 {len(views_html)} 个 / 侧栏项 {sum(len(i) for _,_,i in NAV)} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
