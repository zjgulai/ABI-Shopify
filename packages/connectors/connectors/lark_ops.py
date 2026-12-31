"""飞书运维连接器：日报写入、商品多维表批量入库、Bot 事件路由（品牌无关，默认离线 Dry-Run）。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

# ---------- 飞书日报默认配置（均可通过环境变量或 CLI 参数覆盖） ----------

DEFAULT_DOC_ID = "ClKydwIUYoNSTaxeRS4cJAvinIg"
DEFAULT_DOC_NAME = "Shopify-Agent日报"
DEFAULT_CRED_PATH = Path.home() / ".config" / "shopify-agent" / "feishu_app.json"

DOC_ID = os.environ.get("LARK_DAILY_REPORT_DOC_ID", DEFAULT_DOC_ID)
DOC_NAME = os.environ.get("LARK_DAILY_REPORT_DOC_NAME", DEFAULT_DOC_NAME)
CRED_PATH = Path(os.environ.get("LARK_CRED_PATH", str(DEFAULT_CRED_PATH))).expanduser()
API = os.environ.get("LARK_API_BASE", "https://open.feishu.cn").rstrip("/")

WEEKDAY = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
SECTIONS = ["今日进展", "验证结果", "没做完的"]
FIELDS = ["日期"] + SECTIONS
TYPE_KEY = {1: "page", 2: "text", 3: "heading1", 4: "heading2", 5: "heading3"}
CHUNK = 50  # 飞书创建子块接口单次上限

DEFAULT_BATCH_SIZE = 200

_SECRET_MARKERS = (
    "{{",
    "SECRET",
    "app_secret",
    "sk-",
    "Bearer ",
    "tenant_access_token",
    "shp" + "at_",
    "shp" + "ua_",
    "shp" + "ca_",
    "PRIVATE KEY-----",
)


class UserError(Exception):
    """可读失败：直接把消息给委托方，不吐堆栈。"""


# ==========================================================================
# 1. 飞书日报引擎（Daily Report Engine）
# ==========================================================================


def api(
    path: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
    *,
    method: str | None = None,
    api_base: str | None = None,
) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    resolved_method = method or ("POST" if data is not None else "GET")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        (api_base or API) + path,
        data=data,
        method=resolved_method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        # 严格禁止调用 e.read() 或回显响应正文，防止错误体泄露凭据或租户信息
        raise UserError(f"HTTP {e.code}：请求失败，响应正文不输出")
    except urllib.error.URLError as e:
        raise UserError(f"网络错误：{e.reason}")


def get_token(
    cred: Mapping[str, Any],
    *,
    api_fn: Callable[..., dict[str, Any]] | None = None,
) -> str:
    caller = api_fn or api
    r = caller(
        "/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": cred["app_id"], "app_secret": cred["app_secret"]},
    )
    if r.get("code") != 0:
        raise UserError(f"token 获取失败 code={r.get('code')} {r.get('msg')}")
    return r["tenant_access_token"]


def load_cred(cred_path: Path | str | None = None) -> dict[str, Any]:
    target = Path(cred_path).expanduser() if cred_path is not None else CRED_PATH
    try:
        st = target.stat()
    except FileNotFoundError:
        raise UserError(f"凭据不存在：{target}")
    if st.st_mode & 0o077:
        raise UserError(f"凭据权限过宽 {oct(st.st_mode & 0o777)}，应为 600")
    return json.loads(target.read_text(encoding="utf-8"))


def fetch_blocks(
    token: str,
    doc_id: str,
    *,
    api_fn: Callable[..., dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    caller = api_fn or api
    items: list[dict[str, Any]] = []
    pt: str | None = None
    while True:
        q = f"/open-apis/docx/v1/documents/{doc_id}/blocks?page_size=200"
        if pt:
            q += f"&page_token={pt}"
        r = caller(q, token=token)
        if r.get("code") != 0:
            raise UserError(f"读块失败 code={r.get('code')} {r.get('msg')}")
        d = r["data"]
        items += d.get("items", [])
        if d.get("has_more"):
            pt = d.get("page_token")
        else:
            return items


def block_text(b: Mapping[str, Any]) -> str:
    key = TYPE_KEY.get(b.get("block_type") or 0)
    if not key:
        return ""
    obj = b.get(key) or {}
    return "".join(e.get("text_run", {}).get("content", "") for e in obj.get("elements", []))


def split_page(blocks: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    pages = [b for b in blocks if b["block_type"] == 1]
    if not pages:
        raise UserError("文档缺 page 根块")
    page = pages[0]
    by_id = {b["block_id"]: b for b in blocks}
    try:
        children = [by_id[block_id] for block_id in page["children"]]
    except KeyError:
        raise UserError("根块 children 或对应子块缺失，拒绝按不完整索引写入")
    return page, children


def parse_days(children: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 H2 切日期节。start=H2 块索引，end=节后第一个块索引（不含）。"""
    days: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for i, b in enumerate(children):
        if b["block_type"] == 4:
            if cur:
                cur["end"] = i
                days.append(cur)
            cur = {"title": block_text(b).strip(), "start": i}
    if cur:
        cur["end"] = len(children)
        days.append(cur)
    return days


def text_blocks(s: str) -> list[dict[str, Any]]:
    return [
        {"block_type": 2, "text": {"elements": [{"text_run": {"content": ln}}]}}
        for ln in s.splitlines()
        if ln.strip()
    ]


def build_section(date_h2: str, fields: Mapping[str, str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [
        {"block_type": 4, "heading2": {"elements": [{"text_run": {"content": date_h2}}]}}
    ]
    for sec in SECTIONS:
        out.append({"block_type": 5, "heading3": {"elements": [{"text_run": {"content": sec}}]}})
        out += text_blocks(fields.get(sec, ""))
    return out


def check_secrets(s: str) -> None:
    lowered = s.lower()
    for bad in _SECRET_MARKERS:
        if bad.lower() in lowered:
            raise UserError(f"内容疑似含敏感串（{bad!r}），拒绝写入")


def parse_report(raw: Any) -> tuple[str, dict[str, str]]:
    if not isinstance(raw, dict) or any(not isinstance(v, str) for v in raw.values()):
        raise UserError("日报必须是 JSON 对象且字段值均为文本")
    missing = [k for k in FIELDS if k not in raw]
    extra = [k for k in raw if k not in FIELDS]
    if missing:
        raise UserError(f"JSON 缺字段：{missing}（应为 {FIELDS}）")
    if extra:
        raise UserError(f"JSON 多字段：{extra}（应为 {FIELDS}）")
    date = raw["日期"].strip()
    try:
        parsed_date = dt.date.fromisoformat(date.split("（", 1)[0])
    except ValueError:
        raise UserError("日期必须为 YYYY-MM-DD，可附中文星期")
    date_h2 = f"{parsed_date.isoformat()}（{WEEKDAY[parsed_date.weekday()]}）"
    fields = {k: raw[k].strip() for k in SECTIONS}
    for v in [date_h2, *fields.values()]:
        check_secrets(v)
    return date_h2, fields


def plan_ops(days: list[dict[str, Any]], date_h2: str) -> dict[str, Any]:
    """同日节（可能多节）从后往前删，新内容写到第一节的位置；无则置顶插入。"""
    hits = sorted([d for d in days if d["title"] == date_h2], key=lambda d: d["start"])
    if hits:
        return {
            "delete_ranges": [[d["start"], d["end"]] for d in reversed(hits)],
            "insert_at": hits[0]["start"],
            "replace": True,
        }
    return {"delete_ranges": [], "insert_at": 0, "replace": False}


def delete_range(
    token: str,
    page_id: str,
    start: int,
    end: int,
    *,
    doc_id: str | None = None,
    api_fn: Callable[..., dict[str, Any]] | None = None,
) -> None:
    caller = api_fn or api
    target_doc = doc_id or DOC_ID
    r = caller(
        f"/open-apis/docx/v1/documents/{target_doc}/blocks/{page_id}/children/batch_delete",
        {"start_index": start, "end_index": end},
        token=token,
        method="DELETE",
    )
    if r.get("code") != 0:
        raise UserError(f"删旧节失败 code={r.get('code')} {r.get('msg')}")


def insert_blocks(
    token: str,
    page_id: str,
    blocks: list[dict[str, Any]],
    index: int,
    *,
    doc_id: str | None = None,
    api_fn: Callable[..., dict[str, Any]] | None = None,
) -> None:
    caller = api_fn or api
    target_doc = doc_id or DOC_ID
    for off in range(0, len(blocks), CHUNK):
        chunk = blocks[off : off + CHUNK]
        r = caller(
            f"/open-apis/docx/v1/documents/{target_doc}/blocks/{page_id}/children",
            {"children": chunk, "index": index + off},
            token=token,
        )
        if r.get("code") != 0:
            raise UserError(f"写入失败 code={r.get('code')} {r.get('msg')}")


def verify_day(
    token: str,
    date_h2: str,
    fields: Mapping[str, str],
    *,
    doc_id: str | None = None,
    fetch_blocks_fn: Callable[[str, str], list[dict[str, Any]]] | None = None,
) -> list[str]:
    fetcher = fetch_blocks_fn or fetch_blocks
    children = split_page(fetcher(token, doc_id or DOC_ID))[1]
    hits = [d for d in parse_days(children) if d["title"] == date_h2]
    if len(hits) != 1:
        return [f"❌ 日期节 {date_h2!r} 出现 {len(hits)} 次（应为 1）"]
    seg = children[hits[0]["start"] : hits[0]["end"]]
    issues: list[str] = []
    i = 1
    for sec in SECTIONS:
        if i >= len(seg) or seg[i]["block_type"] != 5 or block_text(seg[i]) != sec:
            issues.append(f"❌ 板块「{sec}」缺失或顺序不对")
            break
        i += 1
        want = [ln for ln in fields[sec].splitlines() if ln.strip()]
        got: list[str] = []
        while i < len(seg) and seg[i]["block_type"] == 2:
            got.append(block_text(seg[i]))
            i += 1
        if got != want:
            issues.append(f"❌ {sec} 条目不符：想要 {len(want)} 条实得 {len(got)} 条")
    if i != len(seg):
        issues.append("日期节包含未核对的额外块")
    return issues or ["✅ 回读一致：3 板块齐全，条目逐字一致"]


def selftest() -> int:
    checks: list[tuple[str, bool]] = []

    def ck(name: str, cond: bool) -> None:
        checks.append((name, bool(cond)))
        print(("PASS  " if cond else "FAIL  ") + name)

    ck("星期映射 周五", WEEKDAY[dt.date(2026, 11, 6).weekday()] == "周五")
    ck("星期映射 周日", WEEKDAY[dt.date(2026, 11, 8).weekday()] == "周日")

    h2, f = parse_report({
        "日期": "2026-11-06",
        "今日进展": "1. a",
        "验证结果": "1. b",
        "没做完的": "1. c",
    })
    ck("日期补星期", h2 == "2026-11-06（周五）")
    ck("字段三板块齐", set(f) == set(SECTIONS))

    sec = build_section(
        "D",
        {"今日进展": "1. a\n\n1.1 b\n", "验证结果": "", "没做完的": "1. c"},
    )
    texts = [block_text(b) for b in sec if b["block_type"] == 2]
    ck("空行剔除", texts == ["1. a", "1.1 b", "1. c"])
    types = [b["block_type"] for b in sec]
    ck("节块序 H2→H3*3", types[0] == 4 and types.count(5) == 3 and types[-1] == 2)

    fake: list[dict[str, Any]] = [{"block_id": "P", "block_type": 1}]
    fake += build_section(
        "2026-11-05（周四）",
        {"今日进展": "1. x", "验证结果": "1. y", "没做完的": "1. z"},
    )
    fake += build_section(
        "2026-11-06（周五）",
        {"今日进展": "2. x", "验证结果": "2. y", "没做完的": ""},
    )
    for i, block in enumerate(fake[1:]):
        block["block_id"] = f"b{i}"
    fake[0]["children"] = [b["block_id"] for b in fake[1:]]
    _, children = split_page(fake)
    days = parse_days(children)
    ck("切出 2 节", len(days) == 2)
    ck(
        "节范围连续",
        days[0]["start"] == 0
        and days[0]["end"] == days[1]["start"]
        and days[1]["end"] == len(children),
    )

    p1 = plan_ops(days, "2026-11-06（周五）")
    ck("同日替换定位", p1["replace"] and p1["insert_at"] == p1["delete_ranges"][0][0])
    p2 = plan_ops(days, "2026-11-07（周六）")
    ck("异日置顶插入", not p2["replace"] and p2["insert_at"] == 0 and not p2["delete_ranges"])

    for bad in ("{{tpl}}", "MySECRET值", "app_secret=1"):
        try:
            check_secrets(bad)
            ck(f"拦截敏感串 {bad[:4]}", False)
        except UserError:
            ck(f"拦截敏感串 {bad[:4]}", True)

    try:
        parse_report({"日期": "2026-11-06"})
        ck("缺字段拒绝", False)
    except UserError:
        ck("缺字段拒绝", True)

    try:
        parse_report({
            "日期": "2026-11-06",
            "今日进展": "1. a",
            "验证结果": "1. b",
            "没做完的": "1. c",
            "多余": "x",
        })
        ck("多字段拒绝", False)
    except UserError:
        ck("多字段拒绝", True)

    fails = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(fails)}/{len(checks)} 绿" + (f"，红：{fails}" if fails else ""))
    return 0 if not fails else 1


def daily_report_main(
    argv: list[str] | None = None,
    *,
    load_cred_fn: Callable[..., dict[str, Any]] | None = None,
    api_fn: Callable[..., dict[str, Any]] | None = None,
    fetch_blocks_fn: Callable[[str, str], list[dict[str, Any]]] | None = None,
    doc_id: str | None = None,
    doc_name: str | None = None,
) -> int:
    ap = argparse.ArgumentParser(description="飞书日报写入工具（默认离线 Dry-Run）")
    ap.add_argument("--selftest", action="store_true", help="离线自证")
    ap.add_argument("--list", action="store_true", help="列出现有日期节")
    ap.add_argument("--file", help="日报 JSON 路径")
    ap.add_argument("--apply", action="store_true", help="真写（默认 dry-run）")
    ap.add_argument("--doc-id", default=None, help="目标飞书文档 ID（覆盖环境变量与默认值）")
    ap.add_argument("--doc-name", default=None, help="目标文档展示名称")
    ap.add_argument("--cred-path", default=None, help="仓外飞书凭据 JSON 路径（须为 0600）")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    resolved_doc_id = a.doc_id or doc_id or DOC_ID
    resolved_doc_name = a.doc_name or doc_name or DOC_NAME
    cred_loader = load_cred_fn or load_cred

    def _read_cred() -> dict[str, Any]:
        if a.cred_path:
            return cred_loader(Path(a.cred_path))
        return cred_loader()

    def _fetch(tok: str, did: str) -> list[dict[str, Any]]:
        if fetch_blocks_fn is not None:
            return fetch_blocks_fn(tok, did)
        return fetch_blocks(tok, did, api_fn=api_fn)

    try:
        if a.list:
            token = get_token(_read_cred(), api_fn=api_fn)
            _, children = split_page(_fetch(token, resolved_doc_id))
            for d in parse_days(children):
                print(f"{d['title']}  ({d['end'] - d['start'] - 1} 块)")
            return 0
        if not a.file:
            ap.print_help()
            return 2

        date_h2, fields = parse_report(json.loads(Path(a.file).read_text(encoding="utf-8")))
        new_blocks = build_section(date_h2, fields)

        print(f"目标：{resolved_doc_name}（{resolved_doc_id}）")
        print(f"日期节：{date_h2}（离线预览，是否替换须应用时读取）")
        for sec in SECTIONS:
            n = len([x for x in fields[sec].splitlines() if x.strip()])
            print(f"  {sec}：{n} 条")
        print("预览：")
        for b in new_blocks:
            t = block_text(b)
            print(("  " if b["block_type"] == 2 else "") + ("# " if b["block_type"] != 2 else "") + t)

        if not a.apply:
            print("\nDRY-RUN：未写入。确认后加 --apply。")
            return 0

        token = get_token(_read_cred(), api_fn=api_fn)
        page, children = split_page(_fetch(token, resolved_doc_id))
        ops = plan_ops(parse_days(children), date_h2)
        for s, e in ops["delete_ranges"]:
            delete_range(token, page["block_id"], s, e, doc_id=resolved_doc_id, api_fn=api_fn)
        insert_blocks(
            token,
            page["block_id"],
            new_blocks,
            ops["insert_at"],
            doc_id=resolved_doc_id,
            api_fn=api_fn,
        )
        issues = verify_day(
            token,
            date_h2,
            fields,
            doc_id=resolved_doc_id,
            fetch_blocks_fn=_fetch,
        )
        for x in issues:
            print(x)
        return 0 if all(x.startswith("✅") for x in issues) else 1
    except UserError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


# ==========================================================================
# 2. 商品多维表入库引擎（Brand-Agnostic Catalog Base Push Engine）
# ==========================================================================


def call_lark_cli(args: list[str]) -> dict[str, Any]:
    proc = subprocess.run(["lark-cli", *args], capture_output=True, text=True)
    payload = json.loads(proc.stdout or "{}")
    if proc.returncode != 0 or not payload.get("ok"):
        raise SystemExit("飞书批次写入失败；请先对账，不要直接重试。")
    return payload


def push_base_records(
    base_token: str,
    table_id: str,
    rows: list[dict[str, Any]],
    label: str,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    call_fn: Callable[[list[str]], dict[str, Any]] | None = None,
) -> None:
    caller = call_fn or call_lark_cli
    step = max(1, batch_size)
    for start in range(0, len(rows), step):
        chunk = rows[start : start + step]
        caller([
            "base",
            "+record-batch-create",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--as",
            "user",
            "--json",
            json.dumps({"create_records": chunk}, ensure_ascii=False),
        ])
        print(f"{label}: {start + len(chunk)}/{len(rows)}", flush=True)


def load_catalog_products(snapshot_dir: Path | str | None) -> list[dict[str, Any]]:
    if snapshot_dir is None or not str(snapshot_dir).strip():
        raise ValueError("缺少 --snapshot-dir 参数")
    rows = json.loads((Path(snapshot_dir) / "products-stable.json").read_text(encoding="utf-8"))
    for r in rows:
        r["商品ID"] = str(r["商品ID"])
        tags = r["标签"]
        r["标签"] = "、".join(tags) if isinstance(tags, list) else str(tags)
        r["描述正文"] = r["描述正文"] or ""
        for key in ("发布时间", "记录更新时间"):
            r[key] = dt.datetime.fromisoformat(r[key]).strftime("%Y-%m-%d %H:%M")
    return rows


def load_catalog_variants(snapshot_dir: Path | str | None) -> list[dict[str, Any]]:
    if snapshot_dir is None or not str(snapshot_dir).strip():
        raise ValueError("缺少 --snapshot-dir 参数")
    rows = json.loads((Path(snapshot_dir) / "variants-stable.json").read_text(encoding="utf-8"))
    for r in rows:
        r["商品ID"] = str(r["商品ID"])
        r["变体ID"] = str(r["变体ID"])
    return rows


def catalog_push_main(
    argv: list[str] | None = None,
    *,
    load_products_fn: Callable[[Path | None], list[dict[str, Any]]] | None = None,
    load_variants_fn: Callable[[Path | None], list[dict[str, Any]]] | None = None,
    call_fn: Callable[[list[str]], dict[str, Any]] | None = None,
) -> int:
    """商品与 SKU 入库预览；只有 --apply 才写飞书，重跑须先对账。"""
    ap = argparse.ArgumentParser(description="商品与 SKU 飞书多维表入库工具（默认离线 Dry-Run）")
    env_snap = os.environ.get("LARK_CATALOG_SNAPSHOT_DIR", "").strip()
    ap.add_argument("--snapshot-dir", type=Path, default=Path(env_snap) if env_snap else None)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--base-token")
    ap.add_argument("--product-table")
    ap.add_argument("--variant-table")
    ap.add_argument("--skip-products", type=int, default=0)
    ap.add_argument("--skip-variants", type=int, default=0)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--products-only", action="store_true")
    group.add_argument("--variants-only", action="store_true")
    a = ap.parse_args(argv)

    if a.skip_products < 0 or a.skip_variants < 0:
        ap.error("跳过条数不得为负数")
    if a.apply and (
        not a.base_token
        or (not a.variants_only and not a.product_table)
        or (not a.products_only and not a.variant_table)
    ):
        ap.error("--apply 必须显式指定 --base-token 和所选数据的目标表")

    products_loader = load_products_fn or load_catalog_products
    variants_loader = load_variants_fn or load_catalog_variants

    batches: list[tuple[str | None, list[dict[str, Any]], str]] = []
    try:
        if not a.variants_only:
            batches.append((a.product_table, products_loader(a.snapshot_dir)[a.skip_products :], "商品"))
        if not a.products_only:
            batches.append((a.variant_table, variants_loader(a.snapshot_dir)[a.skip_variants :], "SKU"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit("快照缺失或字段无效；请用 --snapshot-dir 指定经核验的数据。") from exc

    for _, rows, label in batches:
        print(f"{'APPLY' if a.apply else 'DRY-RUN'} {label}: {len(rows)} 条")
    if not a.apply:
        print("未连接飞书；授权并对账后才可加 --apply。")
        return 0
    for table, rows, label in batches:
        assert table is not None and a.base_token is not None
        push_base_records(a.base_token, table, rows, label, call_fn=call_fn)
    print("完成；本工具不去重，不可盲目重复执行。")
    return 0


# ==========================================================================
# 3. 飞书机器人事件路由引擎（Brand-Agnostic Bot Event Listener Router）
# ==========================================================================


def _default_bot_reply(message_id: str, sender_id: str, content: str) -> None:
    del sender_id
    subprocess.run(
        [
            "lark-cli",
            "im",
            "+messages-reply",
            "--as",
            "bot",
            "--message-id",
            message_id,
            "--text",
            f"已收到你的私聊消息，链路正常。你说的是：{content[:200]}",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def _iter_lark_event_lines(
    event_key: str,
    once_duration: str,
    extra_args: list[str],
) -> Iterable[str]:
    cmd = ["lark-cli", "event", "consume", event_key, "--as", "bot"]
    if once_duration:
        cmd.extend(["--timeout", once_duration])
    cmd.extend(extra_args)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            yield line.rstrip("\r\n")
    finally:
        proc.stdout.close()
        proc.wait()


def bot_event_listener_main(
    argv: list[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    consume_lines: Iterable[str] | None = None,
    reply_fn: Callable[[str, str, str], Any] | None = None,
) -> int:
    """飞书机器人事件监听路由；默认离线 Dry-Run，显式 --apply 且提供 EVENT_KEY 才运行。"""
    args = list(argv) if argv is not None else sys.argv[1:]
    if not args or args[0] != "--apply":
        if "--apply" not in args:
            print("DRY-RUN：未连接飞书；授权后使用 --apply 并从环境提供 EVENT_KEY。")
            return 0
        args = [a for a in args if a != "--apply"]
    else:
        args = args[1:]

    environ = env if env is not None else os.environ
    event_key = (environ.get("EVENT_KEY") or "").strip()
    if not event_key:
        print("ERROR: 请提供订阅事件名 EVENT_KEY", file=sys.stderr)
        return 2

    once_duration = ""
    extra_args: list[str] = []
    if args and not args[0].startswith("--"):
        once_duration = args[0]
        extra_args = args[1:]
    else:
        extra_args = args

    lines = (
        consume_lines
        if consume_lines is not None
        else _iter_lark_event_lines(event_key, once_duration, extra_args)
    )
    responder = reply_fn or _default_bot_reply
    seen: set[str] = set()

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("["):
            continue
        try:
            evt = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(evt, dict):
            continue

        event_id = str(evt.get("event_id") or "").strip()
        if not event_id:
            continue
        if event_id in seen:
            print(f"[dedup] skip replayed event {event_id}")
            continue
        seen.add(event_id)

        print(f"[recv] event {event_id}")
        message_id = str(evt.get("id") or "").strip()
        sender_id = str(evt.get("sender_id") or "")
        content = str(evt.get("content") or "")
        chat_type = str(evt.get("chat_type") or "")

        if chat_type == "p2p" and message_id:
            responder(message_id, sender_id, content)

    return 0


__all__ = [
    "API",
    "CHUNK",
    "CRED_PATH",
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_CRED_PATH",
    "DEFAULT_DOC_ID",
    "DEFAULT_DOC_NAME",
    "DOC_ID",
    "DOC_NAME",
    "FIELDS",
    "SECTIONS",
    "TYPE_KEY",
    "WEEKDAY",
    "UserError",
    "api",
    "block_text",
    "bot_event_listener_main",
    "build_section",
    "call_lark_cli",
    "catalog_push_main",
    "check_secrets",
    "daily_report_main",
    "delete_range",
    "fetch_blocks",
    "get_token",
    "insert_blocks",
    "load_catalog_products",
    "load_catalog_variants",
    "load_cred",
    "parse_days",
    "parse_report",
    "plan_ops",
    "push_base_records",
    "selftest",
    "split_page",
    "text_blocks",
    "verify_day",
]
