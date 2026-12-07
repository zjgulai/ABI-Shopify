# -*- coding: utf-8 -*-
import os, re, json, glob, hashlib
from pathlib import Path
EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")
def strip_emoji(s):
    return EMOJI_RE.sub("", s) if isinstance(s, str) else s
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,"_rag")

def parse_fm(txt):
    meta={}; body=txt
    if txt.startswith("---"):
        end=txt.find("\n---",3)
        if end!=-1:
            fm=txt[3:end]; body=txt[end+4:]
            for line in fm.splitlines():
                m=re.match(r"\s*([A-Za-z_]+):\s*(.*)", line)
                if not m: continue
                k,v=m.group(1),m.group(2).strip()
                v=re.sub(r"\s{2,}#.*$","",v).strip()
                if v.startswith("[") and v.endswith("]"):
                    v=[x.strip() for x in v[1:-1].split(",") if x.strip()]
                else:
                    v=v.strip().strip('"')
                meta[k]=v
    return meta, body

def chunks_from(path):
    rel=os.path.relpath(path,ROOT)
    meta,body=parse_fm(strip_emoji(open(path,encoding="utf-8").read()))
    title=meta.get("title") or os.path.basename(path)
    # split by level-2 headings
    parts=re.split(r"\n(?=## )", body)
    out=[]
    for i,part in enumerate(parts):
        text=part.strip()
        if len(text)<15: continue
        hm=re.match(r"##\s+(.*)", text)
        section=hm.group(1).strip() if hm else "(intro)"
        # clean body text (strip the heading line for the field but keep in text)
        cid=hashlib.md5((rel+"#"+str(i)+section).encode()).hexdigest()[:12]
        out.append({
            "id":cid,
            "doc_title":title,
            "section":section,
            "stage":meta.get("stage",""),
            "layer":meta.get("layer",""),
            "tags":meta.get("tags",[]) if isinstance(meta.get("tags",[]),list) else [],
            "sources":meta.get("sources",[]) if isinstance(meta.get("sources",[]),list) else [],
            "summary":meta.get("summary",""),
            "source_file":rel,
            "text":text,
            "char_len":len(text),
        })
    return out

ALLOWED_TOP_DIRS = frozenset({
    "00-战略与定位", "01-选品与市场调研", "02-建站与基础设施",
    "03-商品上架与Listing", "04-内容与素材生产", "05-营销与引流",
    "06-转化优化CRO", "07-数据与归因", "08-订单履约与供应链",
    "09-客户与会员运营", "10-自动化编排", "90-AI能力地图",
    "91-合规与风控", "92-组织与SOP",
})
ALLOWED_ROOT_DOCS = frozenset({
    "README.md", "Codex交接执行手册.md", "PRD_ABI智能化独立站.md", "项目总览与收敛.md",
})
EXCLUDED_DIRS = frozenset({
    "_rag", "_sources", "_diagrams", "_build", "tools", "marketplace", "site", "skills",
})


def should_index_md(path: str, *, root=None) -> bool:
    """生成器与 baseline 共用的来源白名单；相对路径以 kb 根目录为基准。"""
    try:
        base = Path(ROOT if root is None else root)
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = base / candidate
        relatives = (candidate.relative_to(base), candidate.resolve().relative_to(base.resolve()))
    except (TypeError, ValueError, OSError, RuntimeError):
        return False
    for rel in relatives:
        parts = rel.parts
        if rel.suffix != ".md" or any(
            "(1)" in part or part.startswith(".") or part in EXCLUDED_DIRS for part in parts
        ):
            return False
        if len(parts) == 1:
            if parts[0] not in ALLOWED_ROOT_DOCS:
                return False
        elif not parts or parts[0] not in ALLOWED_TOP_DIRS:
            return False
    return True


def main() -> None:
    os.makedirs(OUT,exist_ok=True)
    allc=[]
    for p in sorted(glob.glob(ROOT+"/**/*.md",recursive=True)):
        if not should_index_md(p): continue
        allc.extend(chunks_from(p))

    with open(os.path.join(OUT,"chunks.jsonl"),"w",encoding="utf-8") as f:
        for c in allc:
            f.write(json.dumps(c,ensure_ascii=False)+"\n")

    # stats
    docs=len(set(c["source_file"] for c in allc))
    lens=[c["char_len"] for c in allc]
    avg_len=sum(lens)//len(lens) if lens else 0
    stages=sorted(set(c["stage"] for c in allc if c["stage"]))
    readme=f"""---
title: RAG 切块层说明
type: meta
updated: 2026-06-30
summary: 知识库的 RAG 就绪切块。chunks.jsonl 每行一个块,含 stage/tags/sources/summary 元数据,可直接做向量化与按节点路由。
---

# _rag — RAG 切块层

- **chunks.jsonl**:{len(allc)} 个块,来自 {docs} 个文档;每行一个 JSON。
- 切块粒度:按 Markdown 的 `## 一级小节`,每块尽量自洽。
- 字段:`id, doc_title, section, stage, layer, tags[], sources[], summary, source_file, text, char_len`。
- 用法:对 `text` 做 embedding;用 `stage/tags/sources` 做过滤与按节点路由;`summary` 可作卡片/重排序信号。
- 平均块长 ≈ {avg_len} 字符(min {min(lens)} / max {max(lens)})。

> 重建命令:见 `_build/build_rag.py`(本仓库脚本,解析 frontmatter + 按小节切块)。
"""
    open(os.path.join(OUT,"README.md"),"w",encoding="utf-8").write(readme)

    print("chunks:",len(allc),"| docs:",docs)
    print("avg_len:",avg_len,"min:",min(lens),"max:",max(lens))
    print("stages covered:",len(stages))
    # validate jsonl
    ok=sum(1 for _ in open(os.path.join(OUT,"chunks.jsonl"),encoding="utf-8"))
    print("\njsonl lines:",ok,"= chunks:",ok==len(allc))


if __name__ == "__main__":
    main()
