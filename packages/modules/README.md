# ABI-Shopify OS v2 — Standard Closed-Loop Module Layer (`packages/modules`)

`packages/modules/` defines the 14 standard closed-loop capability modules (`m00`–`m10`, `m90`–`m92`) mapped 1-to-1 onto the 14 `kb/` workflow nodes and covering 100% of the 24 orchestrator routines with 31 real, fail-closed tool bindings (18 `READ` + 13 `PROPOSE`).

## Architectural Invariants

1. **Zero `mcp` / `mcp_gateway` / `flask` imports**: This package is pure business-contract and runtime-binding infrastructure. Protocol adapters (such as `packages/mcp-gateway/`) consume `modules.registry` strictly one-way.
2. **Zero `DIRECT_WRITE` and hard tool blacklist**: Every `ModuleToolSpec` is restricted to `mode in ("READ", "PROPOSE")`. Attempting to register `DIRECT_WRITE` or any of the 8 `FORBIDDEN_MODULE_TOOLS` raises `SecurityPolicyError`.
3. **Brand-neutral core**: All floor thresholds, compliance certificates, lifecycle templates, and storefront copy come dynamically from `PackRegistry` (`VerticalPack` + `BrandPack`). Zero brand literals exist in module code.
4. **Six-part `ModuleSpec` metadata**: Each module publishes identity metadata, real Pydantic JSON schemas (`input_schema`, `output_schema`), bound tool specs, mapped routine IDs, `ComplianceRedlines`, and deterministic brand-neutral `GoldenEvalCase` fixtures.
5. **Four-gate WAL proposals**: Every `PROPOSE` tool persists a real 4-gate proposal into `ControlPlaneRepository` so it can be inspected, approved, and rolled back through the append-only WAL ledger.

## Module Map (`m00`–`m92`)

| Module | Slug | KB Node | Default Autonomy | Routines | Tools (READ / PROPOSE) |
| --- | --- | --- | --- | --- | --- |
| `m00` | `strategy-onboarding` | `00-战略与定位` | `L1` | — | `1R / 1P` |
| `m01` | `product-pricing` | `01-选品与市场调研` | `L2` | `WK-06` | `1R / 1P` |
| `m02` | `storefront-launchpad` | `02-建站与基础设施` | `L2` | `RT-04`, `MQ-04` | `1R / 1P` |
| `m03` | `catalog-compliance` | `03-商品上架与Listing` | `L2` | `DL-05`, `DL-07`, `WK-02` | `1R / 2P` |
| `m04` | `creative-media-factory` | `04-内容与素材生产` | `L2` | `WK-03` | `1R / 1P` |
| `m05` | `growth-ad-stop-loss` | `05-营销与引流` | `L2` | `RT-03`, `DL-02`, `DL-03`, `DL-06` | `1R / 1P` |
| `m06` | `cro-aeo-geo` | `06-转化优化CRO` | `L2` | `WK-01`, `MQ-02` | `2R / 1P` |
| `m07` | `finance-attribution` | `07-数据与归因` | `L2` | `RT-01`, `DL-01`, `DL-08` | `1R / 1P` |
| `m08` | `fulfillment-returns` | `08-订单履约与供应链` | `L2` | `RT-02`, `DL-04`, `WK-04`, `MQ-01` | `1R / 1P` |
| `m09` | `retention-lifecycle` | `09-客户与会员运营` | `L2` | `WK-05`, `WK-07` | `1R / 1P` |
| `m10` | `orchestration-vigil` | `10-自动化编排` | `L2` | `DL-09` | `2R / 1P` |
| `m90` | `ai-capability-contract` | `90-AI能力地图` | `L1` | — | `2R / 0P` |
| `m91` | `security-gatekeeper` | `91-合规与风控` | `L1` | `MQ-03` | `1R / 1P` |
| `m92` | `sop-knowledge-base` | `92-组织与SOP` | `L0` | — | `2R / 0P` |
