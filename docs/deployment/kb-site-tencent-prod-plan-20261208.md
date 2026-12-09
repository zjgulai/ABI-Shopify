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
| E1 | 本地容器化适配（compose/Dockerfile/vhost/cert 脚本改目标） | 仓库 | 已完成（`3f9c545`；快照改挂载 `27b4595`；证书脚本账号复用 `c98ae09`） |
| E2 | 本机 docker 实测静态白名单与健康检查 | 本机容器 | 已完成（`shopify-kb:local-verify`，泄露面全 404） |
| E3 | 新增 P0 回归测试 + 两道门禁 + 提交 push | 仓库 | 已完成（`TestProductionDeployArtifacts`，17 tests OK） |
| E4 | 现网 P0 泄露热修（vhost deny + web root 隔离） | 服务器（旧域名） | 已完成，见 §9.1 |
| E5 | 镜像构建 + 容器上线 + 证书签发 + vhost 安装 | 服务器（+1 容器/+1 网络） | 已完成，见 §9.2、§9.3 |
| E6 | 公网验收 + 旧入口下线 + 回滚演练 | 服务器 | 已完成，见 §9.4、§9.5 |
| E7 | 文档与图谱同步（`/graphify . --update`） | 仓库 | 已完成，见 §9.6 |

## 9. 实测执行结果（2026-12-08，全部为命令输出而非推断）

### 9.1 E4 现网泄露热修

- 备份：`/opt/shopify-kb-app/backups/shopify.aibobod.com.conf.bak-20261208T064542Z`（sha 前缀 `fbf5d13f78b47d31`，与当时仓内副本逐字节相同）。
- 打补丁后 conf sha 前缀 `afa88736c0c8f7fa`：在静态缓存正则块**之前**插入 `~* \(1\)`、扩展名黑名单、`^~ /deploy/` 三条拒绝。
- 未采用 `location ~ /\.`：plain prefix 的 ACME location 竞争不过正则，会把 `/.well-known/acme-challenge/` 一起拦掉，导致续期静默失败。隐藏凭据改由扩展名黑名单覆盖。
- web root 移出（非删除，落在 `quarantine-20261208/` 与 `quarantine-20261208/nested/`）：`server.py`、`deploy/`、`index(1).html`、`kb_data(1).js`、`README.md`、`requirements.txt`、`server(1).py`、`README(1).md`、`requirements(1).txt`、`部署SOP.md`、`部署SOP(1).md`、2 个 `tmp-audit-*.png`。
- 复测：`/server.py` `/server(1).py` `/deploy/Dockerfile` `/README.md` `/部署SOP.md` `/kb_data(1).js` 全部 404；`/` `/kb_data.js` `/app.js` `/app.css` `/tokens.css` `/data/mas_snapshot.json` 全部 200。
- 过程性事实：首轮复测曾出现 200，原因是 reload 尚未生效的竞态；`mv` 后这些路径命中的是 `try_files … /index.html` 兜底（22503 B 的 index.html，非源码）。第二轮按 `size + content_type` 区分后确认为 404。

### 9.2 E5 镜像与容器

- 构建输入用 `git archive 27b45952`（62 条目，4.24 MB，sha 前缀 `cb8dcb189d569158`），不含任何未入库文件；落位 `/opt/shopify-kb-app/releases/20261208T1450-27b4595/{kb,deploy}`，`current` 符号链接指向该目录。
- 镜像 `shopify-kb:27b4595-20261208`（id `4e18fb11eb01`，314 MB），服务器侧 build，16 核空闲，约 4 分钟。
- 实测约束：`mem=536870912 cpus=1e9 pids=256 capDrop=[ALL] secOpt=[no-new-privileges:true] privileged=false net=shopify-kb-net restart=unless-stopped`；运行占用 93.37 MiB / 0.01% CPU。
- 绑定仅 `127.0.0.1:8095`（`ss -ltnp` 证实，公网不可直连）。
- 隔离增量：容器 +1（`shopifykb`）、网络 +1（`shopify-kb-net`）、卷 +0；部署前 22 个容器全部仍为 Up，含 `shopifymas`。
- 语料实证：`/api/deploy-status` 返回 `chunks_loaded=676`、`embedder=lsa`、`graph_backend=JsonGraphStore`，与仓内 `kb/_rag/chunks.jsonl` 的 676 行一致。
- 越权探测：`/server.py` `/deploy/*` `/site/server.py` `/DESIGN.md` `/部署SOP.md` `/requirements.txt` `/_sources/x` `/kb_data.js.bak` 全 404；`..%2f` 编码穿越 3 例全 404。

### 9.3 E5 证书

- `shopify.sagegogo.com`：ECDSA，签发成功，到期 `2027-03-08`（89 天），已进入 `certbot certificates` 与 `certbot-renew.timer`（active，下次约 20h 后）。
- 服务器 `/etc/letsencrypt/renewal/*.conf` 内不保存 email，因此脚本改为「有 `CERTBOT_EMAIL` 才传 `--email`，否则复用已注册账号；`/etc/letsencrypt/accounts` 为空则 fail-closed 退出 3」（`c98ae09`）。

### 9.4 E6 公网验收

| 判据 | 结果 |
|---|---|
| `https://shopify.sagegogo.com/` | 200，29758 B |
| 证书 CN | `CN=shopify.sagegogo.com`（不再是 ad 的兜底证书） |
| `http://` | 301 → https |
| 安全头 | HSTS 31536000 / nosniff / SAMEORIGIN / strict-origin 全部存在 |
| 源码泄露 | `/server.py`、`/deploy/Dockerfile`、`/部署SOP.md`、`/DESIGN.md` 全 404 |
| 三方一致 | 仓 HEAD `index.html` 与公网字节 sha 前缀同为 `0314f9ae7fbe9b7e`；容器 chunks=676 = 仓内 676 行 |
| 视口 | 1440/1200/390 均无横向溢出（`scrollWidth == clientWidth`） |
| 控制台 | 0 error |
| 视图切换 | 「增长作战/知识检索/证据台账/Skill 工具包」均渲染，hash 与 `<title>` 随视图变化 |

### 9.5 E6 回滚演练与旧域名下线

- 演练：同域名切到「旧静态 release 兜底」vhost → 200/22503 B/带 `X-Rollback-Drill` 标记，耗时 **1228 ms**；切回生产 → 200/29758 B 且 `/api/health` 200，耗时 **1233 ms**；合计 **2471 ms**，红线 60 s。
- 演练产物：`backups/shopify.sagegogo.com.conf.pre-rollback-drill-20261208T071118Z`、`backups/rollback-static.conf`。
- 旧域名：`shopify.aibobod.com.conf` 移入 `backups/shopify.aibobod.com.conf.retired-20261208T071118Z`（未删除）。稳定态复测 80/443 与 `/server.py` 均为连接直接关闭（`000`），旧入口彻底不可读。
- 快照挂载：`shared/mas_snapshot.json`（sha 前缀 `fc89625b5b36bdcf`）与容器内文件一致，证明数据未烤进镜像。

### 9.6 E7 图谱增量同步（`/graphify . --update`）

- 增量集：15 个变更文件（12 code + 3 document）+ 1 个删除（`deploy/scripts/issue-cert-shopify-aibobod.sh`），全量语料 226 文件 / 149,623 词。
- 抽取：AST 118 nodes / 196 edges；语义 35 nodes / 38 edges（3 文档 1 chunk，逐文件覆盖校验通过，无截断重试项）。
- 合并结果：1367 nodes / 2743 edges / 82 communities（更新前 1260 / 2642）。diff：+115 nodes、+127 edges、−8 nodes、−26 edges；删除项即 aibobod 证书脚本与旧 `kb/site/index.html` 英文节点名。
- **一次显式 `force=True` 覆盖（非静默）**：#479 缩窄守卫报「丢失 5 个语义节点」。逐一比对确认是同一文件重抽取后 ID 由英文标签改为中文标签（`kb_site_index_workbench_shell` → `kb_site_index_站点外壳` 等，旧 5 个 → 新 12 个且语义全覆盖），并非内容丢失，才允许覆盖。后续若要让 ID 稳定，应在抽取规范里固定英文实体名。
- 图谱健康告警（只读诊断，不阻断）：4 条自环 `calls` 边——`kb/tools/validate_ops_snapshot.py` 1 条、`kb/site/assets.js` 2 条、`kb/_build/build_site_data.py` 1 条，均为脚本内 helper 自调用；dangling / missing / collapsed 边均为 0，无导入环。
- 本次新增的两条结构化线索正是这次上线的账本：**「生产 P0 泄露修复链（热修→容器化白名单→旧入口下线）」**（EXTRACTED 1.00）与**「MAS 只读快照数据链（8099 容器→挂载快照→公网资产视图）」**（INFERRED 0.85）。
- God Nodes 头部 `log()` 23 / `esc()` 22 / `create_draft()` 21 / `compute()` 20，与 AGENTS.md 的「账本唯一派生 + 受控写边界」红线一致。
- Token 记账为 0：代码走 AST 免费，文档由宿主子代理抽取不经第三方 API。
- `graphify-out/` 历史上从未入库（当前仍为未跟踪状态），本次沿用现状；若要纳入版本管理请告知。

### 9.7 D5 第二步：443 兜底 `default_server`（2026-12-08，经你确认「加」后执行）

- 变更：`/etc/nginx/conf.d/00-default-deny.conf` 追加 443 server 块（`listen 443 ssl default_server;` + `ssl_reject_handshake on;`，兜底块无需证书，nginx 1.26.3 支持）。备份：`/opt/shopify-kb-app/backups/00-default-deny.conf.pre-443-default-20261208T081902Z`。
- 资产入库：`deploy/nginx/00-default-deny.conf` 与服务器同文件逐字节一致（sha256 `2881c597d96a1cc3…`），并同步修正 `shopify.sagegogo.com.conf` 里「443 无兜底」的过期注释。
- 11 个域名逐一复测（`--resolve` 钉住 127.0.0.1）：shopify / ad / agent / sagegogo / skill / staging 返回 200，auth / auth.staging / native 返回 302，voc 返回 301，workflow 返回 307；`shopify.sagegogo.com/api/health` 仍 `{"ok":true,...}`，同机其它站点未受影响。
- 收紧效果实测：未知 SNI（`evil.example`）→ `tlsv1 unrecognized name`，握手被拒；`https://127.0.0.1/`（IP 直连 HTTPS）→ 连接关闭；80 端口兜底仍 `444`。
- 影响面（动手前查明）：近 3 天日志确有 Censys 与 Chrome 直接浏览 `https://81.68.192.59/` 并拿到 200 的记录，IP 直连 HTTPS 自此切断；域名访问不受影响。
- 证书续期不受影响：11 份证书中 10 份 `webroot`、`workflow.sagegogo.com` 用 certbot-nginx 插件，两者都在各自域名的 server 块内完成挑战，不经过 443 默认块。
- 续期 dry-run 实测（`certbot renew --dry-run`，改动后执行，全清单见 `/var/log/letsencrypt/letsencrypt.log` 16:29 那次）：**9 成功**（ad / agent / auth / native / shopify.sagegogo.com / skill / staging / voc / workflow，其中 workflow 正是唯一的 nginx 插件路径），**2 失败**——`shopify.aibobod.com`（域名已退役、vhost 已下线，webroot 挑战无处落）与 `auth.staging.sagegogo.com`（其 vhost 从 11-26 起就只有 `listen 443 ssl`、没有 80 端口块，webroot 无法命中）。两者都是 443 兜底之前就存在的旧账，根因与本次改动无关；处置建议见 §10.6。

### 9.8 证书旧账处置（2026-12-08，经你确认后执行）

- `shopify.aibobod.com` 证书退役：`certbot delete --cert-name shopify.aibobod.com`（其 vhost 已于当日下线、无任何引用）。删除前把 renewal 配置留档到 `/opt/shopify-kb-app/backups/shopify.aibobod.com.renewal.conf.deleted-20261208T102636Z`；证书清单 11 → 10 份。
- `auth.staging.sagegogo.com` 续期修复：vhost 顶部补一个只做两件事的 `listen 80` 块——`location ^~ /.well-known/acme-challenge/ { root /var/www/html; }`（与其 renewal `webroot_map` 一致，未改 renewal 配置）与 `location / { return 301 https://... }`，明文端口不暴露应用。备份 `auth.staging.sagegogo.com.conf.pre-acme80-20261208T102636Z`。
- 实测：ACME 路径返回 `404`（路径通、token 不存在，而非 444/403 被拦）；HTTP `301` → HTTPS；HTTPS `302` 正常；`certbot renew --dry-run --cert-name auth.staging.sagegogo.com` 输出 `Congratulations, all simulated renewals succeeded`。同机其余域名（shopify / ad / auth / workflow）与 80 端口 IP 兜底 `444` 均未受影响。

### 9.9 图谱自环复核（2026-12-09，§9.6 告警的处置结论）

- 背景：§9.6 登记的 4 条自环 `calls` 边本次逐一核对源码，结论为**全部属实**，非抽取误报，不改代码：
  1. `kb/_build/build_site_data.py`（L4）`clean_no_emoji()`：对 list/dict 遍历清理的真递归。
  2. `kb/tools/validate_ops_snapshot.py`（L104）`scan_sensitive()`：对 dict/list 递归扫描敏感键的真递归。
  3. `kb/site/assets.js`（L39）`renderFilters()`：筛选按钮 `onclick` 回调内自引用重渲染（非无限递归，仅点击时触发）。
  4. `kb/site/assets.js`（L65）`renderTable()`：「展开全部」按钮回调内自引用重渲染。
- 处置：图谱健康检查对这些形态的自环提示属可预期现象；若后续想恢复告警信噪比，应在抽取/健康检查侧对「函数递归与事件回调自引用」做白名单，而非改业务代码。
- 遗留建议不变：实体 ID 英文稳定性规范需在外部抽取工具侧固定英文实体名，本轮未实施。

## 10. 本次执行中新发现（需你处置，我未代改）

1. **P0：`shopifymas` 的 Shopify Admin 凭据已失效。** `127.0.0.1:8099/api/queue`、`/api/agents` 返回 500，报文为 `Shopify HTTP 401: Invalid API key or access token`；`/api/history` 正常。因此 `build_mas_snapshot.py` 抓出的快照只有 307 B、计数全 0（留证于 `shared/mas_snapshot.empty-20261208T1452.json`）。我没有挂载空快照，而是挂载仓内 `2026-10-31T04:51:01Z` 那份（54 DRAFT 商品 / 5 Agent / 3 已决定 / 2 被阻断），页面底部自述该时间戳，不会把旧数据伪装成新数据。恢复实时数据需要你轮换 `/opt/shopify-mas/deploy/mas/secrets/mas_env` 里的 `shpat_` Token——凭据不经我手，也不入库。**2026-12-08 你已决策：不轮换**——快照继续用 2026-10-31 归档份，实时数据恢复搁置，待你自行处置凭据后再续。
2. **MAS 账本自 10-31 起未再写入**（`/data/runs.jsonl` 73 行、`review_decisions.jsonl` 3 行，最后修改 10-31 04:35），与凭据失效时间一致。**2026-12-08 随第 1 项「不轮换」决策接受现状**：账本维持 10-31 停滞，不再单独处置。
3. **443 兜底 `default_server`（D5 第二步）——已于 2026-12-08 经你确认后执行，见 §9.7。** `00-default-deny.conf` 增加 `listen 443 ssl default_server;` + `ssl_reject_handshake on;`。后果：未知 Host 与 IP 直连 HTTPS 一律拒收握手（此前 `https://81.68.192.59/` 能拿到 ad 站的 200，现已切断），11 个域名访问不受影响。
4. ~~**`99-kb-local-preview.conf` 仍把 `127.0.0.1:8090` 指向旧静态 release**（其文件注释原写「启用后可直接删除」）。D2 要求保留隧道预览，故我没动；若要让预览与线上一致，应改为反代 `127.0.0.1:8095`。~~ **已于 2026-12-08 执行完毕（预览入口对齐线上）**：8090 端口块从 `root /opt/shopify-kb/current` 静态托管改为反代 `127.0.0.1:8095`（proxy 头集与生产 `/api/` 反代一致），备份 `/opt/shopify-kb-app/backups/99-kb-local-preview.conf.pre-proxy8095-*`。实测 8090 与 8095 字节一致（`/` 29758 B、`kb_data.js` 1166639 B），`/server.py` 返回 404 走静态白名单；旧静态树仍留在 `/opt/shopify-kb/current`，换回备份即可应急回退。
5. **站点已公网可达且无应用层鉴权**，`/data/mas_snapshot.json` 含经营数据（54 商品 / 5 Agent 等级别）。当前只靠安全头，未加 CSP（页面使用内联 `onclick`，与同机既有站点保持一致）。~~是否需要登录或 IP 白名单，属产品决策。~~ **2026-12-09 已实施 Basic Auth**（团队共享单口令、`/api/health` 豁免、3 个月轮换，到期 2027-03-09），见 `kb-site-access-control-plan-20261209.md`；CSP 仍为未决议题。
6. ~~两份证书的续期一直失败~~ **已于 2026-12-08 经你确认后处置完毕，见 §9.8**：`shopify.aibobod.com` 证书已 `certbot delete` 了结退役（11 → 10 份）；`auth.staging.sagegogo.com` 补上只放 ACME + 301 的 `listen 80` 块后，单证书 dry-run `Congratulations, all simulated renewals succeeded`。
