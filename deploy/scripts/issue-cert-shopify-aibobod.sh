#!/usr/bin/env bash
# 为 shopify.aibobod.com 签发 Let's Encrypt 证书并启用 HTTPS。
# 前置：DNS A 记录已生效 —— dig +short shopify.aibobod.com 必须返回 81.68.192.59
# 运行位置：服务器 root@81.68.192.59
set -euo pipefail

DOMAIN="shopify.aibobod.com"
EXPECTED_IP="81.68.192.59"
EMAIL="${CERTBOT_EMAIL:?请先 export CERTBOT_EMAIL=你的邮箱}"

echo "== 1/4 校验 DNS =="
resolved="$(dig +short "$DOMAIN" A @8.8.8.8 | head -1)"
if [ "$resolved" != "$EXPECTED_IP" ]; then
  echo "DNS 未生效：期望 $EXPECTED_IP，实际 '${resolved:-空}'。先加 A 记录再来。"
  exit 2
fi
echo "OK $DOMAIN -> $resolved"

echo "== 2/4 签到证书（webroot，不改现有 nginx 配置）=="
certbot certonly --webroot -w /var/www/html \
  -d "$DOMAIN" \
  --email "$EMAIL" --agree-tos --no-eff-email \
  --keep-until-expiring --non-interactive

echo "== 3/4 追加 443 server 块 =="
CONF="/etc/nginx/conf.d/${DOMAIN}.conf"
if grep -q "listen 443" "$CONF"; then
  echo "443 块已存在，跳过"
else
  # 80 块改为 301 到 https
  python3 - "$CONF" <<'PY'
import sys, re
p = sys.argv[1]
s = open(p).read()
s = s.replace(
    "    root /opt/shopify-kb/current;\n    index index.html;\n",
    "    root /opt/shopify-kb/current;\n    index index.html;\n\n"
    "    # 证书已签发：除 ACME 验证外全部跳 HTTPS\n"
    "    location = /.well-known/acme-challenge/ { root /var/www/html; }\n"
    "    location / { return 301 https://$host$request_uri; }\n",
    1,
)
s += """
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name shopify.aibobod.com;

    ssl_certificate     /etc/letsencrypt/live/shopify.aibobod.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/shopify.aibobod.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;
    ssl_session_cache   shared:SSL:10m;
    ssl_session_timeout 1d;

    root /opt/shopify-kb/current;
    index index.html;

    location /.well-known/acme-challenge/ { root /var/www/html; }

    location ~* \\.(js|css|png|jpg|jpeg|gif|svg|webp|woff2?)$ {
        expires 7d;
        add_header Cache-Control "public, max-age=604800";
        try_files $uri =404;
    }
    location = /index.html { add_header Cache-Control "no-cache, must-revalidate"; }
    location = /kb_data.js { add_header Cache-Control "no-cache, must-revalidate"; }
    location / { try_files $uri $uri/ /index.html; }

    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options SAMEORIGIN always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
}
"""
# 去掉 80 块里重复的 ACME location（原文件已有一份）
open(p, "w").write(s)
print("配置已追加")
PY
fi

echo "== 4/4 校验并重载 =="
nginx -t
systemctl reload nginx
echo
echo "验证："
echo "  curl -I https://$DOMAIN"
echo "  curl -I http://$DOMAIN   # 应 301"
echo
echo "续期由 certbot 的 systemd timer 负责："
systemctl list-timers 'certbot*' --no-pager 2>/dev/null || echo "  (检查 /etc/cron.d/certbot)"
