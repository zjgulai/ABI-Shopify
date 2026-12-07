"""MAS 审批台。只读 Shopify，只写决策日志，不发布商品。

依赖只有 mas.core（不含 mcp）—— 本进程不需要也能创建/删除商品。
发布动作必须由人在 Shopify 后台点击，本服务没有发布接口。

安全模型（P0 硬化）：
- 只接受 application/json 的 POST，校验 Origin / Sec-Fetch-Site，防 CSRF
- 请求体上限 64KB，socket 超时 10s，多线程，防慢连接 DoS
- 可选 X-MAS-Proxy-Secret：由反代注入，直连者拿不到管理数据
- 错误不回显内部细节
- 只对 DRAFT 商品允许 approve/reject
- 访问日志记录认证失败、决策、4xx/5xx
"""

from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent           # src/mas/review
ROOT = Path(__file__).resolve().parent.parent.parent  # src/
sys.path.insert(0, str(ROOT))

from mas.core import config as cfg  # noqa: E402
from mas.core import shopify as shop  # noqa: E402
from mas.review import precheck, store  # noqa: E402
from mas import status as agent_status  # noqa: E402

PORT = int(os.environ.get("MAS_REVIEW_PORT", "8099"))
BIND = os.environ.get("MAS_REVIEW_BIND", "127.0.0.1")
# 反代注入的共享密钥。设置后，缺少该头的请求一律 403（同网络其他容器直连也挡住）。
PROXY_SECRET = os.environ.get("MAS_PROXY_SECRET", "").strip()
MAX_BODY = 64 * 1024
SOCKET_TIMEOUT = 10
ALLOWED_ORIGIN = os.environ.get("MAS_ALLOWED_ORIGIN", "").strip()

QUEUE_NODE_FIELDS = """
id title handle vendor productType status tags descriptionHtml
seo { title description }
options { name values }
variants(first: 250) { nodes { id title price compareAtPrice
  inventoryItem { sku } selectedOptions { name value } } }
media(first: 250) { nodes { id mediaContentType
  ... on MediaImage { image { url width height altText } } } }
"""

Q_ONE = """
query($id: ID!) {
  product(id: $id) {
    id title handle vendor productType status tags descriptionHtml
    seo { title description }
    options { name values }
    variants(first: 250) { nodes { id title price compareAtPrice
      inventoryItem { sku } selectedOptions { name value } } }
    media(first: 250) { nodes { id mediaContentType } }
  }
}
"""


Q_STATS = """
query {
  draft: productsCount(query: "status:draft") { count }
  active: productsCount(query: "status:active") { count }
  all: productsCount { count }
}
"""


def live_stats() -> dict[str, int]:
    """实时查 Shopify。账本只能给「创建次数」，存活/发布数必须实时查。"""
    d = shop.graphql(Q_STATS, {})
    return {
        "draft": (d.get("draft") or {}).get("count", 0),
        "active": (d.get("active") or {}).get("count", 0),
        "all": (d.get("all") or {}).get("count", 0),
    }


def agents_payload() -> dict:
    st = live_stats()
    roster = agent_status.snapshot(live_products=st["draft"] + st["active"])
    # published/in_store 是店铺级事实，不是某个 Agent 的产出。写在每个 Agent 上会让
    # 只读 Agent（inspector/seo/dedup）也声称自己发布了 N 个商品。只放 store 级。
    unattributed = agent_status.unattributed_decisions()
    return {
        "ok": True,
        "agents": roster,
        "store": st,
        "unattributed_decisions": unattributed,
    }


def load_queue() -> list[dict]:
    nodes = shop.paginate_products(QUEUE_NODE_FIELDS, query="status:draft")
    decided = store.latest()

    out = []
    for p in nodes:
        chk = precheck.run(p)
        pid = p["id"]
        last = decided.get(pid)
        variants = (p.get("variants") or {}).get("nodes") or []
        prices = [v.get("price") for v in variants if v.get("price")]
        media = (p.get("media") or {}).get("nodes") or []
        imgs = [
            {
                "url": (m.get("image") or {}).get("url"),
                "alt": (m.get("image") or {}).get("altText"),
                "w": (m.get("image") or {}).get("width"),
                "h": (m.get("image") or {}).get("height"),
            }
            for m in media
            if m.get("mediaContentType") == "IMAGE"
        ]
        out.append({
            "id": pid,
            "numeric_id": pid.rsplit("/", 1)[-1],
            "title": p["title"],
            "handle": p["handle"],
            "vendor": p.get("vendor"),
            "product_type": p.get("productType"),
            "tags": p.get("tags") or [],
            "options": p.get("options") or [],
            "variant_count": len(variants),
            "variants": [
                {
                    "title": v.get("title"),
                    "price": v.get("price"),
                    "compare_at_price": v.get("compareAtPrice"),
                    "sku": (v.get("inventoryItem") or {}).get("sku"),
                }
                for v in variants[:30]
            ],
            "price_min": min(float(x) for x in prices) if prices else None,
            "price_max": max(float(x) for x in prices) if prices else None,
            "image_count": len(imgs),
            "images": imgs[:8],
            "description_text": precheck._strip_html(p.get("descriptionHtml") or "")[:1200],
            "precheck": chk,
            "decision": last.get("decision") if last else None,
            "decided_at": last.get("ts") if last else None,
            "note": last.get("note") if last else None,
        })
    # 阻断的排前面（需要处理），已决定的排后面
    out.sort(key=lambda x: (x["decision"] is not None, x["precheck"]["ok"], x["title"]))
    return out


def _access_log(msg: str) -> None:
    """访问日志。没有它，认证失败/CSRF/异常 POST 全不可见，攻击者可慢慢试。"""
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {msg}", flush=True)


class H(BaseHTTPRequestHandler):
    timeout = SOCKET_TIMEOUT  # 慢连接不能永久占住线程

    def log_message(self, fmt, *args):  # 保留默认格式，但要能看见
        _access_log(f"{self.address_string()} {fmt % args}")

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # 点击劫持：审批台不能被别的站嵌进 iframe
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # 客户端断开不是服务端错误

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _deny_proxy(self) -> bool:
        """配置了 PROXY_SECRET 时，只有反代能访问管理接口。

        同 Docker 网络里的其他容器、本机其他进程都能直连 8099；
        这个头让它们拿到 403，而不是整个商品目录。
        """
        if not PROXY_SECRET:
            return False
        if self.headers.get("X-MAS-Proxy-Secret", "") != PROXY_SECRET:
            _access_log(f"DENY proxy-secret missing path={self.path}")
            self._json({"ok": False, "error": "forbidden"}, 403)
            return True
        return False

    def do_GET(self):
        u = urlparse(self.path)
        # /api/health 放行（否则容器 healthcheck 过不了）；其余管理接口要过代理校验
        if u.path != "/api/health" and self._deny_proxy():
            return
        if u.path == "/":
            try:
                html = (HERE / "index.html").read_bytes()
            except FileNotFoundError:
                return self._send(500, b"index.html missing", "text/plain")
            return self._send(200, html, "text/html; charset=utf-8")

        if u.path == "/api/queue":
            try:
                return self._json({"ok": True, "items": load_queue()})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:400]}, 500)

        if u.path == "/api/history":
            pid = (parse_qs(u.query).get("id") or [""])[0]
            return self._json({"ok": True, "items": store.history(pid)})

        if u.path == "/api/agents":
            try:
                return self._json(agents_payload())
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:400]}, 500)

        if u.path == "/api/audit":
            # 只读磁盘上的审计报告，不实时查 Shopify（避免匿名刷消耗配额）
            rp = shop.report_path("MAS_AUDIT_OUT", "mas_audit.json")
            if not rp.exists():
                return self._json({"ok": False, "error": "尚无审计报告，请先运行 inspector"}, 404)
            try:
                d = json.loads(rp.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return self._json({"ok": False, "error": "审计报告损坏"}, 500)
            brief = {k: v for k, v in d.items() if k != "report"}
            brief["ok"] = True
            brief["top"] = d.get("report", [])[:20]
            return self._json(brief)

        if u.path == "/api/seo":
            # 同审计：只读磁盘报告，不实时查 Shopify
            rp = shop.report_path("MAS_SEO_OUT", "mas_seo.json")
            if not rp.exists():
                return self._json({"ok": False, "error": "尚无 SEO 报告，请先运行 seo"}, 404)
            try:
                d = json.loads(rp.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return self._json({"ok": False, "error": "SEO 报告损坏"}, 500)
            brief = {k: v for k, v in d.items() if k != "report"}
            brief["ok"] = True
            brief["top"] = [r for r in d.get("report", []) if r.get("issues")][:20]
            return self._json(brief)

        if u.path == "/api/dedup":
            rp = shop.report_path("MAS_DEDUP_OUT", "mas_dedup.json")
            if not rp.exists():
                return self._json({"ok": False, "error": "尚无去重报告"}, 404)
            try:
                dd = json.loads(rp.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return self._json({"ok": False, "error": "报告损坏"}, 500)
            brief = {k: v for k, v in dd.items() if k != "details"}
            brief["ok"] = True
            brief["groups"] = dd.get("details", [])
            return self._json(brief)

        if u.path == "/api/site":
            rp = shop.report_path("MAS_SITE_OUT", "mas_site.json")
            if not rp.exists():
                return self._json({"ok": False, "error": "尚无建站就绪度报告"}, 404)
            try:
                sd = json.loads(rp.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return self._json({"ok": False, "error": "报告损坏"}, 500)
            sd["ok"] = True
            return self._json(sd)

        if u.path == "/api/health":
            return self._json({
                "ok": True,
                "port": PORT,
                "rules_sha256": precheck.rules_sha256(),
            })

        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/decide":
            return self._send(404, b"not found", "text/plain")
        if self._deny_proxy():
            return

        # --- CSRF：跨站表单能构造合法 JSON 并借浏览器缓存的 Basic 凭据 ---
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            _access_log(f"DENY content-type={ctype!r} path={u.path}")
            return self._json({"ok": False, "error": "需要 application/json"}, 415)

        origin = self.headers.get("Origin", "")
        if ALLOWED_ORIGIN:
            if origin and origin != ALLOWED_ORIGIN:
                _access_log(f"DENY origin={origin!r}")
                return self._json({"ok": False, "error": "forbidden"}, 403)
        sfs = self.headers.get("Sec-Fetch-Site", "")
        if sfs and sfs not in ("same-origin", "none"):
            _access_log(f"DENY sec-fetch-site={sfs!r}")
            return self._json({"ok": False, "error": "forbidden"}, 403)

        # --- 请求体上限：Content-Length 客户端可控，负数会读到 EOF ---
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            _access_log(f"DENY bad content-length={self.headers.get('Content-Length')!r}")
            return self._json({"ok": False, "error": "bad content-length"}, 400)
        if n <= 0 or n > MAX_BODY:
            _access_log(f"DENY content-length={n} (max {MAX_BODY})")
            return self._json({"ok": False, "error": f"body 需在 1..{MAX_BODY} 字节"}, 413)

        try:
            raw = self.rfile.read(n)
            body = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            _access_log("DENY bad json")
            return self._json({"ok": False, "error": "bad json"}, 400)
        if not isinstance(body, dict):
            return self._json({"ok": False, "error": "body 必须是对象"}, 400)

        pid = body.get("product_id")
        decision = body.get("decision")
        if not isinstance(pid, str) or not pid.startswith("gid://shopify/Product/"):
            return self._json({"ok": False, "error": "product_id 必须是 Shopify 商品 GID"}, 400)
        if decision not in ("approve", "reject"):
            return self._json({"ok": False, "error": "需要 decision=approve|reject"}, 400)

        try:
            data = shop.graphql(Q_ONE, {"id": pid})
        except Exception as exc:
            # 服务端记完整异常；客户端只拿通用错误码，不回显店铺域名/API 版本/字段细节
            _access_log(f"ERROR shopify-read pid={pid}: {exc}")
            return self._json({"ok": False, "error": "读取商品失败"}, 500)
        product = data.get("product")
        if not product:
            return self._json({"ok": False, "error": "商品不存在"}, 404)

        # --- 只允许对 DRAFT 决策：ACTIVE 商品记 approve 无意义且有误导性 ---
        status = product.get("status")
        if status != "DRAFT":
            _json_err = f"只允许对 DRAFT 商品决策，当前 status={status}"
            _access_log(f"DENY status={status} pid={pid}")
            return self._json({"ok": False, "error": _json_err}, 409)

        chk = precheck.run(product)
        if decision == "approve" and not chk["ok"]:
            _access_log(f"DENY precheck-block pid={pid} blocks={chk['block_count']}")
            return self._json({
                "ok": False,
                "error": f"预检阻断（{chk['block_count']} 项），不可批准",
                "findings": [f for f in chk["findings"] if f["level"] == "block"][:10],
            }, 409)

        # --- 归因：共享代理凭据下无法区分是谁批的，至少记 IP/UA ---
        proxy_user = self.headers.get("X-Authenticated-User", "").strip()
        # 决策落账时把这次预检的结论一起固化：日后回看「为什么拦/为什么放」
        # 不能靠重跑规则——规则会变，而当初的判断依据必须可追溯。
        rule_ids = sorted({
            f.get("rule_id") or f.get("rule", "")
            for f in chk["findings"]
            if f.get("level") in ("block", "warn")
        })
        raw_review_sec = body.get("review_seconds")
        review_seconds: int | None = None
        if isinstance(raw_review_sec, (int, float)) and not isinstance(raw_review_sec, bool) and raw_review_sec >= 0:
            review_seconds = int(raw_review_sec)
        raw_reason_code = str(body.get("reject_reason_code") or "").strip()
        reject_reason_code = raw_reason_code[:64] if raw_reason_code else None
        raw_run_kind = str(body.get("run_kind") or "real").strip()
        run_kind = raw_run_kind if raw_run_kind in ("real", "test", "synthetic") else "real"

        rec = store.append({
            "product_id": pid,
            "title": product["title"],
            "decision": decision,
            "task_id": str(body.get("task_id") or ""),
            "run_kind": run_kind,
            "attestation": body.get("attestation") or {},
            "reject_reason": str(body.get("reject_reason") or "")[:500],
            "reject_reason_code": reject_reason_code,
            "review_seconds": review_seconds,
            "rules_sha256": precheck.rules_sha256(),
            "rule_ids": rule_ids,
            "precheck_snapshot": {
                "ok": chk["ok"],
                "block_count": chk["block_count"],
                "warn_count": chk["warn_count"],
                "summary": chk["summary"],
            },
            "note": str(body.get("note") or "")[:500],
            "actor": proxy_user or "human",
            "remote_addr": self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
                           or self.address_string(),
            "user_agent": (self.headers.get("User-Agent") or "")[:200],
        })
        _access_log(f"DECIDE {decision} pid={pid} actor={rec['actor']}")
        return self._json({"ok": True, "record": rec})


def main():
    cfg.load_env()
    try:
        cfg.config()
    except RuntimeError as e:
        print(f"[review] 启动失败: {e}", file=sys.stderr)
        raise SystemExit(2)
    print(f"[review] http://127.0.0.1:{PORT}")
    # 多线程：单个慢 Shopify 调用不能阻塞 healthcheck 和其他请求
    srv = ThreadingHTTPServer((BIND, PORT), H)
    srv.daemon_threads = True
    print(f"[review] http://{BIND}:{PORT}  proxy_secret={'on' if PROXY_SECRET else 'off'}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
