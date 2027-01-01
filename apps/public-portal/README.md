# ABI-Shopify 公开只读知识门户（`apps/public-portal`，Screen 07）

本目录是 ABI-Shopify OS v2 **唯一的零凭据公开只读静态门户**（Screen 07），由 `scripts/v2/build_public_portal.py` 确定性构建，并通过 `deploy/v2/publish_public_portal_cms.sh` 执行 OpenSSL CMS 加密打包、原子部署与一键回滚。

## 隔离与安全边界

1. **零凭据原则**：严禁持有或注入任何 Shopify Admin 访问令牌、租户私钥、数据库口令或服务签名密钥。
2. **零控制面写接口**：不挂载、不代理 `packages/control-plane/` 的任何写操作路由与审批接口。
3. **白名单静态分发**：仅发布受控静态页面与脱敏 SOP 摘要，自动强制注入 `noindex, nofollow`，严禁暴露任何 `.py` 源码、部署配置或内部环境清单。
4. **视觉合规**：沿用 ABI-Shopify OS 暖奶油 `#F2F0EB` 与店铺深绿 `#1E3932` 基调，全局禁用纯白与渐变。
