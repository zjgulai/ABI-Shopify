#!/usr/bin/env python3
"""飞书日报写入工具：JSON → 飞书 docx「Shopify-Agent日报」，幂等，同日替换。

用法：
  python3 scripts/lark_daily_report.py --selftest            # 离线自证，全绿才可用
  python3 scripts/lark_daily_report.py --list                # 列出文档里现有日期节
  python3 scripts/lark_daily_report.py --file report.json    # dry-run 预览，不写入
  python3 scripts/lark_daily_report.py --file report.json --apply   # 真写 + 回读核对

JSON 格式（恰好 4 个字段，条目内用换行分行）：
  {"日期": "2026-11-06",
   "今日进展": "1. ...\n1.1 ...",
   "验证结果": "1. ...\n2. ...",
   "没做完的": "1. ..."}

行为约定：
  - 新日期节插到文档顶部；同日期节已存在则整节替换（重跑即修正，不重复）
  - 新节块序：H2 日期 → H3 今日进展/验证结果/没做完的 → 各自条目文本块
  - apply 非事务：删旧节→写新节→回读核对；失败后先回读对账，不能假定自动恢复
红线：
  - 凭据只读 ~/.config/shopify-agent/feishu_app.json（0600，仓外），不打印不落日志
  - 默认离线预览；--list 只读联网；只有 --apply 才对外写入
  - 内容含疑似敏感串（{{、SECRET 等）直接拒绝
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

DOC_ID = "ClKydwIUYoNSTaxeRS4cJAvinIg"
DOC_NAME = "Shopify-Agent日报"
CRED_PATH = Path.home() / ".config" / "shopify-agent" / "feishu_app.json"
API = "https://open.feishu.cn"
WEEKDAY = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
SECTIONS = ["今日进展", "验证结果", "没做完的"]
FIELDS = ["日期"] + SECTIONS
TYPE_KEY = {1: "page", 2: "text", 3: "heading1", 4: "heading2", 5: "heading3"}
CHUNK = 50  # 飞书创建子块接口单次上限


class UserError(Exception):
    """可读失败：直接把消息给委托方，不吐堆栈。"""


# ---------- 网络 ----------

def api(path: str, body: dict | None = None, token: str | None = None, *, method: str | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    method = method or ("POST" if data is not None else "GET")
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Content-Type": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise UserError(f"HTTP {e.code}：请求失败，响应正文不输出")
    except urllib.error.URLError as e:
        raise UserError(f"网络错误：{e.reason}")


def get_token(cred: dict) -> str:
    r = api("/open-apis/auth/v3/tenant_access_token/internal",
            {"app_id": cred["app_id"], "app_secret": cred["app_secret"]})
    if r.get("code") != 0:
        raise UserError(f"token 获取失败 code={r.get('code')} {r.get('msg')}")
    return r["tenant_access_token"]


def load_cred() -> dict:
    try:
        st = CRED_PATH.stat()
    except FileNotFoundError:
        raise UserError(f"凭据不存在：{CRED_PATH}")
    if st.st_mode & 0o077:
        raise UserError(f"凭据权限过宽 {oct(st.st_mode & 0o777)}，应为 600")
    return json.loads(CRED_PATH.read_text())


def fetch_blocks(token: str, doc_id: str) -> list[dict]:
    items, pt = [], None
    while True:
        q = f"/open-apis/docx/v1/documents/{doc_id}/blocks?page_size=200"
        if pt:
            q += f"&page_token={pt}"
        r = api(q, token=token)
        if r.get("code") != 0:
            raise UserError(f"读块失败 code={r.get('code')} {r.get('msg')}")
        d = r["data"]
        items += d.get("items", [])
        if d.get("has_more"):
            pt = d.get("page_token")
        else:
            return items


# ---------- 纯函数（selftest 覆盖这里） ----------

def block_text(b: dict) -> str:
    key = TYPE_KEY.get(b.get("block_type") or 0)
    if not key:
        return ""
    obj = b.get(key) or {}
    return "".join(e.get("text_run", {}).get("content", "") for e in obj.get("elements", []))


def split_page(blocks: list[dict]) -> tuple[dict, list[dict]]:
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


def parse_days(children: list[dict]) -> list[dict]:
    """按 H2 切日期节。start=H2 块索引，end=节后第一个块索引（不含）。"""
    days: list[dict] = []
    cur: dict | None = None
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


def text_blocks(s: str) -> list[dict]:
    return [{"block_type": 2,
             "text": {"elements": [{"text_run": {"content": ln}}]}}
            for ln in s.splitlines() if ln.strip()]


def build_section(date_h2: str, fields: dict[str, str]) -> list[dict]:
    out = [{"block_type": 4,
            "heading2": {"elements": [{"text_run": {"content": date_h2}}]}}]
    for sec in SECTIONS:
        out.append({"block_type": 5,
                    "heading3": {"elements": [{"text_run": {"content": sec}}]}})
        out += text_blocks(fields.get(sec, ""))
    return out


def parse_report(raw: dict) -> tuple[str, dict[str, str]]:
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


def check_secrets(s: str) -> None:
    for bad in ("{{", "SECRET", "app_secret", "sk-", "Bearer ", "tenant_access_token",
                "shpat_", "shpua_", "shpca_", "PRIVATE KEY-----"):
        if bad.lower() in s.lower():
            raise UserError(f"内容疑似含敏感串（{bad!r}），拒绝写入")


def plan_ops(days: list[dict], date_h2: str) -> dict:
    """同日节（可能多节）从后往前删，新内容写到第一节的位置；无则置顶插入。"""
    hits = sorted([d for d in days if d["title"] == date_h2], key=lambda d: d["start"])
    if hits:
        return {"delete_ranges": [[d["start"], d["end"]] for d in reversed(hits)],
                "insert_at": hits[0]["start"], "replace": True}
    return {"delete_ranges": [], "insert_at": 0, "replace": False}


# ---------- 写入 ----------

def delete_range(token: str, page_id: str, start: int, end: int) -> None:
    r = api(f"/open-apis/docx/v1/documents/{DOC_ID}/blocks/{page_id}/children/batch_delete",
            {"start_index": start, "end_index": end}, token=token, method="DELETE")
    if r.get("code") != 0:
        raise UserError(f"删旧节失败 code={r.get('code')} {r.get('msg')}")


def insert_blocks(token: str, page_id: str, blocks: list[dict], index: int) -> None:
    for off in range(0, len(blocks), CHUNK):
        chunk = blocks[off:off + CHUNK]
        r = api(f"/open-apis/docx/v1/documents/{DOC_ID}/blocks/{page_id}/children",
                {"children": chunk, "index": index + off}, token=token)
        if r.get("code") != 0:
            raise UserError(f"写入失败 code={r.get('code')} {r.get('msg')}")


def verify_day(token: str, date_h2: str, fields: dict[str, str]) -> list[str]:
    children = split_page(fetch_blocks(token, DOC_ID))[1]
    hits = [d for d in parse_days(children) if d["title"] == date_h2]
    if len(hits) != 1:
        return [f"❌ 日期节 {date_h2!r} 出现 {len(hits)} 次（应为 1）"]
    seg = children[hits[0]["start"]:hits[0]["end"]]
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


# ---------- CLI ----------

def selftest() -> int:
    checks: list[tuple[str, bool]] = []

    def ck(name: str, cond: bool) -> None:
        checks.append((name, bool(cond)))
        print(("PASS  " if cond else "FAIL  ") + name)

    ck("星期映射 周五", WEEKDAY[dt.date(2026, 11, 6).weekday()] == "周五")
    ck("星期映射 周日", WEEKDAY[dt.date(2026, 11, 8).weekday()] == "周日")

    h2, f = parse_report({"日期": "2026-11-06", "今日进展": "1. a",
                          "验证结果": "1. b", "没做完的": "1. c"})
    ck("日期补星期", h2 == "2026-11-06（周五）")
    ck("字段三板块齐", set(f) == set(SECTIONS))

    sec = build_section("D", {"今日进展": "1. a\n\n1.1 b\n", "验证结果": "", "没做完的": "1. c"})
    texts = [block_text(b) for b in sec if b["block_type"] == 2]
    ck("空行剔除", texts == ["1. a", "1.1 b", "1. c"])
    types = [b["block_type"] for b in sec]
    ck("节块序 H2→H3*3", types[0] == 4 and types.count(5) == 3 and types[-1] == 2)

    fake = [{"block_id": "P", "block_type": 1}]
    fake += build_section("2026-11-05（周四）",
                          {"今日进展": "1. x", "验证结果": "1. y", "没做完的": "1. z"})
    fake += build_section("2026-11-06（周五）",
                          {"今日进展": "2. x", "验证结果": "2. y", "没做完的": ""})
    for i, block in enumerate(fake[1:]):
        block["block_id"] = f"b{i}"
    fake[0]["children"] = [b["block_id"] for b in fake[1:]]
    _, children = split_page(fake)
    days = parse_days(children)
    ck("切出 2 节", len(days) == 2)
    ck("节范围连续", days[0]["start"] == 0 and days[0]["end"] == days[1]["start"]
       and days[1]["end"] == len(children))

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
        parse_report({"日期": "2026-11-06", "今日进展": "1. a", "验证结果": "1. b",
                      "没做完的": "1. c", "多余": "x"})
        ck("多字段拒绝", False)
    except UserError:
        ck("多字段拒绝", True)

    fails = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(fails)}/{len(checks)} 绿" + (f"，红：{fails}" if fails else ""))
    return 0 if not fails else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Shopify-Agent 飞书日报写入工具")
    ap.add_argument("--selftest", action="store_true", help="离线自证")
    ap.add_argument("--list", action="store_true", help="列出现有日期节")
    ap.add_argument("--file", help="日报 JSON 路径")
    ap.add_argument("--apply", action="store_true", help="真写（默认 dry-run）")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    try:
        if a.list:
            token = get_token(load_cred())
            _, children = split_page(fetch_blocks(token, DOC_ID))
            for d in parse_days(children):
                print(f"{d['title']}  ({d['end'] - d['start'] - 1} 块)")
            return 0
        if not a.file:
            ap.print_help()
            return 2

        date_h2, fields = parse_report(json.loads(Path(a.file).read_text()))
        new_blocks = build_section(date_h2, fields)

        print(f"目标：{DOC_NAME}（{DOC_ID}）")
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

        token = get_token(load_cred())
        page, children = split_page(fetch_blocks(token, DOC_ID))
        ops = plan_ops(parse_days(children), date_h2)
        for s, e in ops["delete_ranges"]:
            delete_range(token, page["block_id"], s, e)
        insert_blocks(token, page["block_id"], new_blocks, ops["insert_at"])
        issues = verify_day(token, date_h2, fields)
        for x in issues:
            print(x)
        return 0 if all(x.startswith("✅") for x in issues) else 1
    except UserError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
