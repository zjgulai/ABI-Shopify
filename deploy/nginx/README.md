# nginx 配置（待备案通过后启用）

`social.sagegogo.com.conf` 已写好但**当前不生效**：80 与 443 都被腾讯云按 Host 头拦截，
起 nginx 也访问不了。2026-10-31 实测：带任意域名 Host 头返回 302 → webblock.html，
裸 IP 放行。

## 启用步骤（备案通过后）

```bash
# 1. 生成认证凭据（用户名自定）
htpasswd -B -c /etc/nginx/.htpasswd_mas masadmin

# 2. 签发证书
apt-get install -y certbot python3-certbot-nginx   # 或 TencentOS: dnf install certbot
certbot certonly --nginx -d social.sagegogo.com

# 3. 装配置
ln -sf /opt/shopify-mas/deploy/nginx/social.sagegogo.com.conf \
       /etc/nginx/conf.d/social.sagegogo.com.conf
nginx -t && systemctl enable --now nginx && systemctl reload nginx
```

## 备案通过后还需要改一处

MAS 容器当前只绑 `127.0.0.1:8099`，nginx 在宿主机上可以访问它——**不需要改 compose**。
但如果后续把 MAS 也容器化到 nginx 的网络里，则要改成容器名访问。

## 为什么加 basic auth

MAS 应用层无认证。一旦经公网可达，任何访问者可以：
- `GET /api/queue` 读到 54 个商品的标题、价格、SKU、图片、描述
- `POST /api/decide` 批准或打回商品

容器里持有 `write_products` token，所以暴露面不止数据泄露。
