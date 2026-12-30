# `packages/sandbox`

变更预览（Dry-Run Diff）、回滚快照模拟与 E2E 读回验收沙箱边界包。

- 写前必须在沙箱内生成结构化 `diff_patch_json`，禁止未经预演直接下发生产变更。
- 严格与生产写凭据隔离。
