# 经营知识库站点 · 应用层鉴权方案（shopify.sagegogo.com）

制定时间：2026-12-09　状态：**已实施（2026-12-09，Basic Auth）**
决策记录：团队共享单口令（账号 `team`）／`/api/health` 豁免鉴权／口令 3 个月轮换（2027-03-09 到期）
关联：`kb-site-tencent-prod-plan-20261208.md` §10.5、`deploy/nginx/shopify.sagegogo.com.conf`（与服务器逐字节一致）

## 0. 边界与前提

- 站点形态：只读经营快照门户（容器 `shopifykb` 绑 `127.0.0.1:8095`，nginx 反代），含 `mas_snapshot.json`（54 DRAFT 商品 / 5 Agent / 3 已决 / 2 阻断级别经营数据）。
- 现状鉴权：**无应用层鉴权**。防护仅靠 HTTPS + 安全头 + 限速 + 404 白名单 + 443 兜底拒握手。
- 静态资产与接口中无凭据（治理测试 `test_governance_suite` 已固化）；`/api/chat` 的 DeepSeek Key 由访客浏览端自填，服务端不保存。
- 凭据红线不变：口令、htpasswd 文件一律仓外存放，不入仓、不进日报正文、不回显。

## 1. 选项对比

| 选项 | 门槛强度 | 实施量 | 访客影响 | 主要代价 |
|---|---|---|---|---|
| A 维持现状 | 无 | 0 | 无 | 经营数据公开可读（仅靠"不好猜的域名"） |
| **B Basic Auth（推荐）** | 中 | 小（nginx 两行 + 口令文件） | 首次访问需输入一次口令（浏览器可记住） | 共享口令需轮换管理；对外演示需先发口令 |
| C IP 白名单 | 中 | 小 | 仅固定出口 IP 可用，**手机/出差会被挡** | IP 漂移需维护；合作方临时访问麻烦 |
| D 应用层登录（OIDC/账号） | 高 | 大（改应用与容器） | 每人独立账号 | 对只读门户属过度工程 |

**推荐 B**：门槛与成本平衡最好，且对移动访问零破坏。若你的实际场景是"仅自己 + 固定办公网"，C 也成立；若将来要做对外演示分发，B 发临时口令即可，C 反而不便。

## 2. 方案 B 的技术要点（已核对现行 vhost）

现行配置：`deploy/nginx/shopify.sagegogo.com.conf`（与服务器逐字节一致），80 跳转块 + 443 反代块，`limit_req` 限速，server 级安全头，ACME webroot 双块。

改动点：

1. 443 server 块加**服务级** `auth_basic "ABI Ops";` 与 `auth_basic_user_file` 指向仓外 htpasswd（如 `/opt/shopify-kb-app/shared/htpasswd`，权限 640，root 属主）。
2. 两个 ACME location（80/443 各一）加 `auth_basic off;`——**必须豁免**，否则 certbot webroot 挑战被 401 拦截，证书续期静默失败（08 日 `auth.staging` 旧账同型根因）。
3. `/api/` 反代与 `/` 一并受保护（服务级继承）；`/api/health` 默认同样保护，监测改用带凭据 curl 或服务器本机探活。
4. 不动限速、缓存头、安全头与 443 兜底；不写入任何 `add_header`（避免打断 server 级安全头继承）。

## 3. 影响面

- 所有现有访问者（你、团队、任何分享出去的链接）需凭据；分享链接时附带口令即可。
- 8090 隧道预览（`99-kb-local-preview.conf`）不受影响：它反代同容器，走本机回环，不含 auth（预览仅经隧道可达）。
- 同机其他站点、旧域名、证书续期：不受影响，验收中逐项断言。
- 自动化脚本目前无对公网站点的无凭据依赖（站点数据采集走本机快照文件）。

## 4. 执行批次（2026-12-09 已完成 2–4，5 随本次提交完成）

| 批 | 动作 | 状态 |
|---|---|---|
| 2 | 备份 vhost；生成口令并建 htpasswd（口令仓外保存，终端不回显） | ✅ 完成：htpasswd `root:nginx 640`，1 条记录；口令交接文件 `0600`，取回后应删除 |
| 3 | 修改 vhost（auth_basic + ACME 豁免 + health 豁免），`nginx -t` 后 reload | ✅ 完成：`nginx -t` 通过，reload 无报错（`_` 冲突告警为既有现象） |
| 4 | 全量验收（断言见 §7） | ✅ 全部通过 |
| 5 | 仓内副本与文档回写，跑门禁走 PR | ✅ 本次提交 |

回滚方式不变：`cp` 备份回位 + reload（<1 分钟），备份见 §7。

## 5. 已确认细项（2026-12-09）

1. 访问范围：团队几人共享；账号形态：单共享口令（账号 `team`）。
2. `/api/health` 豁免鉴权（供外部监测），其余 `/api/` 与静态资源全部受保护。
3. 口令轮换：3 个月一轮换（本轮到期 2027-03-09）；轮换动作 = 重写 htpasswd 后 reload（无需重启）。
4. 口令明文只存服务器 root 只读交接文件；取回密码管理器后应 `shred -u` 删除，明文不入仓、不进日报。

## 6. 不做的事

- 不引入 CSP（页面含内联 `onclick`，与同机站点口径一致，另立议题）。
- 不改应用代码与容器，全部变更收敛在 nginx 一层。
- 不做登录审计与账号体系（如属选项 D 范围，需另立方案）。

## 7. 实施记录（2026-12-09）

- 配置备份：`/opt/shopify-kb-app/backups/shopify.sagegogo.com.conf.pre-auth-20261209T085833Z`；最终配置 sha256 前缀 `cd44b6b9`，仓内副本与服务器逐字节一致。
- 验收实测（服务器回环 + 公网双路径）：
  - 无凭据：首页 / `kb_data.js` / `/api/deploy-status` → `401`；`/api/health` → `200`（豁免）；ACME 挑战路径 http/https → `404`（可达，非 401）；HTTP → `301`。
  - 带凭据：首页 `200` / 29758 B；`kb_data.js` `200` / 1166639 B；`/api/deploy-status` `200`。
  - 401 响应仍携带 HSTS / nosniff / SAMEORIGIN，`WWW-Authenticate: Basic realm="ABI Ops"`。
  - 同机其他域名（ad / auth / skill）与旧域名退役状态不受影响；nginx error log 无鉴权相关错误。
  - `certbot renew --dry-run --cert-name shopify.sagegogo.com --non-interactive`：`Congratulations, all simulated renewals succeeded`（随机延迟约 219 秒属 certbot 正常机制）。
- 遗留动作：口令交接文件取回密码管理器后 `shred -u` 删除；**2027-03-09 前轮换**（重写 htpasswd + reload）。
