"""建站就绪度检查。

核心原则：查不到 ≠ 通过。
每项状态只有五种，unknown_* 一律不计入通过，也不从分母里剔除，
否则 scope 缺失会让分数虚高。

状态：
  pass              实测通过
  fail              实测不通过
  unknown_scope     缺 access scope，无法判定（需去后台加只读权限）
  unknown_config    设置页未填目标值
  manual_required   无 API，需人工后台操作并回执
"""

from __future__ import annotations

from typing import Any

# 三级权重：上线阻塞 > 影响转化 > 后续优化
WEIGHT = {"blocker": 5, "conversion": 2, "polish": 1}


def _r(name: str, blocking: str, how: str) -> dict[str, Any]:
    return {"name": name, "blocking": blocking, "how": how}


def build_checks(shop: dict, counts: dict, collections: list, settings: dict) -> list[dict[str, Any]]:
    """生成检查项与状态。shop/counts/collections 来自实测，settings 来自设置页。"""
    out: list[dict[str, Any]] = []

    def add(name, blocking, status, detail, next_step=""):
        out.append({"name": name, "blocking": blocking, "status": status,
                    "detail": detail, "next_step": next_step})

    # --- 能实测的项 ---
    add("店铺基础信息", "conversion",
        "pass" if shop.get("name") and shop.get("contactEmail") else "fail",
        f"店名={shop.get('name')!r} 邮箱={shop.get('contactEmail')!r}",
        "后台 Settings → General 填店名与客服邮箱" if not shop.get("contactEmail") else "")

    active = counts.get("active", 0)
    add("至少 1 个 ACTIVE 商品", "blocker",
        "pass" if active > 0 else "fail",
        f"当前 ACTIVE={active}，DRAFT={counts.get('draft', 0)}",
        "在审批台批准后去 Shopify 后台把 DRAFT 改为 Active" if active == 0 else "")

    has_collection = len(collections) > 0
    add("集合结构", "conversion",
        "pass" if has_collection else "fail",
        f"已有 {len(collections)} 个集合：{[c['title'] for c in collections[:3]]}",
        "建至少一个商品集合，用于导航与筛选" if not has_collection else "")

    domain = (shop.get("primaryDomain") or {}).get("host", "")
    is_custom = bool(domain) and not domain.endswith(".myshopify.com")
    add("自定义主域名", "conversion",
        "pass" if is_custom else "fail",
        f"当前主域名={domain}",
        "后台 Settings → Domains 连接自定义域名并设为主域名" if not is_custom else "")

    ssl = (shop.get("primaryDomain") or {}).get("sslEnabled")
    add("SSL 已启用", "blocker",
        "pass" if ssl else "fail",
        f"sslEnabled={ssl}",
        "域名连接后 Shopify 自动签发证书；未连接域名则先连接")

    # --- 缺 scope 的项（实测这些查询被拒） ---
    scope_items = [
        ("静态页（About/Contact/FAQ）", "conversion", "read_content",
         "后台 Online Store → Pages 创建"),
        ("导航菜单", "blocker", "read_online_store_navigation",
         "后台 Online Store → Navigation 配置主菜单与页脚菜单"),
        ("主题", "blocker", "read_themes",
         "后台 Online Store → Themes 选择并配置主题"),
        ("法定政策页", "blocker", "read_legal_policies",
         "后台 Settings → Policies 填退款/隐私/服务条款/配送政策"),
        ("博客", "polish", "read_content",
         "后台 Online Store → Blog posts（可选）"),
        ("配送区域与运费", "blocker", "read_shipping",
         "后台 Settings → Shipping and delivery 配配送区域与费率"),
        ("销售市场", "conversion", "read_markets",
         "后台 Settings → Markets 配置目标市场"),
    ]
    for name, blocking, scope, step in scope_items:
        add(name, blocking, "unknown_scope",
            f"缺 scope: {scope}",
            f"1) 后台 Settings → Apps → 你的 app → 加 {scope} 2) 重新安装 app 3) 重跑本检查")

    # --- 无 API 的项 ---
    manual_items = [
        ("支付网关已激活", "blocker", "Settings → Payments 激活 Shopify Payments 或其他网关",
         "无 Admin API"),
        ("税务登记与税率", "blocker", "Settings → Taxes and duties 配置",
         "无 Admin API"),
        ("品牌资产（logo/favicon/色）", "conversion", "Settings → General → Brand assets",
         "无跨主题的品牌资产写 API"),
        ("通知邮件模板", "polish", "Settings → Notifications",
         "无 Admin API"),
        ("真实测试订单", "blocker", "用 Shopify Bogus Gateway 或真实小额下单走一遍结账",
         "需人实际执行"),
    ]
    for name, blocking, step, why in manual_items:
        receipt = settings.get(f"receipt_{name}", {}).get("value") if isinstance(settings.get(f"receipt_{name}"), dict) else settings.get(f"receipt_{name}")
        if receipt:
            add(name, blocking, "pass", f"人工回执: {receipt}", "")
        else:
            add(name, blocking, "manual_required", why, step)

    return out


def score(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """建站就绪度。unknown_* 与 manual_required 都计入分母（不放宽）。"""
    total = sum(WEIGHT[c["blocking"]] for c in checks)
    earned = sum(WEIGHT[c["blocking"]] for c in checks if c["status"] == "pass")
    blockers = [c for c in checks if c["blocking"] == "blocker"]
    blocker_pass = sum(1 for c in blockers if c["status"] == "pass")

    by_status: dict[str, int] = {}
    for c in checks:
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1

    return {
        "readiness_pct": round(earned / total * 100, 1) if total else 0.0,
        "earned": earned,
        "total": total,
        "blockers_pass": blocker_pass,
        "blockers_total": len(blockers),
        "by_status": by_status,
        "ready_for_launch_review": blocker_pass == len(blockers),
    }
