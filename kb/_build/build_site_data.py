# -*- coding: utf-8 -*-
import json,os,re,glob
EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")
def clean_no_emoji(o):
    if isinstance(o, str):
        return EMOJI_RE.sub("", o)
    if isinstance(o, list):
        return [clean_no_emoji(v) for v in o]
    if isinstance(o, dict):
        return {k: clean_no_emoji(v) for k, v in o.items()}
    return o
KB=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+os.sep
def parse(path):
    t=open(path,encoding="utf-8").read(); meta={}; body=t
    if t.startswith("---"):
        e=t.find("\n---",3); fm=t[3:e]; body=t[e+4:]
        for ln in fm.splitlines():
            m=re.match(r"\s*([A-Za-z_]+):\s*(.*)",ln)
            if m:
                k=m.group(1); v=re.sub(r"\s{2,}#.*$","",m.group(2)).strip()
                if v.startswith("[") and v.endswith("]"): v=[x.strip() for x in v[1:-1].split(",") if x.strip()]
                meta[k]=v
    body=re.sub(r"<!--.*?-->","",body,flags=re.S)
    return meta,body.strip()

def read(path):
    return open(path,encoding="utf-8").read() if os.path.exists(path) else ""

def table_rows(markdown, header_key):
    lines=markdown.splitlines()
    out=[]; active=False; headers=[]
    for ln in lines:
        if not ln.strip().startswith("|"): continue
        cells=[c.strip() for c in ln.strip().strip("|").split("|")]
        if header_key in cells:
            headers=cells; active=True; continue
        if not active: continue
        if all(re.fullmatch(r":?-{2,}:?",c or "") for c in cells): continue
        if len(cells)!=len(headers): continue
        out.append(dict(zip(headers,cells)))
    return out

def load_json(path, default):
    try:
        return json.load(open(path,encoding="utf-8"))
    except Exception:
        return default

def clip(s,n=88):
    s=re.sub(r"\s+"," ",s or "").strip()
    return s[:n-1]+"…" if len(s)>n else s

# nodes
nodes=[]
for d in sorted(glob.glob(KB+"[0-9]*/")):
    p=os.path.join(d,"README.md")
    if not os.path.exists(p): continue
    meta,body=parse(p)
    code=os.path.basename(d.rstrip("/"))
    secs=re.split(r"\n(?=## )",body)
    goal=""; subs=[]
    for s in secs:
        if s.startswith("## 1."): goal=re.sub(r"## 1\..*?\n","",s,1).strip()[:200]
        if s.startswith("## 2."):
            subs=[l.strip("- ").strip() for l in s.splitlines() if l.strip().startswith("- ")]
    docs=[]; doc_sources=[]
    for sub in sorted(glob.glob(os.path.join(d,"*.md"))):
        if os.path.basename(sub)=="README.md" or "(1)" in os.path.basename(sub): continue
        sm,sb=parse(sub)
        if isinstance(sm.get("sources"),list): doc_sources.extend(sm.get("sources"))
        docs.append({"title":sm.get("title",os.path.basename(sub)[:-3]),"md":sb})
    sources=meta.get("sources",[]) if isinstance(meta.get("sources"),list) else []
    for src in doc_sources:
        if src not in sources: sources.append(src)
    nodes.append({"code":code,"num":code[:2],"name":code[2:].lstrip("-"),
        "layer":meta.get("layer",""),"summary":meta.get("summary",""),
        "sources":sources,
        "goal":goal,"subtopics":subs[:8],"docs":docs,"md":body})

# tool selection table
toolsel={}
selpath=KB+"90-AI能力地图/AI工具选型_每节点.md"
if os.path.exists(selpath):
    _,b=parse(selpath)
    for ln in b.splitlines():
        m=re.match(r"\|\s*(\d{2})\s+([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|",ln)
        if m: toolsel[m.group(1)]={"native":m.group(3).strip(),"external":m.group(4).strip(),"accio":m.group(5).strip(),"tip":m.group(6).strip()}

# 10-step
steps=[["1","找产品","Helium 10、Jungle Scout","01"],["2","看市场趋势","Google Trends、Perplexity","01"],
["3","分析竞品","ChatGPT、Claude","01"],["4","写 Listing","ChatGPT、DeepSeek","03"],
["5","多语翻译","DeepL、Gemini","03"],["6","做主图和 A+","Midjourney、Canva、PS","04"],
["7","剪广告影片","CapCut、Runway、Kling","04"],["8","做配音","ElevenLabs","04"],
["9","做音乐/氛围音","Suno","04"],["10","自动化营运","Shopify、Zapier、Make","10"]]

# capabilities from KG
G=json.load(open(KB+"_kg/graph.json",encoding="utf-8"))
lab={e["id"]:e["label"] for e in G["entities"]}
caps={}
for e in G["entities"]:
    if e["type"]=="ShopifyCapability":
        sup=[lab[r["target"]] for r in G["relations"] if r["type"]=="SUPPORTS" and r["source"]==e["id"]]
        caps[e["label"]]=sup
# roadmap
roadmap=[
{"phase":"P0、已收口","when":"P0","items":["T1/T2/T3/T5 已形成本地或生产证据","页脚 10 源 + ABI,站点统计随 RAG/KG 构建动态刷新","代码与知识库已提交并可按 release 目录部署"]},
{"phase":"P1、继续深挖","when":"P1","items":["04/08/09 已补 P1 最小专题 SOP,站点 SOP 库扩展到 12 条","T6 已完成 Ac Hampton #11/#16/#17/#21/#24/#26/#29、跨频道长课/战略访谈/Theme/中文建站/高收入话术识别","中文社媒案例入库 SOP 已就绪,真实抖音/小红书案例仍需帖子正文或截图文字","页面手动录入 DeepSeek API Key 后做真实 provider 问答验收"]},
{"phase":"P2、受控写闭环","when":"P2","items":["T7 测试店授权前置包已落地:本地 preflight + 测试店创建清单 + 人审文本","T7 接 AI-Toolkit/UCP 测试店真实读写仍需用户授权","Shopify 测试店授权 + mutation 预览 + 人审批准","按《全自动运营蓝图》把节点 skill 化、编排化"]},
]
nextplan=[
{"t":"P0、发布收口","d":"本地 KB/RAG/KG/site 已重建;线上使用 BAAI/bge-small-zh-v1.5 + Chroma + Neo4j,服务器不保存 DeepSeek Key。"},
{"t":"P1、内容扩充","d":"04/08/09 最小专题 SOP 已入库;T6 已形成 7 组精选视频萃取,覆盖 AI 建店、履约、长课、CRO、Apps、Theme 和中文建站;中文社媒入库协议已就绪,下一步等真实帖子正文或截图文字。"},
{"t":"P2、自动化闭环","d":"T7 前置包和 Catalog 只读发现执行包已补:先本地 preflight、测试店授权与只读 discovery,再逐次进入 cart/checkout/payment/order gate。"},
]

# source registry + coverage
source_registry=[]
for r in table_rows(read(KB+"_meta/信息源清单.md"),"#"):
    source_registry.append({
        "id":r.get("#",""),"name":r.get("信息源",""),"type":r.get("类型",""),
        "status":r.get("状态",""),"landing":r.get("落点","")
    })
coverage_headers=[]; coverage_rows=[]
cov_md=read(KB+"_meta/覆盖矩阵.md")
for ln in cov_md.splitlines():
    if not ln.strip().startswith("|"): continue
    cells=[c.strip() for c in ln.strip().strip("|").split("|")]
    if cells and cells[0]=="节点":
        coverage_headers=cells[1:]; continue
    if not coverage_headers or all(re.fullmatch(r":?-{2,}:?",c or "") for c in cells): continue
    if len(cells)==len(coverage_headers)+1:
        coverage_rows.append({"node":cells[0],"values":cells[1:]})
coverage_matrix={"headers":coverage_headers,"rows":coverage_rows}

# repo playbooks from P0 structure manifest
p0_manifest=load_json(KB+"_sources/github-shopify-repos/p0_structure_manifest_2026-06-28.json",{})
p0_by_repo={r.get("repo"):r for r in p0_manifest.get("records",[])}
repo_groups=[
    {"kind":"Theme","title":"Liquid Theme 基线","repos":["Shopify/dawn","Shopify/skeleton-theme"],
     "fit":"快速上线 Online Store 2.0 主题、首页/PDP/集合页/政策页结构。",
     "output":"theme_structure_ready / section_schema_check / preview_smoke",
     "boundary":"Theme Store 或生产发布前必须人工确认品牌、版权、支付、物流和政策页。"},
    {"kind":"Hydrogen","title":"Headless Storefront","repos":["Shopify/hydrogen","Shopify/storefront-api-examples"],
     "fit":"需要 React/Storefront API/CMS/高性能内容页和复杂前端体验。",
     "output":"route_map / storefront_api_boundary / seo_cache_e2e_smoke",
     "boundary":"不是简单换主题;必须管理 token、部署、缓存、SEO、监控和回滚。"},
    {"kind":"App Template","title":"Shopify App 自动化","repos":["Shopify/shopify-app-template-react-router","Shopify/shopify-app-template-remix"],
     "fit":"要把 Admin API、业务服务、Agent facade 和审批网关做成应用。",
     "output":"app_routes / shopify_adapter / domain_service / audit_log",
     "boundary":"写操作统一 dry_run -> preview -> approval -> execute -> audit_log。"},
    {"kind":"UI Extension","title":"Checkout / Account 扩展","repos":["Shopify/ui-extensions"],
     "fit":"Checkout、客户账户、订单状态等 Shopify host surface 的轻量 CRO。",
     "output":"target_api_version / extension_toml / fixture_test / fallback_plan",
     "boundary":"强版本敏感;必须按 surface、target、api_version 和测试店验收。"},
    {"kind":"CLI / MCP","title":"开发入口与 Agent 接口","repos":["Shopify/cli","Shopify/dev-mcp-gemini-cli"],
     "fit":"统一 App、Theme、Hydrogen、Extension 的脚手架、校验和 Dev MCP 接入。",
     "output":"command_boundary / dev_mcp_setup / test_store_only_plan",
     "boundary":"CLI 认证后可能触发远端操作;Dev MCP 不等于生产 Admin 写权限。"},
]
repo_playbooks=[]
for g in repo_groups:
    records=[]
    for repo in g["repos"]:
        r=p0_by_repo.get(repo,{})
        records.append({
            "repo":repo,"url":r.get("url","https://github.com/"+repo),
            "head":r.get("head_sha_prefix",""),"branch":r.get("branch",""),
            "files":r.get("file_count",0),
            "topDirs":[f"{a}({b})" for a,b in r.get("top_counts",[])[:5]],
            "keyFiles":r.get("key_files",[])[:6],
            "tomlCount":len(r.get("shopify_tomls",[])),
            "testDirs":r.get("test_dirs",[])[:4]
        })
    repo_playbooks.append({**g,"records":records})

growth_playbooks=[
    {"channel":"SEO / GEO","stage":"长期资产","action":"关键词、首页结构、FAQ/博客、内链、GSC 监控","output":"seo_backlog / home_keyword_map / schema_markup_draft","handoff":"06 HOME 页承接 + 07 GSC 复盘","metrics":["impressions","clicks","query_group","landing_page"],"cadence":"周复盘","risk":"规则时效性 needs_external_verification","source":"05/06 platform-operations-wiki"},
    {"channel":"Meta / Google Ads","stage":"冷启动与放量","action":"素材语义分层、小预算测试、否词/受众/落地页联动","output":"creative_test_plan / search_campaign_draft","handoff":"04 素材 + 06 落地页 + 07 归因","metrics":["spend","ctr","cpa","roas","asset_tag"],"cadence":"日监控/周复盘","risk":"预算、宣称、素材授权必须人审","source":"05/07/91 platform-operations-wiki"},
    {"channel":"Reddit GEO","stage":"信任问答","action":"选择真实问题帖,写中立完整回答,披露品牌关联","output":"reddit_answer_brief","handoff":"05 社区内容 + 91 风控","metrics":["thread_quality","brand_search_lift","referral_clicks"],"cadence":"发帖前核验/周复盘","risk":"社区规则与隐藏推广高风险","source":"05/91 platform-operations-wiki"},
    {"channel":"YouTube / PR","stage":"高信任解释","action":"红人筛选、PR pitch、样品、返稿和媒体外链","output":"youtube_creator_list / pr_outreach_queue","handoff":"04 素材复用 + 05 引流","metrics":["creator_fit","reply_rate","published_assets","referral_orders"],"cadence":"双周推进","risk":"联系信息、价格、频道状态需实时核验","source":"05/91 platform-operations-wiki"},
    {"channel":"KOL / UGC","stage":"内容供给","action":"候选池、邀约、寄样、授权、返稿、素材复用","output":"creator_pipeline / ugc_asset_register","handoff":"04 素材库 + 06 PDP 信任区","metrics":["asset_count","ad_usage_allowed","creator_orders","ugc_reuse_rate"],"cadence":"周入库/周授权复核","risk":"自然发布授权不自动等于广告/官网授权","source":"05/91/92 platform-operations-wiki"},
    {"channel":"Affiliate / Creator Store Front","stage":"长期分销","action":"专属页面、链接、折扣码、佣金、订单归因","output":"affiliate_storefront_plan","handoff":"05 增长 + 07 creator_id 归因","metrics":["creator_id_orders","coupon_orders","commission_roi","refund_rate"],"cadence":"周结算/月复盘","risk":"佣金、折扣和 Cookie 规则必须透明记录","source":"05/07 platform-operations-wiki"},
    {"channel":"Deal / 大促","stage":"爆发与清货","action":"预热、爆发、返场;库存/客服/预算联动","output":"promotion_war_room_plan","handoff":"08 库存 + 09 客服 + 07 复盘","metrics":["stock_guard","orders","refund_rate","support_load"],"cadence":"活动前/中/后三段复盘","risk":"虚假折扣、虚假原价、退款压力和品牌伤害","source":"00/05/92 platform-operations-wiki"},
]

agent_workflows=[
    {"agent":"市场洞察 Agent","status":"planned","input":"评论、竞品、关键词、趋势、社媒内容","output":"人群、痛点、卖点、机会缺口","review":"品类方向、合规预检","taskTemplate":"输入品类 brief -> 生成机会矩阵 -> 标记证据等级 -> 交给选品/定位人审","handoff":"选品评分卡 / 战略基线","nodes":["00","01","07"]},
    {"agent":"内容素材 Agent","status":"planned","input":"卖点、场景、渠道规格、历史表现","output":"脚本、图片 brief、视频 brief、素材标签","review":"功效宣称、素材授权","taskTemplate":"读取 PDP 卖点 -> 生成素材 brief -> 产出标签和授权清单 -> 进入素材人审","handoff":"creative_brief / asset_register","nodes":["04","05","91"]},
    {"agent":"红人/联盟 Agent","status":"planned","input":"creator list、粉丝画像、预算、合作记录","output":"红人分层、邀约话术、合作条款草案","review":"佣金、合同、寄样、授权","taskTemplate":"筛选 creator -> 生成邀约 -> 拆佣金/折扣/UTM -> 交给 BD 人审","handoff":"creator_pipeline / affiliate_storefront_plan","nodes":["05","07","92"]},
    {"agent":"SEO/GEO Agent","status":"planned","input":"关键词、GSC、页面结构、FAQ、社区问题","output":"首页 SEO、博客/FAQ、Reddit 回答草案","review":"官方规则、社区规则、品牌披露","taskTemplate":"聚合查询和问题 -> 匹配页面/FAQ -> 生成草稿 -> 标记待外部核验","handoff":"home_keyword_map / reddit_answer_brief","nodes":["05","06","91"]},
    {"agent":"广告诊断 Agent","status":"planned","input":"广告报表、素材标签、落地页、订单","output":"浪费流量、胜出素材、扩量/停投建议","review":"预算、上线、否词和素材替换","taskTemplate":"读取 spend/ROAS/asset_tag -> 找浪费与胜出项 -> 输出预算建议 -> 人审后执行","handoff":"creative_test_matrix / weekly_review","nodes":["05","06","07"]},
    {"agent":"经营复盘 Agent","status":"planned","input":"订单、库存、渠道、客服、广告、内容","output":"日/周/月复盘、异常预警、SOP 更新建议","review":"经营结论、生产写操作","taskTemplate":"聚合订单/库存/VOC/渠道 -> 生成异常和行动项 -> 写入复盘 -> owner 确认","handoff":"closed_loop_report / operating_review","nodes":["07","08","09","92"]},
]

# 真实运行的 Agent 从 src/mas/agents.json 读，和上面 6 条规划项分开。
# 站点曾把"规划"渲染成"已有 6 类 Agent"，与事实不符；这里给每条打上 status 区分。
def _load_live_agents():
    import pathlib
    p = pathlib.Path(KB).parent / "src/mas/agents.json"
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    # 每个 Agent 的输入/人审点/落点不同，不能套同一份文案。
    # 这里只写与 agents.json 一致的事实；缺失就留空，不编。
    SPEC = {
        "listing": {
            "input": "商品资料包（标题/规格/成本/图片/卖点/关键词）",
            "review": "功效措辞合规 / 价格与毛利 / 图片与实物一致",
            "handoff": "Shopify DRAFT + 审批卡",
            "nodes": ["03"],
        },
        "inspector": {
            "input": "店铺全部商品（只读拉取完整结构）",
            "review": "审计报告仅作建议，改与不改由人决定",
            "handoff": "product_audit_report",
            "nodes": ["03", "06"],
        },
        "seo": {
            "input": "商品标题 / handle / seo 字段 / 描述 / 标签 / 图片 alt",
            "review": "修复建议需人判断是否改动线上文案",
            "handoff": "seo_audit_report",
            "nodes": ["05", "06"],
        },
        "dedup": {
            "input": "全部商品的 SKU 集合 / handle / 归一化标题",
            "review": "保留哪个属于业务判断，Agent 在并列时明确不选",
            "handoff": "duplicate_report",
            "nodes": ["03"],
        },
        "site_ready": {
            "input": "店铺设置 / 主域名 / 商品状态分布 / 集合 / 主题",
            "review": "unknown_scope 与 unknown_config 计入未通过，不给人造假绿灯",
            "handoff": "site_readiness_report",
            "nodes": ["02", "06"],
        },
    }
    out = []
    for a in data.get("agents", []):
        aid = a.get("id", "")
        spec = SPEC.get(aid, {})
        out.append({
            "agent": a.get("name", aid),
            "id": aid,
            "status": "live",
            "version": a.get("version", ""),
            "risk_tier": a.get("risk_tier", ""),
            "mode": a.get("mode", ""),
            "input": spec.get("input", ""),
            "output": a.get("produces", ""),
            "review": spec.get("review", ""),
            "taskTemplate": a.get("responsibility", ""),
            "handoff": spec.get("handoff", ""),
            "nodes": spec.get("nodes", []),
            "tools": a.get("tools", []),
            "scopes": a.get("scopes", []),
            "can_do": a.get("can_do", []),
            "cannot_do": a.get("cannot_do", []),
        })
    return out

agent_workflows = _load_live_agents() + agent_workflows

risk_gates=[
    {"gate":"真实店铺写入","status":"test_store_only","trigger":"商品、价格、库存、主题、折扣、订单、客户数据写操作","review":"dry_run -> preview -> explicit approval -> execute -> audit_log","source":"10 AI-Toolkit/UCP Runbook"},
    {"gate":"Admin API / MCP token","status":"manual_review_required","trigger":"Admin GraphQL、社区 MCP、店铺 token、客户/订单数据","review":"scope、日志、遥测、只读模式、安全审查","source":"10/91 GitHub MCP 风控"},
    {"gate":"Checkout / UI Extension","status":"manual_review_required","trigger":"checkout、customer account、order status surface 变更","review":"target、api_version、fallback、测试店 E2E","source":"06 GitHub Checkout SOP"},
    {"gate":"社区发帖 / Reddit GEO","status":"needs_external_verification","trigger":"品牌提及、链接、产品推荐、账号身份动作","review":"版规、披露、贡献比例、反刷量检查","source":"91 社区风控"},
    {"gate":"UGC / KOL 素材复用","status":"manual_review_required","trigger":"红人内容进入广告、官网、EDM、SEO、PDP","review":"usage_scope、duration、territory、ad_usage_allowed、approval_record","source":"91 素材授权"},
    {"gate":"广告预算 / 折扣佣金","status":"manual_review_required","trigger":"扩预算、上线广告、折扣码、佣金、Deal 站","review":"预算上限、利润、虚假折扣、归因透明、回滚方式","source":"05/07/91/92 增长 SOP"},
]

journeys=[
    {"id":"new-store-0-1","title":"新店 0-1 冷启动","stage":"P0","audience":"品牌负责人 / 运营负责人",
     "complexity":"中","readiness":"local_ready","nodes":["00","01","02","03","05","07","91"],
     "inputs":["品类 brief","目标市场","预算边界","供应商线索"],
     "outputs":["战略基线","选品评分卡","站点结构","PDP 草稿","UTM 规范"],
     "sops":["独立站 0 到 1 建站 SOP","Listing 内容工厂 SOP","全域增长数据归因 SOP"],
     "riskGates":["支付/域名/政策页","素材授权","广告预算"],
     "ask":"我是 Shopify 新店冷启动,下一步应该按什么路径做?"},
    {"id":"store-diagnosis","title":"已有 Shopify 店铺诊断","stage":"P0","audience":"运营负责人 / 增长负责人",
     "complexity":"中","readiness":"local_ready","nodes":["02","03","05","06","07","91"],
     "inputs":["店铺 URL","核心页面","流量来源","订单/广告/GA/GSC 摘要"],
     "outputs":["站点问题清单","CRO 假设","渠道归因缺口","优先级路线图"],
     "sops":["HOME 页 SEO 与落地页承接 SOP","全域增长数据归因 SOP"],
     "riskGates":["平台规则待核验","指标口径人审"],
     "ask":"已有 Shopify 店铺应该如何做站点、增长和归因诊断?"},
    {"id":"theme-launch","title":"Theme 快速上线","stage":"P0","audience":"运营负责人 / 开发执行者",
     "complexity":"低","readiness":"local_ready","nodes":["02","03","06","91"],
     "inputs":["品牌资产","主题选择","PDP/集合页字段","政策页清单"],
     "outputs":["页面结构","主题改造清单","上线前检查表"],
     "sops":["独立站 0 到 1 建站 SOP","GitHub P0 官方仓库工程结构 SOP"],
     "riskGates":["支付/政策页/物流/隐私上线人审"],
     "ask":"Theme 快速上线 Shopify 独立站需要哪些步骤和验收?"},
    {"id":"hydrogen-headless","title":"Hydrogen / Headless 改造","stage":"P1","audience":"技术负责人 / 开发执行者",
     "complexity":"高","readiness":"manual_review_required","nodes":["02","06","07","10","91"],
     "inputs":["Storefront API 边界","路由/SEO 需求","部署目标","缓存与监控要求"],
     "outputs":["route_map","storefront_api_boundary","seo_cache_smoke","rollback_plan"],
     "sops":["Hydrogen 脚手架 SOP","GitHub Hydrogen 与 Theme 工程实践"],
     "riskGates":["token scope","SEO/cache","部署回滚"],
     "ask":"Theme 与 Hydrogen 在 Shopify 独立站建站中如何选择?"},
    {"id":"full-funnel-growth","title":"站外全域增长","stage":"P0","audience":"增长负责人 / 运营负责人",
     "complexity":"中","readiness":"needs_external_verification","nodes":["04","05","06","07","91","92"],
     "inputs":["渠道目标","素材资产","落地页","UTM 规则","预算边界"],
     "outputs":["渠道作战计划","素材测试矩阵","承接页 brief","复盘模板"],
     "sops":["独立站全域流量增长 SOP","AI 素材生产与授权 SOP","站外渠道风控 SOP","HOME 页 SEO 与落地页承接 SOP"],
     "riskGates":["预算人审","素材授权","社区/平台规则待核验"],
     "ask":"站外全域流量增长 SOP 应该如何串联 SEO、广告、红人和归因?"},
    {"id":"creator-storefront","title":"Creator Store Front / 联盟红人","stage":"P1","audience":"增长负责人 / 红人运营",
     "complexity":"中","readiness":"manual_review_required","nodes":["04","05","07","91","92"],
     "inputs":["creator list","佣金规则","折扣码","授权条款","归因字段"],
     "outputs":["creator_pipeline","affiliate_storefront_plan","ugc_asset_register"],
     "sops":["Creator Store Front 联盟红人 SOP","AI 素材生产与授权 SOP","社区营销与素材授权风控 SOP"],
     "riskGates":["佣金/折扣人审","UGC 授权","Cookie/归因透明"],
     "ask":"Creator Store Front 和联盟红人如何落地并控制素材授权风险?"},
    {"id":"t7-readiness","title":"T7 测试店自动化准备","stage":"P2","audience":"开发执行者 / 审批人",
     "complexity":"高","readiness":"blocked_auth","nodes":["10","90","91","92"],
     "inputs":["development store 域名","本地 preflight 输出","shopify auth login","mutation 预案","审批文本"],
     "outputs":["preflight_report","只读连接证据","低风险写入预案","审批台账","回滚记录"],
     "sops":["T7 测试店授权前置包","AI-Toolkit / UCP 测试店受控写验收 Runbook","UCP 接入 SOP","Catalog 只读发现执行包"],
     "riskGates":["test_store_only","manual_review_required","no_production_write"],
     "ask":"T7 测试店授权前置要检查什么,为什么不能直接写店铺?"},
]

technical_routes=[
    {"id":"theme","label":"Theme / Liquid","bestFor":"快速上线 Online Store 2.0 首页、PDP、集合页和政策页。",
     "decisionHint":"已有标准 Shopify 店铺、重视上线速度、前端定制复杂度低时优先选。",
     "repoRefs":["Shopify/dawn","Shopify/skeleton-theme"],"nodes":["02","03","06"],
     "outputs":["theme_structure_ready","section_schema_check","preview_smoke"],
     "riskGates":["发布前人工确认品牌、版权、支付、物流和政策页"],"readiness":"local_ready"},
    {"id":"hydrogen","label":"Hydrogen / Headless","bestFor":"React 前端、Storefront API、复杂内容体验和独立部署。",
     "decisionHint":"需要 Headless 体验、复杂路由、内容性能和自定义前端时选。",
     "repoRefs":["Shopify/hydrogen","Shopify/storefront-api-examples"],"nodes":["02","06","10"],
     "outputs":["route_map","storefront_api_boundary","seo_cache_smoke"],
     "riskGates":["Storefront API token","部署回滚","SEO/cache 监控"],"readiness":"manual_review_required"},
    {"id":"app","label":"Shopify App / Admin API","bestFor":"Admin API、业务服务、Agent facade 和审批网关。",
     "decisionHint":"需要读写商品、订单、客户、折扣、店铺设置时必须进入 App/Admin API 路线。",
     "repoRefs":["Shopify/shopify-app-template-react-router","Shopify/shopify-app-template-remix"],"nodes":["03","07","10","91"],
     "outputs":["app_routes","shopify_adapter","audit_log"],
     "riskGates":["scope","dry_run","preview","approval","audit_log"],"readiness":"manual_review_required"},
    {"id":"extension","label":"Checkout / UI Extension","bestFor":"Checkout、Customer Account、Order Status 等 host surface 的轻量 CRO。",
     "decisionHint":"涉及结账或账户页面扩展时选,但必须测试店和版本校验。",
     "repoRefs":["Shopify/ui-extensions"],"nodes":["06","91"],
     "outputs":["target_api_version","extension_toml","fixture_test","fallback_plan"],
     "riskGates":["target","api_version","checkout E2E","fallback"],"readiness":"manual_review_required"},
    {"id":"cli-mcp","label":"CLI / Dev MCP","bestFor":"统一 App、Theme、Hydrogen、Extension 的脚手架、校验和 Agent 开发入口。",
     "decisionHint":"适合开发环境和 Codex/Claude 辅助工程,不等于生产 Admin 写权限。",
     "repoRefs":["Shopify/cli","Shopify/dev-mcp-gemini-cli"],"nodes":["02","10","92"],
     "outputs":["command_boundary","dev_mcp_setup","test_store_only_plan"],
     "riskGates":["CLI 认证","目标店确认","测试店优先"],"readiness":"requires_user_input"},
    {"id":"storefront-mcp-ucp","label":"Storefront MCP / UCP","bestFor":"面向买家和 AI channel 的商品发现、购物车、身份和结账 readiness。",
     "decisionHint":"当前只展示 readiness,后续按官方入口和测试店授权推进。",
     "repoRefs":["Shopify Storefront MCP","UCP 接入 SOP"],"nodes":["10","90","91"],
     "outputs":["agent_profile_plan","catalog_readiness","catalog_discovery_evidence","cart_checkout_boundary"],
     "riskGates":["catalog read-only first","identity","payment mandate","order management audit"],"readiness":"needs_external_verification"},
]

sop_playbooks=[
    {"id":"dtc-0-1","title":"独立站 0 到 1 建站 SOP","nodes":["00","02","03","91"],"scenario":"新店从定位、基础设施、政策页到预览上线。",
     "inputs":["品牌定位","产品资料","域名/支付/物流清单"],"outputs":["站点结构","上线前检查表"],"source":"kb/02-建站与基础设施/平台运营Wiki_独立站0到1建站SOP.md","verification":"local_material_needs_external_verification"},
    {"id":"listing-factory","title":"Listing 内容工厂 SOP","nodes":["03","04","06","91"],"scenario":"把商品资料转成 PDP、SEO、多语言和素材 brief。",
     "inputs":["商品资料","关键词","认证/卖点"],"outputs":["PDP 草稿","SEO 字段","素材 brief"],"source":"kb/03-商品上架与Listing/Listing内容工厂SOP.md","verification":"local_ready"},
    {"id":"home-seo","title":"HOME 页 SEO 与落地页承接 SOP","nodes":["05","06","07"],"scenario":"自然搜索与站外流量进入首页/落地页后的承接。",
     "inputs":["关键词","渠道意图","目标页面","GSC/GA 数据"],"outputs":["keyword_map","landing_page_brief","measurement_plan"],"source":"kb/06-转化优化CRO/平台运营Wiki_HOME页SEO与落地页承接SOP.md","verification":"needs_external_verification"},
    {"id":"growth-all-channel","title":"独立站全域流量增长 SOP","nodes":["04","05","06","07","91"],"scenario":"SEO、广告、社区、红人、联盟和大促的增长闭环。",
     "inputs":["渠道目标","素材资产","预算","承接页"],"outputs":["channel_plan","creative_test_plan","utm_plan"],"source":"kb/05-营销与引流/平台运营Wiki_独立站全域流量增长SOP.md","verification":"needs_external_verification"},
    {"id":"cn-social-intake","title":"中文社媒独立站案例入库 SOP","nodes":["01","04","05","06","91"],"scenario":"把抖音/小红书帖子正文、截图 OCR 和评论摘要转成选品、素材、渠道、承接和风控卡。",
     "inputs":["帖子正文","截图文字","评论摘要","来源链接"],"outputs":["product_signal_card","creative_angle_card","channel_case_card","risk_review_card"],"source":"kb/05-营销与引流/中文社媒独立站案例入库SOP.md","verification":"source_schema_only"},
    {"id":"attribution","title":"全域增长数据归因 SOP","nodes":["05","07","92"],"scenario":"用 UTM、GA、GSC、广告数据和订单数据复盘渠道。",
     "inputs":["UTM 规则","GA/GSC/Ads export","订单数据"],"outputs":["channel_roi","creator_id_report","weekly_review"],"source":"kb/07-数据与归因/平台运营Wiki_全域增长数据归因SOP.md","verification":"local_material_needs_external_verification"},
    {"id":"community-ugc-risk","title":"社区营销与素材授权风控 SOP","nodes":["04","05","91"],"scenario":"Reddit、UGC、KOL 素材复用和隐藏推广风险控制。",
     "inputs":["发帖 brief","UGC 授权","creator 合同"],"outputs":["risk_checklist","approval_record","asset_register"],"source":"kb/91-合规与风控/平台运营Wiki_社区营销与素材授权风控.md","verification":"needs_external_verification"},
    {"id":"ai-asset-rights","title":"AI 素材生产与授权 SOP","nodes":["04","05","91"],"scenario":"把 AI 生成、UGC/KOL 和广告素材纳入 brief、标注、授权和人审。",
     "inputs":["商品资料","渠道需求","品牌约束","授权记录"],"outputs":["creative_brief","asset_register","creative_test_matrix"],"source":"kb/04-内容与素材生产/AI素材生产与授权SOP.md","verification":"local_material_needs_external_verification"},
    {"id":"fulfillment-inventory","title":"订单履约与库存同步 SOP","nodes":["08","09","07","91"],"scenario":"把订单、库存、海外仓/3PL、客服和售后组织成可审计履约闭环。",
     "inputs":["SKU 主数据","库存口径","仓库/3PL 信息","Shopify 订单"],"outputs":["inventory_sync_policy","fulfillment_queue","activity_stock_guard"],"source":"kb/08-订单履约与供应链/订单履约与库存同步SOP.md","verification":"local_material_needs_external_verification"},
    {"id":"customer-voc-loop","title":"客户会员与 VOC 闭环 SOP","nodes":["09","07","08","91"],"scenario":"把客户账户、会员权益、客服工单、评论/VOC、社区反馈串成复购闭环。",
     "inputs":["客户账户","订单行为","客服工单","评论/VOC"],"outputs":["voc_taxonomy","customer_segments","closed_loop_report"],"source":"kb/09-客户与会员运营/客户会员与VOC闭环SOP.md","verification":"local_material_needs_external_verification"},
    {"id":"ops-agent-data-intake","title":"运营 Agent 真实/脱敏数据接入执行包","nodes":["03","05","07","08","09","10","91","92"],"scenario":"把 SKU、Listing、广告、库存履约、VOC、合规/授权聚合成可校验的经营快照。",
     "inputs":["sanitized SKU snapshot","ads summary","inventory fulfillment summary","VOC tags","compliance asset register"],"outputs":["validation_summary","readonly_patrol_candidates","action_review_backlog"],"source":"kb/10-自动化编排/运营Agent真实数据接入执行包.md","verification":"sanitized_data_packet_ready"},
    {"id":"ops-agent-patrol-report","title":"运营 Agent 只读巡检报告执行包","nodes":["05","07","08","09","10","91","92"],"scenario":"把通过 intake 的任务候选转成管理层可审阅的只读巡检报告草稿。",
     "inputs":["ops_snapshot","validation_summary","task_candidates"],"outputs":["readonly_patrol_report","owner_review_queue","action_approval_seed"],"source":"kb/10-自动化编排/运营Agent只读巡检报告执行包.md","verification":"readonly_patrol_packet_ready"},
    {"id":"ops-agent-action-approval","title":"运营 Agent 动作审批包执行包","nodes":["05","07","08","09","10","91","92"],"scenario":"把只读巡检候选任务拆成逐条审批包,绑定 owner、证据、风险、回滚和复查字段。",
     "inputs":["ops_snapshot","validation_summary","owner_review_queue"],"outputs":["action_approval_packet_md","action_approval_packet_json","execution_gate_backlog"],"source":"kb/10-自动化编排/运营Agent动作审批包执行包.md","verification":"action_approval_packet_ready"},
    {"id":"loop-control-dashboard","title":"Loop Engineering 总控状态面板","nodes":["10","91","92"],"scenario":"汇总 Loop 0/A/B/C/D/E 的状态、证据等级、等待输入和下一 gate,用于连续执行调度。",
     "inputs":[".kiro/plan/task_plan.md",".kiro/plan/progress.md","loop evidence reports"],"outputs":["loop_status_dashboard_md","loop_status_dashboard_json","next_gate_queue"],"source":"kb/10-自动化编排/LoopEngineering总控状态面板.md","verification":"loop_control_dashboard_ready"},
    {"id":"loop-resource-roadmap","title":"Loop Engineering 资源投入路线图","nodes":["10","91","92"],"scenario":"把 loop readiness 转成面向 owner/领导的资源投入项、授权清单、业务价值路径和验收证据。",
     "inputs":["loop_status_dashboard_json","owner review context"],"outputs":["loop_resource_roadmap_md","loop_resource_roadmap_json","resource_ask_queue"],"source":"kb/10-自动化编排/LoopEngineering资源投入路线图.md","verification":"resource_roadmap_ready"},
    {"id":"loop-owner-review-briefing","title":"Loop Engineering Owner Review 会议包","nodes":["10","91","92"],"scenario":"把资源投入路线图压缩成 30 分钟 owner review 会议包,用于确认资源、授权、证据台账和下周 loop 指派。",
     "inputs":["loop_resource_roadmap_json","loop_status_dashboard_json"],"outputs":["owner_review_briefing_md","owner_review_briefing_json","next_week_assignment_queue"],"source":"kb/10-自动化编排/LoopEngineeringOwnerReview会议包.md","verification":"owner_review_briefing_ready"},
    {"id":"loop-stakeholder-request-pack","title":"Loop Engineering Stakeholder 请求包","nodes":["10","91","92"],"scenario":"把 owner review 决策表拆成给各 owner 的手动请求文本、材料清单、验收证据和边界说明。",
     "inputs":["owner_review_briefing_json"],"outputs":["stakeholder_request_pack_md","stakeholder_request_pack_json","manual_send_queue"],"source":"kb/10-自动化编排/LoopEngineeringStakeholder请求包.md","verification":"stakeholder_request_pack_ready"},
    {"id":"loop-stakeholder-response-intake","title":"Loop Engineering Stakeholder 回复接收与路由包","nodes":["10","91","92"],"scenario":"把 owner 回复变成本地 intake 槽位、脱敏检查和 Loop A/B/C/D/E 路由规则。",
     "inputs":["stakeholder_request_pack_json"],"outputs":["stakeholder_response_intake_md","stakeholder_response_intake_json","response_route_queue"],"source":"kb/10-自动化编排/LoopEngineeringStakeholder回复接收与路由包.md","verification":"response_intake_template_ready"},
    {"id":"loop-stakeholder-response-fixture-smoke","title":"Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包","nodes":["10","91","92"],"scenario":"用 synthetic owner reply fixture 验证回复字段、脱敏探针和 Loop A/B/C/D/E 路由输出。",
     "inputs":["stakeholder_response_intake_json"],"outputs":["synthetic_owner_replies_json","routing_smoke_summary_md","routing_smoke_summary_json"],"source":"kb/10-自动化编排/LoopEngineeringStakeholder回复Fixture路由Smoke包.md","verification":"fixture_routing_smoke_passed"},
    {"id":"loop-route-handoff-templates","title":"Loop Engineering Route-specific 交接包模板","nodes":["10","91","92"],"scenario":"把 Loop J/K 的路由结果转成 A/B/C/D/E 和 owner review cadence 的本地交接模板。",
     "inputs":["stakeholder_response_intake_json","routing_smoke_summary_json"],"outputs":["route_handoff_templates_md","route_handoff_templates_json","route_specific_handoff_queue"],"source":"kb/10-自动化编排/LoopEngineeringRouteSpecific交接包模板.md","verification":"route_handoff_templates_ready"},
    {"id":"loop-external-input-tracker","title":"Loop Engineering 外部输入等待台账","nodes":["10","91","92"],"scenario":"把 route-specific 交接模板汇总成 owner 回复等待台账,跟踪材料、证据路径、隐私检查和下一 gate。",
     "inputs":["route_handoff_templates_json"],"outputs":["external_input_tracker_md","external_input_tracker_json","owner_reply_ledger"],"source":"kb/10-自动化编排/LoopEngineering外部输入等待台账.md","verification":"external_input_tracker_ready"},
    {"id":"creator-storefront","title":"Creator Store Front 联盟红人 SOP","nodes":["04","05","07","91","92"],"scenario":"用 creator_id、专属页面、折扣码、佣金和素材授权把红人合作做成长期分销渠道。",
     "inputs":["creator list","佣金规则","折扣码","UGC 授权"],"outputs":["creator_pipeline","affiliate_storefront_plan","ugc_asset_register"],"source":"kb/05-营销与引流/平台运营Wiki_独立站全域流量增长SOP.md","verification":"needs_external_verification"},
    {"id":"ucp-onboarding","title":"UCP 接入 SOP","nodes":["10","90","91"],"scenario":"商品进入 AI channel 的 agent profile、Catalog、Cart、Identity readiness。",
     "inputs":["Developer Dashboard","Catalog 数据","政策/FAQ","Shop Pay 状态"],"outputs":["agent_profile_plan","catalog_readiness"],"source":"kb/10-自动化编排/UCP接入SOP.md","verification":"needs_external_verification"},
    {"id":"catalog-readonly-discovery","title":"Catalog 只读发现执行包","nodes":["03","07","10","91","92"],"scenario":"在测试店授权和 agent profile 准备后,只读验证商品可发现性、字段一致性、限流和证据台账。",
     "inputs":["development store domain","agent profile status","catalog read-only tool","品牌/品类/本地化 query","Shopify 源数据摘要"],"outputs":["catalog_discovery_evidence","field_consistency_report","next_gate_decision"],"source":"kb/10-自动化编排/Catalog只读发现执行包.md","verification":"blocked_auth_packet_ready"},
    {"id":"t7-runbook","title":"AI-Toolkit / UCP 测试店受控写验收 Runbook","nodes":["10","91","92"],"scenario":"测试店读写能力的授权、人审、回滚和证据台账。",
     "inputs":["测试店授权","mutation 预案","审批文本"],"outputs":["pre_read","approval_log","post_read","rollback_record"],"source":"kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md","verification":"blocked_auth"},
    {"id":"t7-preflight","title":"T7 测试店授权前置包","nodes":["10","90","91","92"],"scenario":"在 Shopify 登录和 Dev MCP 连接前,先做本地 CLI/插件/目标店/人审文本准备。",
     "inputs":["development store domain","node/npm/npx/git","shopify-ai-kb marketplace","approval boundary"],"outputs":["preflight_report","manual_auth_checklist","low_risk_mutation_plan"],"source":"kb/10-自动化编排/T7测试店授权前置包.md","verification":"blocked_auth_preflight_ready"},
]

execution_readiness=[
    {"id":"local-kb","label":"本地 KB / RAG / KG / site","status":"local_ready","detail":"可本地重建、检索和静态预览。","requires":["repo files"],"forbidden":[],"runbook":"kb/site/README.md"},
    {"id":"deepseek-rag","label":"DeepSeek RAG 问答","status":"requires_user_input","detail":"页面手动录入 API Key;默认不写服务器环境。","requires":["页面 API Key"],"forbidden":["把 Key 写入 Git","把 Key 写入前端静态文件"],"runbook":"kb/site/README.md"},
    {"id":"t6-intake","label":"T6 多源深挖入库","status":"requires_user_input","detail":"已完成 7 组视频深度萃取和中文社媒案例入库 SOP;真实抖音/小红书案例仍需要正文、截图文字或评论摘要。","requires":["字幕/清单/帖子","browser-harness 可读转写","截图文字或评论摘要"],"forbidden":["绕过平台限制","编写无证据案例"],"runbook":"kb/90-AI能力地图/T6多源深挖执行队列.md"},
    {"id":"test-store-preflight","label":"T7 测试店本地前置检查","status":"blocked_auth_preflight_ready","detail":"已补本地只读 preflight 脚本;下一步等用户提供 development store 域名并现场授权。","requires":["python3 kb/tools/t7_test_store_preflight.py --store-domain your-dev-store.myshopify.com","Node.js 22.12+","Git 2.28+","测试店域名确认"],"forbidden":["shopify auth login without user","secret values in logs"],"runbook":"kb/10-自动化编排/T7测试店授权前置包.md"},
    {"id":"test-store-read","label":"Shopify 测试店只读连接","status":"blocked_auth","detail":"待用户完成测试店授权。","requires":["preflight_report","shopify auth login","测试店确认"],"forbidden":["读取生产敏感数据"],"runbook":"kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md"},
    {"id":"catalog-readonly-discovery","label":"Catalog 只读发现执行包","status":"blocked_auth_packet_ready","detail":"已补 discovery 查询矩阵、命令模板、证据台账和状态码;真实执行等待测试店只读授权与 agent profile 状态确认。","requires":["test_store_readonly_auth","agent_profile_status","official tool schema","redacted evidence ledger"],"forbidden":["cart","checkout","payment","order","secret values"],"runbook":"kb/10-自动化编排/Catalog只读发现执行包.md"},
    {"id":"ops-agent-data-intake","label":"运营 Agent 数据接入执行包","status":"sanitized_data_packet_ready","detail":"已补真实/脱敏经营快照 schema、CSV 字段映射和本地校验脚本;等待用户提供数据包。","requires":["ops_snapshot.json","python3 kb/tools/validate_ops_snapshot.py","no PII","no external writes"],"forbidden":["customer PII","tokens","provider call","business-system writes"],"runbook":"kb/10-自动化编排/运营Agent真实数据接入执行包.md"},
    {"id":"ops-agent-patrol-report","label":"运营 Agent 只读巡检报告包","status":"readonly_patrol_packet_ready","detail":"已补报告结构、owner 映射、管理层价值表达和本地渲染脚本;真实报告等待数据通过 intake。","requires":["validation_summary.json","python3 kb/tools/render_ops_patrol_report.py","owner review"],"forbidden":["budget change","Shopify write","customer outreach","fulfillment action"],"runbook":"kb/10-自动化编排/运营Agent只读巡检报告执行包.md"},
    {"id":"ops-agent-action-approval","label":"运营 Agent 动作审批包","status":"action_approval_packet_ready","detail":"已补逐条审批包 schema、审批文本、回滚字段和执行后复查字段;执行仍需单独授权。","requires":["readonly_patrol_report","owner review","python3 kb/tools/render_ops_action_approval_packet.py"],"forbidden":["external write without approval","budget change","Shopify write","customer outreach"],"runbook":"kb/10-自动化编排/运营Agent动作审批包执行包.md"},
    {"id":"loop-control-dashboard","label":"Loop Engineering 总控状态面板","status":"loop_control_dashboard_ready","detail":"已补 A-E 状态、证据等级、等待输入和下一 gate 的 Markdown/JSON 总控面板。","requires":[".kiro/plan/task_plan.md",".kiro/plan/progress.md","python3 kb/tools/render_loop_status_dashboard.py"],"forbidden":["provider call","Shopify access","external write"],"runbook":"kb/10-自动化编排/LoopEngineering总控状态面板.md"},
    {"id":"loop-resource-roadmap","label":"Loop Engineering 资源投入路线图","status":"resource_roadmap_ready","detail":"已补面向 owner/领导的 6 项资源投入、授权边界、业务价值和验收证据。","requires":["tmp/loop-control-dashboard/loop_status_dashboard.json","python3 kb/tools/render_loop_resource_roadmap.py"],"forbidden":["provider call","Shopify access","external write"],"runbook":"kb/10-自动化编排/LoopEngineering资源投入路线图.md"},
    {"id":"loop-owner-review-briefing","label":"Loop Engineering Owner Review 会议包","status":"owner_review_briefing_ready","detail":"已补 30 分钟议程、决策表、会后证据台账和下周 loop 指派。","requires":["tmp/loop-resource-roadmap/loop_resource_roadmap.json","tmp/loop-control-dashboard/loop_status_dashboard.json","python3 kb/tools/render_owner_review_briefing.py"],"forbidden":["provider call","Shopify access","external write"],"runbook":"kb/10-自动化编排/LoopEngineeringOwnerReview会议包.md"},
    {"id":"loop-stakeholder-request-pack","label":"Loop Engineering Stakeholder 请求包","status":"stakeholder_request_pack_ready","detail":"已补 6 条 owner 请求文本、材料清单、验收证据和手动发送边界。","requires":["tmp/loop-owner-review/owner_review_briefing.json","python3 kb/tools/render_stakeholder_request_pack.py"],"forbidden":["provider call","Shopify access","external write","live send"],"runbook":"kb/10-自动化编排/LoopEngineeringStakeholder请求包.md"},
    {"id":"loop-stakeholder-response-intake","label":"Loop Engineering Stakeholder 回复接收与路由包","status":"response_intake_template_ready","detail":"已补 6 个 owner 回复槽位、字段模板、脱敏检查和路由规则;等待真实回复。","requires":["tmp/loop-stakeholder-requests/stakeholder_request_pack.json","python3 kb/tools/render_stakeholder_response_intake.py"],"forbidden":["secret capture","PII capture","provider call","Shopify access","external write","live send"],"runbook":"kb/10-自动化编排/LoopEngineeringStakeholder回复接收与路由包.md"},
    {"id":"loop-stakeholder-response-fixture-smoke","label":"Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包","status":"fixture_routing_smoke_passed","detail":"已用 synthetic fixture 验证 6 个回复槽位、A/B/C/D/E 路由和 21 个禁止字段探针。","requires":["tmp/loop-stakeholder-response-intake/stakeholder_response_intake.json","python3 kb/tools/smoke_stakeholder_response_routing.py"],"forbidden":["real owner reply claim","provider call","Shopify access","external write","live send","secret capture","PII capture"],"runbook":"kb/10-自动化编排/LoopEngineeringStakeholder回复Fixture路由Smoke包.md"},
    {"id":"loop-route-handoff-templates","label":"Loop Engineering Route-specific 交接包模板","status":"route_handoff_templates_ready","detail":"已补 6 个 route-specific 交接模板,真实输入仍等待 owner 回复。","requires":["tmp/loop-stakeholder-response-intake/stakeholder_response_intake.json","tmp/loop-stakeholder-response-smoke/routing_smoke_summary.json","python3 kb/tools/render_route_specific_handoff_templates.py"],"forbidden":["real owner reply claim","provider call","Shopify access","external write","live send","secret capture","PII capture"],"runbook":"kb/10-自动化编排/LoopEngineeringRouteSpecific交接包模板.md"},
    {"id":"loop-external-input-tracker","label":"Loop Engineering 外部输入等待台账","status":"external_input_tracker_ready","detail":"已补 6 条 owner 回复等待台账,全部仍等待真实 owner 回复。","requires":["tmp/loop-route-handoff-templates/route_handoff_templates.json","python3 kb/tools/render_external_input_tracker.py"],"forbidden":["real owner reply claim","provider call","Shopify access","external write","live send","secret capture","PII capture"],"runbook":"kb/10-自动化编排/LoopEngineering外部输入等待台账.md"},
    {"id":"t7-controlled-write","label":"T7 测试店受控写入","status":"blocked_auth","detail":"必须先只读、再 mutation preview、再明确人审。","requires":["test_store","mutation preview","explicit approval"],"forbidden":["production store write","payment","refund","real ad spend"],"runbook":"kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md"},
    {"id":"external-rules","label":"SEO/GEO/社区/广告规则","status":"needs_external_verification","detail":"时效规则执行前需官方或一手材料复核。","requires":["最新官方/平台规则"],"forbidden":["把本地资料包装成官方事实"],"runbook":"kb/91-合规与风控/站外渠道风控SOP.md"},
]

configuration_center={
    "storageKey":"abi.shopify.config.v1",
    "statuses":[
        {"id":"deepseek-key","label":"DeepSeek RAG Key","status":"requires_user_input","detail":"页面手动录入;服务器不保存。"},
        {"id":"shopify-store-domain","label":"Shopify 测试店域名","status":"requires_user_input","detail":"仅保存 name.myshopify.com 格式域名,不保存 token。"},
        {"id":"t7-preflight","label":"T7 本地前置检查","status":"blocked_auth_preflight_ready","detail":"复制命令到本机终端执行;线上站点不代跑。"},
        {"id":"catalog-discovery-packet","label":"Catalog 只读发现执行包","status":"blocked_auth_packet_ready","detail":"命令模板和证据台账已准备;真实 discovery 等授权。"},
        {"id":"shopify-read-write","label":"Shopify 读写","status":"blocked_auth","detail":"未登录、未读取、未写入;需用户现场授权。"},
    ],
    "stageFlow":[
        {"id":"local-config","label":"1. 本地配置","status":"requires_user_input","readyStatus":"local_config_ready","detail":"填写测试店域名、审批人、目标和计划变更;只保存在浏览器。","evidence":"store_domain + 三条确认","nextAction":"保存本地配置"},
        {"id":"preflight","label":"2. 本地 preflight","status":"blocked_auth_preflight_ready","readyStatus":"local_evidence_ready","detail":"在本机运行只读 preflight,确认 CLI/插件/Runbook/目标店准备项。","evidence":"preflight 输出摘要","nextAction":"记录 preflight 证据"},
        {"id":"manual-auth","label":"3. 现场授权","status":"blocked_manual_auth","readyStatus":"auth_required","detail":"用户现场执行 shopify auth login,目标必须是测试店或 development store。","evidence":"whoami 或授权摘要","nextAction":"用户现场授权"},
        {"id":"read-only","label":"4. 只读复核","status":"blocked_auth","readyStatus":"read_ready","detail":"仅做 whoami、products/count、themes/list 等低风险只读核对。","evidence":"只读响应摘要","nextAction":"记录只读证据"},
        {"id":"preview-approval","label":"5. Preview + 人审","status":"approval_required","readyStatus":"preview_ready","detail":"生成 mutation preview 与回滚方案,逐次明确审批。","evidence":"preview + approval_text","nextAction":"复制审批文本"},
        {"id":"post-check","label":"6. 写后复查/回滚","status":"blocked_auth","readyStatus":"executed_test_store","detail":"只在测试店执行低风险写入后记录结果、复查和回滚/保留决定。","evidence":"post_read + rollback_record","nextAction":"记录执行结果"},
    ],
    "checklist":[
        {"id":"domain-confirmed","label":"测试店域名已确认","stage":"local-config","detail":"域名必须是 name.myshopify.com,且由用户确认是 development store。"},
        {"id":"no-secret-input","label":"密钥边界已确认","stage":"local-config","detail":"本页不输入 Shopify token/password/private key。"},
        {"id":"preflight-run","label":"本地 preflight 已运行","stage":"preflight","detail":"运行 t7_test_store_preflight.py,结果只证明本地准备状态。"},
        {"id":"auth-user-present","label":"Shopify CLI 登录由用户现场执行","stage":"manual-auth","detail":"Codex 不代替用户登录或选择店铺。"},
        {"id":"readonly-recorded","label":"只读连接证据已记录","stage":"read-only","detail":"记录 whoami 或只读查询摘要,不记录敏感数据。"},
        {"id":"preview-ready","label":"Mutation preview 已生成","stage":"preview-approval","detail":"写入前必须有目标、计划变更、预期影响和回滚方案。"},
        {"id":"approval-text","label":"逐次人审文本已确认","stage":"preview-approval","detail":"每次写入都要单独审批,不能复用旧授权。"},
        {"id":"rollback-plan","label":"写后复查/回滚方案已准备","stage":"post-check","detail":"执行后必须记录 post-read 与回滚/保留决定。"},
    ],
    "operationPlaybooks":[
        {"id":"readonly","title":"只读连接检查","status":"auth_required","inputs":["store_domain","shopify auth login","shopify auth whoami"],"steps":["用户现场登录 CLI","确认 whoami 目标店铺","只读读取 products/count 或 themes/list 摘要","写入本地证据台账"],"outputs":["readonly_connection_note"],"boundary":"只读;不读取生产敏感数据;不写店铺。"},
        {"id":"preview","title":"Mutation preview","status":"approval_required","inputs":["mutationTarget","plannedChange","rollbackPlan"],"steps":["描述计划变更","生成预期 mutation 与影响范围","写清回滚/保留口径","复制给用户审批"],"outputs":["mutation_preview","approval_text"],"boundary":"preview 不是执行;没有审批不进入写入。"},
        {"id":"controlled-write","title":"测试店受控写入","status":"blocked_auth","inputs":["test_store","approval_text","preview"],"steps":["确认目标仍是测试店","执行单次低风险 mutation","立即做 post-read 复查","记录结果和证据"],"outputs":["execution_record","post_read_record"],"boundary":"只允许测试店;禁止生产店、支付、退款、广告预算和客户隐私动作。"},
        {"id":"rollback","title":"写后复查与回滚","status":"manual_review_required","inputs":["execution_record","post_read_record"],"steps":["比对写前/写后状态","用户决定保留或回滚","执行回滚前再次确认","记录最终状态"],"outputs":["rollback_record","final_decision"],"boundary":"回滚同样需要人审;不可把执行记录写成生产变更。"},
    ],
    "commandTemplates":{
        "preflight":"python3 kb/tools/t7_test_store_preflight.py --store-domain {store_domain}",
        "authLogin":"shopify auth login",
        "readOnlyCheck":"shopify auth whoami",
        "devMcp":"claude mcp add shopify-dev-mcp -- npx -y @shopify/dev-mcp@latest",
        "marketplacePlugin":"claude plugin install ./kb/marketplace/plugins/shopify-ai-kb",
    },
    "approvalTemplates":{
        "readOnly":"同意在 {store_domain} 测试店执行 T7 只读连接检查。",
        "controlledWrite":"同意仅在 {store_domain} 测试店,对 {target} 执行本次 mutation: {planned_change};禁止生产店写入和资金动作。",
        "preview":"请先生成 {store_domain} 测试店的 mutation preview:目标={target};计划变更={planned_change};未再次审批前不得执行。",
        "rollback":"同意对 {store_domain} 测试店本次测试写入执行复查/回滚决策;禁止扩大到生产店或资金动作。",
    },
    "evidenceActions":[
        {"id":"preflight","label":"preflight 摘要","status":"local_pass_auth_required","boundary":"local-only; no Shopify login/read/write"},
        {"id":"auth_whoami","label":"现场授权 / whoami","status":"auth_user_present","boundary":"user-present auth summary only"},
        {"id":"read_only","label":"只读连接","status":"read_only_verified","boundary":"read-only test-store evidence"},
        {"id":"mutation_preview","label":"mutation preview","status":"preview_ready","boundary":"preview only; no execution"},
        {"id":"approval","label":"人审批准","status":"approval_recorded","boundary":"single-operation approval"},
        {"id":"execute","label":"测试店执行记录","status":"executed_test_store","boundary":"test-store-only write record"},
        {"id":"rollback","label":"复查/回滚记录","status":"post_check_recorded","boundary":"post-read and rollback decision"},
    ],
    "forbidden":[
        "不要在页面输入 Shopify password/token/private key。",
        "不要把 Shopify token 写入 Git、kb_data.js 或前端静态文件。",
        "不要从线上服务器执行本机 preflight 或 Shopify auth login。",
        "不要在未生成 mutation preview 和未逐次人审前写店铺。",
    ],
    "officialLinks":[
        {"label":"Shopify CLI","url":"https://shopify.dev/docs/api/shopify-cli"},
        {"label":"Development stores","url":"https://shopify.dev/docs/apps/build/dev-dashboard/stores/development-stores"},
        {"label":"Generated test data","url":"https://shopify.dev/docs/api/development-stores/generated-test-data"},
        {"label":"Shopify AI Toolkit","url":"https://shopify.dev/docs/apps/build/ai-toolkit"},
    ],
}

evidence_items=[
    {"claim":"当前网站采用静态优先单页和 kb_data.js 数据驱动。","source":"kb/site/index.html + kb/_build/build_site_data.py","status":"local_ready","nodes":["90","92"]},
    {"claim":"T7 授权作战台已落地,用于承接测试店域名、本地 preflight、现场授权、只读复核、mutation preview、人审文本和本地证据台账。","source":"kb/10-自动化编排/T7授权作战台PRD与执行TODO.md + kb/site/index.html","status":"local_ready","nodes":["10","91","92"]},
    {"claim":"T7 测试店本地前置包已落地,真实读写仍待测试店授权和人审批准。","source":"kb/10-自动化编排/T7测试店授权前置包.md","status":"blocked_auth_preflight_ready","nodes":["10","91","92"]},
    {"claim":"T7 真实读写待测试店授权和人审批准。","source":"kb/10-自动化编排/AI-Toolkit_UCP测试店受控写验收Runbook.md","status":"blocked_auth","nodes":["10","91","92"]},
    {"claim":"Catalog 只读发现执行包已落地,用于测试店授权后验证品牌词、品类词、本地化关键词、价格币种、库存履约和政策 FAQ 的只读 discoverability。","source":"kb/10-自动化编排/Catalog只读发现执行包.md","status":"blocked_auth_packet_ready","nodes":["03","07","10","91","92"]},
    {"claim":"运营 Agent 真实/脱敏数据接入执行包已落地,可本地校验 SKU、Listing、广告、库存履约、VOC、合规/授权快照并生成只读巡检候选。","source":"kb/10-自动化编排/运营Agent真实数据接入执行包.md + kb/tools/validate_ops_snapshot.py","status":"sanitized_data_packet_ready","nodes":["03","05","07","08","09","10","91","92"]},
    {"claim":"运营 Agent 只读巡检报告执行包已落地,可把通过 intake 的任务候选渲染为管理层巡检报告草稿和 owner review queue。","source":"kb/10-自动化编排/运营Agent只读巡检报告执行包.md + kb/tools/render_ops_patrol_report.py","status":"readonly_patrol_packet_ready","nodes":["05","07","08","09","10","91","92"]},
    {"claim":"运营 Agent 动作审批包执行包已落地,可把巡检候选任务拆成逐条审批包草稿,默认 approved=false 且 execution_status=blocked_manual_approval。","source":"kb/10-自动化编排/运营Agent动作审批包执行包.md + kb/tools/render_ops_action_approval_packet.py","status":"action_approval_packet_ready","nodes":["05","07","08","09","10","91","92"]},
    {"claim":"Loop Engineering 总控状态面板已落地,可汇总 A-E 状态、证据等级、等待输入和下一 gate,默认不触发任何外部动作。","source":"kb/10-自动化编排/LoopEngineering总控状态面板.md + kb/tools/render_loop_status_dashboard.py","status":"loop_control_dashboard_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering 资源投入路线图已落地,可把 readiness 转成 6 项 owner-facing 资源投入、业务价值、评价指标和验收证据。","source":"kb/10-自动化编排/LoopEngineering资源投入路线图.md + kb/tools/render_loop_resource_roadmap.py","status":"resource_roadmap_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering Owner Review 会议包已落地,可把资源路线图压缩成 30 分钟会议议程、决策表、证据台账和下周指派。","source":"kb/10-自动化编排/LoopEngineeringOwnerReview会议包.md + kb/tools/render_owner_review_briefing.py","status":"owner_review_briefing_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering Stakeholder 请求包已落地,可把 owner review 决策表拆成 6 条手动请求文本、材料清单和验收证据。","source":"kb/10-自动化编排/LoopEngineeringStakeholder请求包.md + kb/tools/render_stakeholder_request_pack.py","status":"stakeholder_request_pack_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering Stakeholder 回复接收与路由包已落地,可把 owner 回复变成 6 个本地 intake 槽位、脱敏检查和 Loop A/B/C/D/E 路由规则。","source":"kb/10-自动化编排/LoopEngineeringStakeholder回复接收与路由包.md + kb/tools/render_stakeholder_response_intake.py","status":"response_intake_template_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 包已落地,可用 synthetic reply fixture 验证 6 个回复槽位、A/B/C/D/E 路由和脱敏探针。","source":"kb/10-自动化编排/LoopEngineeringStakeholder回复Fixture路由Smoke包.md + kb/tools/smoke_stakeholder_response_routing.py","status":"fixture_routing_smoke_passed","nodes":["10","91","92"]},
    {"claim":"Loop Engineering Route-specific 交接包模板已落地,可把 A/B/C/D/E 路由结果转成入口条件、预检查、证据要求和禁止升级。","source":"kb/10-自动化编排/LoopEngineeringRouteSpecific交接包模板.md + kb/tools/render_route_specific_handoff_templates.py","status":"route_handoff_templates_ready","nodes":["10","91","92"]},
    {"claim":"Loop Engineering 外部输入等待台账已落地,可把 6 个交接模板转成 owner、优先级、预期输入、证据路径、隐私检查和下一 gate。","source":"kb/10-自动化编排/LoopEngineering外部输入等待台账.md + kb/tools/render_external_input_tracker.py","status":"external_input_tracker_ready","nodes":["10","91","92"]},
    {"claim":"GitHub P0 工程地图覆盖 Theme、Hydrogen、App、UI Extension、CLI/MCP。","source":"kb/_build/build_site_data.py repo_groups","status":"local_ready","nodes":["02","06","10"]},
    {"claim":"SEO/GEO、Reddit、广告算法等时效规则需要外部核验。","source":"kb/_meta/信息源清单.md + platform-operations-wiki 萃取","status":"needs_external_verification","nodes":["05","06","91"]},
    {"claim":"P1 已为 04/08/09 补齐最小专题 SOP,用于素材、履约和客户 VOC 的下钻检索。","source":"kb/04-内容与素材生产/AI素材生产与授权SOP.md + kb/08-订单履约与供应链/订单履约与库存同步SOP.md + kb/09-客户与会员运营/客户会员与VOC闭环SOP.md","status":"local_material_needs_external_verification","nodes":["04","08","09"]},
    {"claim":"T6 已完成 Ac Hampton #11/#16/#17/#21/#24/#26/#29,并完成 Rihab Seb / Learn With Shopify / Emma Grede / Austin Rabin / Code with Chris / 梧桐小讲堂跨频道资料萃取。","source":"kb/90-AI能力地图/视频深度萃取_精选.md + kb/90-AI能力地图/视频深度萃取_AppsTheme与中文建站教程.md","status":"local_ready","nodes":["00","01","02","03","05","06","07","08","09","10","90","91","92"]},
    {"claim":"抖音/小红书真实案例尚未提供正文或截图文字;当前仅完成中文社媒独立站案例入库 SOP。","source":"kb/05-营销与引流/中文社媒独立站案例入库SOP.md","status":"requires_user_input","nodes":["01","04","05","06","91"]},
]

query_presets=[
    {"label":"新店冷启动怎么做?","query":"我是 Shopify 新店冷启动,下一步应该按什么路径做?","context":["00","01","02","03","05"]},
    {"label":"Theme vs Hydrogen","query":"Theme 与 Hydrogen 在 Shopify 独立站建站中如何选择?分别适合什么场景和风险边界?","context":["02","10","91"]},
    {"label":"App 接入怎么审?","query":"Shopify App 接入前应该检查哪些权限、数据、脚本注入、指标和回滚边界?","context":["02","06","07","91"]},
    {"label":"中文社媒怎么入库?","query":"抖音和小红书独立站案例应该用哪些字段入库,如何区分选品信号、素材角度和风控?","context":["01","04","05","91"]},
    {"label":"T7 前置检查","query":"T7 测试店授权前置要检查什么,为什么不能直接写店铺?","context":["10","90","91","92"]},
    {"label":"T7 授权作战台","query":"T7 授权作战台如何管理 preflight、现场授权、只读复核、mutation preview 和人审证据?","context":["10","91","92"]},
    {"label":"T7 为什么不能直接写?","query":"T7 当前为什么不能直接写店铺,需要哪些授权和人审步骤?","context":["10","91","92"]},
    {"label":"Catalog 只读发现怎么验?","query":"Catalog 只读发现执行包如何验证商品可发现性、价格币种、库存履约和政策 FAQ,以及哪些动作留到后续 gate?","context":["03","07","10","91","92"]},
    {"label":"运营 Agent 数据怎么接?","query":"运营 Agent 真实或脱敏数据接入执行包需要哪些 SKU、广告、库存履约、VOC 和合规字段,如何先做本地校验?","context":["03","05","07","08","09","10","91","92"]},
    {"label":"运营巡检报告怎么出?","query":"运营 Agent 只读巡检报告如何从 validation summary 生成异常、证据、owner、预期价值和待人审动作清单?","context":["05","07","08","09","10","91","92"]},
    {"label":"运营动作怎么审批?","query":"运营 Agent 动作审批包如何绑定 owner、目标、证据、预期价值、风险、回滚、审批文本和执行后复查字段?","context":["05","07","08","09","10","91","92"]},
    {"label":"当前 loop 到哪了?","query":"Loop Engineering 总控状态面板如何判断 Loop A-E 哪些已完成准备层、哪些等待 Key、真实材料、测试店授权或脱敏经营数据?","context":["10","91","92"]},
    {"label":"下一步要投什么资源?","query":"Loop Engineering 资源投入路线图如何把 DeepSeek Key、测试店授权、脱敏经营数据、真实材料和 owner review 转成管理层决策?","context":["10","91","92"]},
    {"label":"Owner review 怎么开?","query":"Loop Engineering Owner Review 会议包如何安排 30 分钟议程、决策表、证据台账和下周 loop 指派?","context":["10","91","92"]},
    {"label":"怎么向 owner 要材料?","query":"Loop Engineering Stakeholder 请求包如何生成发给业务、Shopify 管理员、运营数据、内容增长和 UCP owner 的请求文本与材料清单?","context":["10","91","92"]},
    {"label":"owner 回复怎么路由?","query":"Loop Engineering Stakeholder 回复接收与路由包如何把 Key、测试店、脱敏经营数据、真实材料和 Catalog 前置状态路由回 Loop A/B/C/D/E?","context":["10","91","92"]},
    {"label":"回复路由怎么 smoke?","query":"Loop Engineering Stakeholder 回复 Fixture 路由 Smoke 如何用 synthetic reply fixture 验证字段检查、脱敏探针和 Loop A/B/C/D/E 路由?","context":["10","91","92"]},
    {"label":"收到 owner 回复后怎么交接?","query":"Loop Engineering Route-specific 交接包模板如何把 owner 回复路由到 Loop A/B/C/D/E,并规定入口条件、证据要求和禁止升级?","context":["10","91","92"]},
    {"label":"owner 回复等待台账怎么看?","query":"Loop Engineering 外部输入等待台账如何跟踪 owner、优先级、预期输入、证据路径、隐私检查和下一 gate?","context":["10","91","92"]},
    {"label":"Creator Store Front","query":"Creator Store Front 和联盟红人如何落地并控制素材授权风险?","context":["05","07","91"]},
    {"label":"素材授权怎么做?","query":"AI 素材生产与 UGC/KOL 素材授权应该怎么做 SOP 和验收?","context":["04","05","91"]},
    {"label":"履约库存怎么控?","query":"Shopify 订单履约与库存同步应该如何设置风险闸和活动前库存检查?","context":["08","09","07"]},
    {"label":"VOC 闭环怎么做?","query":"客户会员与 VOC 闭环 SOP 如何连接客服、复购、履约和素材优化?","context":["09","08","04","07"]},
    {"label":"哪些内容待核验?","query":"当前知识库中哪些平台规则、SEO/GEO、社区或广告内容需要外部核验?","context":["05","06","91"]},
]

skill_catalog=[]
for sp in sorted(glob.glob(KB+"skills/*/SKILL.md")):
    sm,sb=parse(sp)
    node="90"
    m=re.search(r"节点\s*(\d{2})",sb)
    if m: node=m.group(1)
    elif "Hydrogen" in sb or "建站" in sb: node="02"
    elif "Listing" in sb: node="03"
    elif "CRO" in sb or "Functions" in sb: node="06"
    elif "履约" in sb or "库存" in sb: node="08"
    elif "UCP" in sb or "MCP" in sb: node="10"
    skill_catalog.append({
        "name":sm.get("name",os.path.basename(os.path.dirname(sp))),
        "description":sm.get("description",""),
        "node":node,
        "file":os.path.relpath(sp,KB),
        "summary":clip(re.sub(r"^#.*?\n","",sb,1),120)
    })

# chunks
chunks=[]
for ln in open(KB+"_rag/chunks.jsonl",encoding="utf-8"):
    o=json.loads(ln); chunks.append({"doc":o["doc_title"],"sec":o["section"],"stage":o.get("stage",""),
        "src":o.get("sources",[]),"file":o["source_file"],"text":o["text"]})

chunk_by_stage={}
for c in chunks:
    st=(c.get("stage") or "")[:2]
    if st: chunk_by_stage[st]=chunk_by_stage.get(st,0)+1
node_readiness=[]; content_debt=[]
for n in nodes:
    doc_count=len(n.get("docs",[]))
    chunk_count=chunk_by_stage.get(n["num"],0)
    if doc_count==0:
        status="content_debt"
        reason="当前只有 README 或基础节点说明,缺少可下钻专题文档。"
        rec_map={
            "04":["AI 素材生产与授权 SOP","UGC 素材授权 SOP","广告素材测试矩阵"],
            "08":["订单履约与库存同步 SOP","3PL/ERP/WMS 数据边界","售后与退货 SOP"],
            "09":["客户会员分层 SOP","VOC 闭环 SOP","复购生命周期运营 SOP"],
        }
        recommended=rec_map.get(n["num"],["补充专题 SOP"])
        content_debt.append({"node":n["code"],"status":status,"docCount":doc_count,"chunkCount":chunk_count,"reason":reason,"recommendedDocs":recommended})
    elif doc_count<2:
        status="partial"
        reason="已有专题资料,但仍建议补充场景化 SOP。"
        recommended=[]
    else:
        status="ready"
        reason="已有多个专题文档支撑页面下钻。"
        recommended=[]
    node_readiness.append({"node":n["code"],"num":n["num"],"name":n["name"],"docCount":doc_count,
        "chunkCount":chunk_count,"status":status,"reason":reason,"recommendedDocs":recommended})

command_center={
    "title":"ABI 智能化独立站经营作战台",
    "subtitle":"把 Shopify/DTC 知识、工程选型、增长 SOP、Agent 工作流和风险闸口组织成可执行经营路径。",
    "kpis":[
        {"label":"流程节点","value":len(nodes)},
        {"label":"知识块","value":len(chunks)},
        {"label":"图谱实体","value":len(G["entities"])},
        {"label":"图谱关系","value":len(G["relations"])},
    ],
    "snapshots":[
        {"label":"本地知识库","status":"local_ready","detail":"14 节点已入站点"},
        {"label":"RAG / KG / Site","status":"local_ready","detail":"可本地重建与检索"},
        {"label":"DeepSeek 问答","status":"requires_user_input","detail":"页面手动录入 API Key"},
        {"label":"T7 测试店前置","status":"blocked_auth_preflight_ready","detail":"本地 preflight 已落地"},
        {"label":"Catalog discovery","status":"blocked_auth_packet_ready","detail":"只读执行包已落地"},
        {"label":"经营数据接入","status":"sanitized_data_packet_ready","detail":"脱敏 snapshot 校验包已落地"},
        {"label":"只读巡检报告","status":"readonly_patrol_packet_ready","detail":"报告模板与渲染脚本已落地"},
        {"label":"动作审批包","status":"action_approval_packet_ready","detail":"逐条审批包模板已落地"},
        {"label":"Loop 总控面板","status":"loop_control_dashboard_ready","detail":"A-E 状态和下一 gate 已汇总"},
        {"label":"资源投入路线图","status":"resource_roadmap_ready","detail":"6 项 owner-facing 投入已生成"},
        {"label":"Owner Review 会议包","status":"owner_review_briefing_ready","detail":"议程、决策表和证据台账已生成"},
        {"label":"Stakeholder 请求包","status":"stakeholder_request_pack_ready","detail":"6 条 owner 请求草稿已生成"},
        {"label":"Stakeholder 回复路由","status":"response_intake_template_ready","detail":"6 个回复槽位和路由规则已生成"},
        {"label":"回复路由 Smoke","status":"fixture_routing_smoke_passed","detail":"6 个 synthetic 回复槽位已完成路由 smoke"},
        {"label":"Route-specific 交接模板","status":"route_handoff_templates_ready","detail":"6 个交接模板已生成"},
        {"label":"外部输入台账","status":"external_input_tracker_ready","detail":"6 条 owner 回复等待台账已生成"},
        {"label":"T7 测试店写入","status":"blocked_auth","detail":"待测试店授权与人审"},
    ],
    "guardrails":["不保存 API Key","测试店先行","写操作需人审","时效规则待核验"]
}

data={"nodes":nodes,"toolsel":toolsel,"steps":steps,"caps":caps,"roadmap":roadmap,"nextplan":nextplan,
      "sourceRegistry":source_registry,"coverageMatrix":coverage_matrix,
      "repoPlaybooks":repo_playbooks,"growthPlaybooks":growth_playbooks,
      "agentWorkflows":agent_workflows,"riskGates":risk_gates,"skillCatalog":skill_catalog,
      "commandCenter":command_center,"journeys":journeys,"technicalRoutes":technical_routes,
      "nodeReadiness":node_readiness,"sopPlaybooks":sop_playbooks,
      "executionReadiness":execution_readiness,"evidenceItems":evidence_items,
      "queryPresets":query_presets,"contentDebt":content_debt,
      "configurationCenter":configuration_center,
      "chunks":chunks,"stats":{"nodes":len(nodes),"chunks":len(chunks),
      "entities":len(G["entities"]),"relations":len(G["relations"])}}
data=clean_no_emoji(data)
out=KB+"site/kb_data.js"
out_str="window.KB="+json.dumps(data,ensure_ascii=False)+";"
assert not EMOJI_RE.search(out_str), "Emoji found in kb_data.js!"
open(out,"w",encoding="utf-8").write(out_str)
print("kb_data.js:",os.path.getsize(out)//1024,"KB | nodes",len(nodes),"chunks",len(chunks),"caps",len(caps),"toolsel",len(toolsel))
print("sample node:",nodes[2]["num"],nodes[2]["name"],"| subs:",len(nodes[2]["subtopics"]),"| toolsel02:",bool(toolsel.get("02")))
