---
title: MAS 控制面生产运行手册
doc_type: workflow
module: mas
topic: production-runbook
status: stable
created: 2026-10-31
updated: 2026-10-31
owner: self
source: human+ai
---

# MAS 控制面生产运行手册

## 1. 部署拓扑

```
腾讯云 Lighthouse  81.68.192.59  ap-shanghai
TencentOS Server 4  16C / 62GB / 500GB

已有（未改动）
├─ sage-preview    compose，3 容器，unless-stopped
│  ├─ sage-preview-web-1   → 127.0.0.1:9443
│  ├─ sage-preview-app-1
│  └─ sage-preview-db-1
├─ sage-preview_backend / _frontend / _edge   三个专属网络
└─ /opt/sage/      Django（releases + current 软链）

新增
└─ /opt/shopify-mas/
   ├─ shopify-mas     compose project
   ├─ shopifymas      容器，非 root(10001)，read_only，cap_drop ALL
   │  端口：127.0.0.1:8099 → 容器 8099（仅回环）
   ├─ shopify-mas-net 专属网络（不与其他项目共享）
   └─ shopify-mas-data 命名卷 → /data（账本持久化）
```

**隔离边界**：MAS 不加入 `sage-preview_*` 任何网络；两者互不可达。唯一共享的是宿主机 Docker daemon。

## 2. 访问方式：SSH 隧道

当前不暴露公网（ICP 未通过，80/443 被腾讯云按 Host/SNI 拦截）。

```bash
ssh -i ~/.ssh/key_social_20261027.pem -N -L 18099:127.0.0.1:8099 root@81.68.192.59
# 浏览器打开 http://127.0.0.1:18099
```

后台常驻：

```bash
ssh -i ~/.ssh/key_social_20261027.pem -f -N -L 18099:127.0.0.1:8099 root@81.68.192.59
# 关闭
pkill -f "18099:127.0.0.1:8099"
```

**这是唯一入口。** 没有认证、没有反向代理。安全边界完全依赖「只绑回环 + 只有持 SSH 私钥的人能进来」。

## 3. 凭据管理

| 项 | 位置 | 约束 |
|---|---|---|
| Shopify token | 服务器 `/opt/shopify-mas/deploy/mas/secrets/mas_env` | 权限 600，属主 10001，不进 git |
| 容器内路径 | `/run/secrets/mas_env` | Docker secrets 挂载，`docker inspect` 看不到 |
| 本地开发 | `~/.shopify-mas/env` | 仓库外 |

**token 是 `write_products` 写权限**。当前决定不拆分只读 token，意味着：
- 容器被攻破 = 店铺写权限被攻破
- 只建 DRAFT 的约束只对走 `mas.core.draft` 的代码有效，拿到 token 可直接调 Admin API 发布

缓解措施已在容器层：非 root、只读根文件系统、cap_drop ALL、no-new-privileges、只绑回环。

## 4. 日常操作

```bash
cd /opt/shopify-mas/deploy/mas

docker compose ps                  # 状态
docker compose logs -f --tail 50   # 日志
docker compose restart             # 重启
docker compose down && docker compose up -d   # 重建（/data 卷保留）
```

### 更新代码

```bash
# 本机
rsync -az --delete \
  -e "ssh -i ~/.ssh/key_social_20261027.pem" \
  --exclude '__pycache__' --exclude '*.pyc' \
  --include 'src/***' --include 'deploy/***' --exclude '*' \
  src deploy root@81.68.192.59:/opt/shopify-mas/

# 服务器
cd /opt/shopify-mas/deploy/mas && docker compose up -d --build
```

### 账本

| 文件 | 内容 |
|---|---|
| `/data/runs.jsonl` | 每次 Agent 运行（含 `agent` 字段） |
| `/data/review_decisions.jsonl` | 人工批准/打回 |

只追加，不轮转。当前 71 + 3 条。日志增长到影响性能前，需要迁移到 SQLite 或加轮转。

## 5. 验收结果（2026-10-31 实测）

20 项全部通过：

| 组 | 项 | 结果 |
|---|---|---|
| A 运行时 | 容器 running / healthy | PASS |
| B 权限 | uid 10001 / 根只读 / /data 可写 | PASS |
| C 凭据 | inspect 看不到 token / secrets 已挂载 | PASS |
| D 网络 | 仅 127.0.0.1:8099，无 0.0.0.0 | PASS |
| E 功能 | health 200 / 队列 54 个 / 阻断 6 个 | PASS |
| F 安全 | 415 非 JSON / 403 跨站 / 400 非 GID / 404 不存在 / X-Frame-Options | PASS |
| G 持久化 | 容器重建后账本 71 行不变 | PASS |
| H 隔离 | sage-preview 三容器仍在且健康 | PASS |

## 6. 已知限制

1. **无认证**。任何能建立 SSH 隧道的人可读写全部接口。按当前决定不做认证。
2. **审计不可信**。`actor` 字段在无认证下恒为 `human`，无法区分是谁批的。
3. **单点符号**。token 是写权限，见第 3 节。
4. **账本无轮转**。JSONL 只追加，每次请求全量读取；量大会拖慢。
5. **`produced_live` 依赖实时查询**。Shopify 不可达时名册显示 `None` 而非猜数。
6. **中文显示**。`TZ=Asia/Shanghai` 已设，`runs_today` 按北京时间翻日。

## 7. 回滚

```bash
# 代码回滚：本机切到上一个 commit 后重新 rsync + up -d --build
git log --oneline -5
git revert <sha>   # 或 git checkout <sha> -- src deploy

# 容器回滚：镜像有 :latest 单标签，重建即覆盖。
# 需要保留多版本时改为按 commit 打 tag。
```

账本不随代码回滚：`/data` 是独立命名卷。

## 8. 待办（未在本轮完成）

- [ ] ICP 备案确认后可接 80/443，届时需要反代 + 认证
- [ ] 只读 token 拆分（当前决定不做）
- [ ] 账本轮转或迁移 SQLite
- [ ] 审批卡三项 attestation 强制勾选
- [ ] 8 个阻断商品的文案处理
