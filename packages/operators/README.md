# `packages/operators`

确定性领域算子契约包（6 大域），所有算子执行均强制绑定 `tenant_id` 与 `store_id` 隔离上下文。

## 基础契约（`base.py`）

- `OperatorContext`：要求非空 `tenant_id` 与 `store_id`（可选 `brand_id` 与 `dry_run`）。
- `OperatorDescriptor`：算子静态元数据（标识、域、默认自治等级与是否只读）。
- `DeterministicOperator`：抽象基类，要求实现 `describe()` 与 `execute(context, payload)`。

## 六大业务算子域

1. `finance_ops`：毛利核算（CM1/CM2/CM3）与价格底线护栏校验。
2. `refine_ops`：商品标题、卖点与结构化属性精修草案生成。
3. `compliance_ops`：类目准入、广告宣称与地区法规合规硬规则核验。
4. `visual_theme_ops`：商详视觉素材与主题区块规范巡检。
5. `growth_inv_ops`：增长活动、促销门槛与库存周转健康度评估。
6. `voc_audit_ops`：客户声音（VOC）与退货归因证据聚合。
