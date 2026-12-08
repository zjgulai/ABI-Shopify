# 经营知识库站点 · 腾讯云生产部署方案（shopify.sagegogo.com）

制定时间：2026-12-08　目标主机：`81.68.192.59`（腾讯云轻量，`VM-0-5-tencentos`）
本方案只描述取证事实与待执行动作；标注 `【决策】` 的条目在得到确认前一律不动服务器。

## 0. 边界与前提

- 生产入口改为 `https://shopify.sagegogo.com`。**不再向旧目标部署**：`43.163.92.244:22222` / `platform-shopify.luteos.com`。
- GitHub 仓库不变：`https://github.com/zjgulai/ABI-Shopify`，分支 `codex/prd2-operating-workbench`。
- 凭据：SSH 私钥 `key_20261027.pem`（用户所述路径 `Sagehub/developID` 实际为 `Sage_hub/developID`，文件名含下划线）。密钥不入库、不写入脚本默认值，按 `AGENTS.md` 零凭据入仓执行。
- 本机 `.ssh/config` 对 `81.68.192.59` 预设 `User BoBo`，命令里显式写 `root@` 才能覆盖。

## 1. 服务器现状（实测取证，全部只读）

| 维度 | 实测值 |
|---|---|
| 系统 | TencentOS Server 4，内核 6.6.117，x86_64，运行 41 天 |
| 资源 | 16 核 / 62 GiB 内存 / 500 GB 根盘（已用 37 GB，余 463 GB），load 0.4 |
| 容器 | Docker 29.7.0 + Compose 5.4.0；26 个容器（24 运行）；镜像 122 个共 20.39 GB，**可回收 10.5 GB(51%)** |
| 入口 | 主机 systemd nginx 1.26.3 独占 80/443；其余服务一律绑 `127.0.0.1:<高端口>` 由 nginx 反代 |
| 网关 | `00-default-deny.conf` 仅在 **80** 端口设 `default_server → return 444`；**443 无 default_server** |
| 证书 | Let's Encrypt + certbot webroot(`/var/www/html`)，`certbot-renew.timer` 每日 13:00 续期 |
| 防火墙 | firewalld / nftables 均 inactive，暴露面由「只绑回环」+ 云安全组控制 |
| 端口占用 | 8001 8010 8011 8012 8088 8090 8091 8092 8099 9443 9444 13000 18000 3101 3102 3201 3202 37405 |
| DNS | `shopify.sagegogo.com`、`shopify.aibobod.com`、`social.sagegogo.com`、`sagegogo.com` 均已指向本机 |
| 定时任务 | 仅腾讯云 stargate + 一条 kb-nativo 经验抽取 cron，无本项目的 cron |

同机已有产品（互不相干，14 个 /opt 应用目录）：`sage`(主站/staging/docker-preview/logto-prod/logto-staging/workflow/sms-webhook/patch)、`kb-workbench`(8010)、`kb-nativo`(8011/8012)、`paper2skills-workbench`(8092)、`native-ai-organ`(8091)、`sanbao-orgmap`(8088)、**`shopify-mas`(8099)**、**`shopify-kb`(静态，无容器)**。

命名约定（照抄以融入现状）：`/opt/<app>/{releases,shared,current}` + 镜像 tag `<name>:<shortsha>-<yyyymmdd>` + 每应用独立 bridge 网络 + `restart=unless-stopped` + 只暴露回环。

### 1.1 本项目在本机的既有落点

- **MAS 审批台**：容器 `shopifymas`（`shopify-mas:latest`，`127.0.0.1:8099`，卷 `shopify-mas-data:/data`，secrets 绑定 `/opt/shopify-mas/deploy/mas/secrets/mas_env`），无公网 vhost，仅 SSH 隧道 —— 与 `AGENTS.md` 红线一致，**本次不动**。
- **KB 站点**：`/opt/shopify-kb/`，`current → releases/20261031T1310-refactor`，由主机 nginx 以**纯静态**方式托管，同时挂两个 vhost：公网 `shopify.aibobod.com`、回环 `99-kb-local-preview.conf`(127.0.0.1:8090)。**不是容器**。
- `deploy/nginx/social.sagegogo.com.conf`（MAS 公网入口模板）在仓库里但**服务器上未安装**，符合其文件头的自述。

## 2. 必须先修的生产缺陷（P0）

1. **源码与部署配置公网可下载**。现网 `https://shopify.aibobod.com/server.py` 返回 200 / 4181 字节，`/deploy/Dockerfile` 返回 200 / 2061 字节；后者 sha256 前缀 `bed4380d6db86e77`，与仓库 `kb/site/deploy/Dockerfile` **完全一致**，证实 release 目录就是 `kb/site` 的整目录 rsync。这直接违反红线「`kb/site/server.py` 静态路由必须走安全白名单，禁止暴露 `.py` 源码与部署配置」。
2. **线上仍有 `*(1)*` 副本**：`index(1).html`(83558 B)、`kb_data(1).js`(1266075 B) 可公网读取，违反零副本红线。
3. **线上是 10-31 的旧版**：`current/index.html` sha256 前缀 `0a4ab193f51d82b8b05e`，无 `ui.css`，青金石重设计（`DESIGN.md` 落地）尚未上线。
4. **443 缺 default_server**：伪造 SNI/Host 会被 `ad.sagegogo.com` 的 server 块接走（实测 `-k` 请求返回 `Sage KB Workbench` 页且证书 CN=ad.sagegogo.com）。新增 vhost 后这个缺口依旧存在，属独立加固项。
5. **备案现实**：从公网实测 `ad.sagegogo.com` / `voc.sagegogo.com` 返回 200 且证书校验通过；`shopify.aibobod.com` TLS 握手被重置（连接建立后 SSL_ERROR_SYSCALL），`shopify.sagegogo.com` 能完成 TLS 握手、仅因无 vhost 而回了 ad 的证书。**结论：sagegogo.com 侧备案可用，aibobod 侧公网不可达**——换域名的前提是实测成立的，不是推测。

## 3. 目标形态

```
公网 ──TLS(LE 证书 shopify.sagegogo.com)──▶ 主机 nginx ──proxy_pass──▶ 127.0.0.1:8095
                                                                              │
                                            容器 shopifykb (shopify-kb:<sha>-<date>)
                                            Flask+gunicorn，仅 /api/health + 静态白名单可出
```

- 容器化本身是 P0-1 的结构性修复：`server.py` 只在容器内被 gunicorn 加载，HTTP 侧由 `is_safe_static_path` 白名单裁决，物理上无法再被当作静态文件下载。
- 新增资源全部带 `shopify-kb` 前缀：专属网络 `shopify-kb-net`、容器名 `shopifykb`、卷 `shopify-kb-index`、发布目录 `/opt/shopify-kb-app/`（**不复用** `/opt/shopify-kb`，避免与旧静态树互相踩踏，回滚即切回旧 vhost）。
- 完全不碰别人的容器、网络、卷、compose、cron、`/etc/nginx` 已有文件（只**新增**一个 conf.d 文件，可选新增 443 兜底文件）。

### 3.1 待改造的仓库资产（现状 → 目标）

| 文件 | 现状问题 | 目标 |
|---|---|---|
| `kb/site/deploy/docker-compose.yml` | 内置 Caddy 占主机 80/443，本机 nginx 已占 | 生产不使用该文件；新建 `deploy/kb/docker-compose.yml`，无 Caddy |
| `kb/site/deploy/docker-compose.behind-proxy.yml` | 绑 `127.0.0.1:8088`（本机被 sanbao-orgmap 占用），且依赖外部网络 `lighthouse_ai_video_net`（本机不存在） | 改绑空闲回环端口、删除 external 网络、加 healthcheck/资源上限 |
| `scripts/deploy_shopify_kb.sh` | 默认 HOST=43.163.92.244、DOMAIN=platform-shopify.luteos.com、REMOTE_ROOT=/opt/shopify-kb，按静态 rsync 部署 | 默认指向新目标；改为镜像构建+compose 起容器；保留 sha256 三段交叉校验、Playwright 冒烟、`check_tracked_clean` |
| `deploy/nginx/*` | 无 `shopify.sagegogo.com.conf` | 新增 vhost：zone 在 http 层、location 内不写 add_header、缓存走 `expires`、ACME webroot 保留 |
| `deploy/scripts/issue-cert-*.sh` | 面向 aibobod | 新增/改写为 sagegogo 目标，webroot 复用 `/var/www/html` |

本地 docker 可用性已确认（Docker 29.8.2），镜像与白名单可在上线前于本机实测。

## 4. 部署前准备（E1–E3，纯本地，不需额外授权）

1. 写 `deploy/kb/Dockerfile` 复用层与 `deploy/kb/docker-compose.yml`（project `shopify-kb`、`127.0.0.1:8095:8000`、`shopify-kb-net`、`read_only` 根 + `tmpfs /tmp`、`mem_limit=512m`、`cpus=1.0`、healthcheck `/api/health`、`restart=unless-stopped`、非 root 用户）。
2. 本机 `docker build` + `compose up`，实测断言：`/` 200、`/server.py` 403/404、`/deploy/Dockerfile` 403/404、`/kb_data.js` 200、`/api/health` 200、`/../_rag/chunks.jsonl` 被拦。
3. 新增 `deploy/nginx/shopify.sagegogo.com.conf` 与证书脚本；把 P0 断言写成回归测试（静态目录不含 `.py`/`deploy/`/`*(1)*`；nginx 配置里 443 存在 default_server 兜底）。
4. 跑两道门禁 + CI，提交并 push。**在此之前不碰服务器。**

## 5. 生产部署（E4–E6，需 §7 决策确认后执行）

1. 服务器侧建 `/opt/shopify-kb-app/{releases,shared}`，仅本机 build 上下文（rsync `kb/` 的 site/_rag/_kg，排除 `deploy/`、`*(1)*`、`.env`）。
2. `docker build -t shopify-kb:<sha>-<date>`（服务器上构建，与同机 kb-workbench 约定一致）→ `docker compose up -d`。
3. 过 `curl http://127.0.0.1:8095/api/health` 再挂 nginx：新增 conf → `nginx -t` → `systemctl reload nginx`（reload 非 restart，不断其他站点连接）。
4. certbot webroot 签发 `shopify.sagegogo.com` 证书，写入 443 server 块。
5. 公网验收；旧入口按 D2 处置。

## 6. 测试与验收判据

| 层级 | 判据 | 取证方式 |
|---|---|---|
| 本地门禁 | 14 项治理测试 + `kb_baseline --check` + `node --check` ×5 | 已在纯净 venv 复现通过 |
| 镜像 | 容器内 `server.py` 不可经 HTTP 读取；`/api/health` 200 | 本机 curl 断言 |
| 隔离 | 部署前后 `docker ps --format` 差异**只有自己的容器**；网络/卷无变化 | `diff` 取证 |
| 一致性 | `index.html`/`kb_data.js`/`chunks.jsonl` 三处 sha256 相同（本地→服务器→公网） | 三段交叉校验 |
| 公网 | 首页 200、证书 CN 正确、HSTS 生效、`/server.py` 返回 403/404 | curl + `openssl s_client` |
| 移动端 | 390×844 无横向溢出、命令面板可检索 19 视图 | Playwright 冒烟 |
| 回归 | MAS `shopifymas` 仍健康、`ad/voc/workflow` 等 vhost 均 200 | 部署后复查 |
| 回滚 | 保留上一 release 与上一镜像 tag，`ln -sfn` + `nginx -s reload` 可 10 秒内回到旧版；上线后演练一次 | 实测记录 |

验收红线：只要 §2 的 P0-1（源码可下载）在新入口上仍复现，本次部署判为**不通过**，不得以「新域名能打开」代替。

## 7. 关键决策点（待确认）

| # | 选项 | 建议 |
|---|---|---|
| D1 | 现网 P0 泄露修复时机：**(a)** 立即给 `shopify.aibobod.com` 的 vhost 加 location 拒绝 + 删线上 `*(1)*` 副本，再推新容器；**(b)** 等新容器上线后一并替换 | (a)：泄露文件当前可被搜索引擎抓到，修复只需一个 conf + reload，风险低于等待 |
| D2 | 旧入口处置：**(a)** aibobod 301 → sagegogo；**(b)** aibobod 直接 444 下线；**(c)** 保留现状仅停止更新 | (b)：aibobod 公网本就被重置，保留只会继续暴露旧树；保留 8090 隧道作应急预览 |
| D3 | 镜像构建位置：**(a)** 服务器上 build；**(b)** 本地 build 后推 GHCR；**(c)** 本地 build 后 `docker save` 传输 | (a)：与同机既有约定一致，且不引入镜像仓库凭据；代价是占本机 CPU（16 核空闲） |
| D4 | 新容器回环端口与上限：**(a)** `127.0.0.1:8095` + 512 MiB/1.0 CPU；**(b)** 其他 | (a)：8093–8098 全空闲 |
| D5 | 分支策略：**(a)** 继续用 `codex/prd2-operating-workbench` 部署，CI 绿后另发 PR 合 main；**(b)** 先合 main 再从 main 部署 | (a)：仓库无分支保护，平台不拦合并，本地门禁是唯一防线 |

## 8. 执行拆解

| 编号 | 动作 | 影响面 | 状态 |
|---|---|---|---|
| E0 | 39 项门禁补齐入库 + push + CI 转绿 | 仓库 | 已完成（`dccc3be`/`6f5c15a`，CI success） |
| E1 | 本地容器化适配（compose/Dockerfile/vhost/cert 脚本/部署脚本改目标） | 仓库 | 待做 |
| E2 | 本机 docker 实测静态白名单与健康检查 | 本机容器 | 待做 |
| E3 | 新增 P0 回归测试 + 两道门禁 + 提交 push | 仓库 | 待做 |
| E4 | 证书签发 + vhost 安装 + reload nginx | 服务器（影响 1 个新域名） | 等 D1/D2/D3 |
| E5 | 新容器上线 | 服务器（新增 1 容器/1 网络/1 卷） | 等 D4 |
| E6 | 公网验收 + 旧入口处置 + 回滚演练 | 服务器 | 等 D2 |
| E7 | 文档与图谱同步（`/graphify . --update`） | 仓库 | E6 后 |
