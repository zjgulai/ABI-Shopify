"""Shopify 凭据与 API 版本配置。不依赖 mcp，可被 review 进程单独导入。"""

from __future__ import annotations

import os
import time
from pathlib import Path

import requests

API_VERSION = os.environ.get("SHOPIFY_API_VERSION", "2026-10")
ENV_FILE = Path(os.environ.get("MAS_ENV_FILE", "~/.shopify-mas/env")).expanduser()

_token_cache: dict[str, tuple[str, float]] = {}


def load_env() -> None:
    """把 env 文件读进环境变量。token 不进仓库、不进命令行参数。"""
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def token(domain: str) -> str:
    """取 token。静态 shpat_ 优先，否则用 client credentials 换 24h token（带缓存）。"""
    static = os.environ.get("SHOPIFY_ADMIN_TOKEN", "").strip()
    if static:
        return static

    cid = os.environ.get("SHOPIFY_CLIENT_ID", "").strip()
    secret = os.environ.get("SHOPIFY_CLIENT_SECRET", "").strip()
    if not cid or not secret:
        raise RuntimeError(
            "缺少凭据：需要 SHOPIFY_ADMIN_TOKEN，或 SHOPIFY_CLIENT_ID + SHOPIFY_CLIENT_SECRET。"
            f"请检查 {ENV_FILE}"
        )

    cached = _token_cache.get(domain)
    if cached and cached[1] > time.time() + 300:
        return cached[0]

    resp = requests.post(
        f"https://{domain}/admin/oauth/access_token",
        data={"grant_type": "client_credentials", "client_id": cid, "client_secret": secret},
        timeout=30,
    )
    if resp.status_code != 200:
        hint = ""
        if resp.status_code == 400 and "shop_not_permitted" in resp.text:
            hint = "（app 与该店铺不在同一组织，client credentials 不适用）"
        raise RuntimeError(f"换取 token 失败 HTTP {resp.status_code}{hint}: {resp.text[:300]}")
    body = resp.json()
    access = body.get("access_token", "")
    if not access.startswith("shpat_"):
        raise RuntimeError(f"返回的 token 前缀异常: {access[:6] if access else 'empty'}")
    _token_cache[domain] = (access, time.time() + int(body.get("expires_in", 86000)))
    return access


def config() -> tuple[str, str]:
    """返回 (domain, token)。"""
    domain = os.environ.get("SHOPIFY_STORE_DOMAIN", "").strip()
    if not domain:
        raise RuntimeError(f"缺少 SHOPIFY_STORE_DOMAIN，请检查 {ENV_FILE}")
    if not domain.endswith(".myshopify.com"):
        raise RuntimeError(
            "SHOPIFY_STORE_DOMAIN 必须是 *.myshopify.com 形式的店铺域名，"
            f"当前值长度 {len(domain)}，dot 数 {domain.count('.')}。"
            "注意：client id / client secret 不是域名。"
        )
    return domain, token(domain)


def store_domain() -> str:
    """只要域名，不要 token。用于拼 admin_url 等场景。"""
    return config()[0]


def access_scopes() -> list[str]:
    """当前 app 实际被授予的 scope。用于上线前核对是否误含 write_*。"""
    from .shopify import graphql

    data = graphql("{ currentAppInstallation { accessScopes { handle } } }", {})
    return sorted(
        s["handle"]
        for s in ((data.get("currentAppInstallation") or {}).get("accessScopes") or [])
    )
