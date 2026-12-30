import { ModuleReadyView } from "@/components/ModuleReadyView";

export default function CatalogPage() {
  return (
    <ModuleReadyView
      waveLabel="WAVE 3 · READY"
      title="商品与数据治理台"
      subtitle="聚合商品主数据清洗、变体指纹聚类、Shopify Standard Taxonomy 对账与母婴法规准入检核。写操作统一经由审批中心与幂等账本下发，默认保持只读预演。"
      icon="catalog"
      operatorFamilies={["refine_ops", "compliance_ops"]}
      capabilities={[
        {
          code: "CAT-01",
          title: "OpenRefine 风格分面与指纹聚类",
          detail: "支持 Key Collision（fingerprint / ngram）与 Levenshtein 邻近聚类，批量收敛色号、规格与材质变体。",
          grade: "R",
        },
        {
          code: "CAT-02",
          title: "可逆 CleaningRecipe 配方账本",
          detail: "JSON 可序列化的清洗配方附带修改前快照与 SHA-256 校验和，支持逐字节回退。",
          grade: "R",
        },
        {
          code: "CAT-03",
          title: "FDA / CPC / CE 准入与 #R-042 例外",
          detail: "按市场核验认证有效期、医疗功效禁词、128KB Metafield 字节上限与四维字段级例外。",
          grade: "R",
        },
      ]}
    />
  );
}
