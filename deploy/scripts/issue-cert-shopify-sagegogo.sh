#!/usr/bin/env bash
# 为 shopify.sagegogo.com 签发 Let's Encrypt 证书并启用 HTTPS。
# 运行位置：服务器 root@81.68.192.59（不在本机跑，脚本不碰任何凭据文件）
#
# 用法：bash issue-cert-shopify-sagegogo.sh <最终 vhost 的绝对路径>
#   例：bash issue-cert-shopify-sagegogo.sh /opt/shopify-kb-app/current/deploy/nginx/shopify.sagegogo.com.conf
#
# 为什么需要 bootstrap：最终 vhost 里写了 ssl_certificate，证书没签下来时
# nginx -t 直接失败，而 certbot webroot 又要求 80 端口已在听这个 server_name。
# 所以先装一个只跑 80 的引导块完成验证，签成后再换成完整 vhost。
set -euo pipefail

DOMAIN="shopify.sagegogo.com"
EXPECTED_IP="${EXPECTED_IP:-81.68.192.59}"
FINAL_CONF="${1:?用法: $0 <最终 vhost 绝对路径>}"
BOOTSTRAP_CONF="/etc/nginx/conf.d/${DOMAIN}.bootstrap.conf"
PROD_CONF="/etc/nginx/conf.d/${DOMAIN}.conf"

# 实测本机 /etc/letsencrypt/renewal/*.conf 里不存 email，账号是复用已注册目录的。
# 硬要 CERTBOT_EMAIL 会在“账号已存在、只缺邮箱”这台机器上白白卡死签发；
# 但账号真不存在时非交互模式无法注册，必须 fail-closed 交回人工。
CERTBOT_EMAIL_ARGS=()
if [ -n "${CERTBOT_EMAIL:-}" ]; then
  CERTBOT_EMAIL_ARGS=(--email "$CERTBOT_EMAIL")
elif ! compgen -G "/etc/letsencrypt/accounts/*/*/*" > /dev/null; then
  echo "无 Let's Encrypt 账号，请 export CERTBOT_EMAIL=你的邮箱 后重跑（非交互模式无法注册）"
  exit 3
fi

[ -f "$FINAL_CONF" ] || { echo "找不到最终 vhost: $FINAL_CONF"; exit 2; }

echo "== 1/4 校验 DNS =="
resolved="$(dig +short "$DOMAIN" A @8.8.8.8 | head -1)"
if [ "$resolved" != "$EXPECTED_IP" ]; then
  echo "DNS 未生效：期望 $EXPECTED_IP，实际 '${resolved:-空}'"
  exit 2
fi
echo "OK $DOMAIN -> $resolved"

echo "== 2/4 装 80 端口引导块 =="
cat > "$BOOTSTRAP_CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${DOMAIN};
    location /.well-known/acme-challenge/ { root /var/www/html; }
    location / { return 404; }
}
EOF
nginx -t && systemctl reload nginx
mkdir -p /var/www/html/.well-known/acme-challenge

echo "== 3/4 签发证书 =="
certbot certonly --webroot -w /var/www/html \
  -d "$DOMAIN" \
  ${CERTBOT_EMAIL_ARGS[@]+"${CERTBOT_EMAIL_ARGS[@]}"} --agree-tos --no-eff-email \
  --keep-until-expiring --non-interactive

echo "== 4/4 切换到完整 vhost =="
rm -f "$BOOTSTRAP_CONF"
install -m 0644 "$FINAL_CONF" "$PROD_CONF"
nginx -t && systemctl reload nginx

echo
echo "验证："
echo "  curl -I https://$DOMAIN          # 期望 200，证书 CN=$DOMAIN"
echo "  curl -I http://$DOMAIN           # 期望 301"
echo "  curl -s -o /dev/null -w '%{http_code}\\n' https://$DOMAIN/server.py   # 期望 403/404"
echo
echo "续期由服务器既有 certbot-renew.timer 负责："
systemctl list-timers 'certbot*' --no-pager 2>/dev/null || echo "  (检查 /etc/cron.d/certbot)"
