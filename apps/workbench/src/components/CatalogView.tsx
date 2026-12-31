"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import type {
  CatalogHealthStatus,
  CatalogMergeResponse,
  CatalogOverviewPayload,
  CatalogProductItem,
  CatalogRevertResponse,
  ProductDraftProposalResponse,
} from "@/lib/types";
import { MissingSpecBlockedCard } from "./StateFeedbackCards";
import { StitchIcon } from "./StitchIcon";
import { StrategyMediaPanel } from "./StrategyMediaPanel";
import { useWorkbenchState } from "./WorkbenchContext";

type CatalogTab = "products" | "recipes" | "strategy" | "images";
type ProductFilter = "all" | "attention" | "ready" | "gift" | "normal";

interface CatalogNotice {
  tone: "success" | "error" | "info";
  title: string;
  detail: string;
}

function statusPillClass(status: CatalogHealthStatus): string {
  switch (status) {
    case "NORMAL":
      return "bg-primary-20 text-primary-80 border-primary-40";
    case "GIFT_EXEMPT":
      return "bg-cream-soft text-primary border-primary/40";
    case "BLOCKED_MISSING_SPEC":
      return "bg-error-soft text-error border-error/40";
    case "READY_FOR_DRAFT":
      return "bg-gold text-on-gold border-gold";
    case "DRAFT_SENT":
      return "bg-store-green text-primary-80 border-hairline";
  }
}

interface CatalogViewProps {
  initialData: CatalogOverviewPayload;
}

export function CatalogView({ initialData }: CatalogViewProps) {
  const { marketFilter, setPendingCounts, activeStoreId, storeHeaders, activeBrand } =
    useWorkbenchState();
  const [data, setData] = useState<CatalogOverviewPayload>(initialData);

  useEffect(() => {
    let active = true;
    fetch("/api/v2/catalog/overview", { cache: "no-store", headers: storeHeaders })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: CatalogOverviewPayload | null) => {
        if (!active || !payload) {
          return;
        }
        setData(payload);
        setPendingCounts(payload.pending_count, payload.pending_l2_count);
      })
      .catch(() => {
        // 保持当前展示数据
      });
    return () => {
      active = false;
    };
  }, [activeStoreId, storeHeaders, setPendingCounts]);
  const [activeTab, setActiveTab] = useState<CatalogTab>("products");
  const [productFilter, setProductFilter] = useState<ProductFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<CatalogNotice | null>(null);

  const [detailProduct, setDetailProduct] = useState<CatalogProductItem | null>(null);
  const [specProduct, setSpecProduct] = useState<CatalogProductItem | null>(null);
  const [materialName, setMaterialName] = useState("");
  const [sizeSpec, setSizeSpec] = useState("");
  const [certChecked, setCertChecked] = useState(false);
  const [specChecked, setSpecChecked] = useState(false);
  const [specError, setSpecError] = useState<string | null>(null);

  const specDialogRef = useRef<HTMLDialogElement | null>(null);
  const detailDialogRef = useRef<HTMLDialogElement | null>(null);

  const filteredProducts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return data.products.filter((item) => {
      if (marketFilter !== "ALL" && item.market !== marketFilter) {
        return false;
      }
      if (productFilter === "attention" && item.health_status !== "BLOCKED_MISSING_SPEC") {
        return false;
      }
      if (productFilter === "ready" && item.health_status !== "READY_FOR_DRAFT") {
        return false;
      }
      if (productFilter === "gift" && item.health_status !== "GIFT_EXEMPT") {
        return false;
      }
      if (productFilter === "normal" && item.health_status !== "NORMAL") {
        return false;
      }
      if (!q) {
        return true;
      }
      return (
        item.sku.toLowerCase().includes(q) ||
        item.title.toLowerCase().includes(q) ||
        item.issue_note.toLowerCase().includes(q)
      );
    });
  }, [data.products, marketFilter, productFilter, searchQuery]);

  const handleMerge = async () => {
    setBusyKey("merge");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/catalog/recipes/merge", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ actor_id: activeBrand.operator_handle }),
      });
      const payload = (await res.json()) as CatalogMergeResponse & { detail?: string };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `合并失败（${res.status}）`,
          detail: payload.detail ?? "请稍后重试。",
        });
        return;
      }
      setData(payload.catalog);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: "success",
        title: `已合并 ${payload.merged_group_count} 组重复属性并送审`,
        detail: "已生成待确认方案并更新左侧红点数量，随时可点击「撤销上次合并」恢复。",
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交合并请求。",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleRevert = async () => {
    setBusyKey("revert");
    setNotice(null);
    try {
      const res = await fetch("/api/v2/catalog/recipes/revert", {
        method: "POST",
        headers: { "content-type": "application/json", ...storeHeaders },
        body: JSON.stringify({ actor_id: activeBrand.operator_handle }),
      });
      const payload = (await res.json()) as CatalogRevertResponse & { detail?: string };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `撤销未完成（${res.status}）`,
          detail: payload.detail ?? "当前没有可撤销的合并记录。",
        });
        return;
      }
      setData(payload.catalog);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: "info",
        title: `已撤销上次合并，恢复 ${payload.reverted_group_count} 组待整理写法`,
        detail: "关联待审方案已撤回，左侧待确认数量已同步更新。",
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交撤销请求。",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleDirectDraft = async (product: CatalogProductItem) => {
    setBusyKey(product.sku);
    setNotice(null);
    try {
      const res = await fetch(
        `/api/v2/catalog/products/${encodeURIComponent(product.sku)}/draft-proposal`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify({
            actor_id: activeBrand.operator_handle,
            material_name: "已核验面料与配件",
            size_spec: "全尺码已核对",
            material_cert_verified: true,
            specs_verified: true,
          }),
        },
      );
      const payload = (await res.json()) as ProductDraftProposalResponse & { detail?: string };
      if (!res.ok) {
        setNotice({
          tone: "error",
          title: `生成草稿被拦截（${res.status}）`,
          detail: payload.detail ?? "请补全必填参数后重试。",
        });
        return;
      }
      setData(payload.catalog);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      setNotice({
        tone: "success",
        title: `已为 ${product.sku} 生成上架草稿并送审`,
        detail: "默认以草稿态写入，不会直接对外售卖，请前往「待我确认」审批。",
      });
    } catch {
      setNotice({
        tone: "error",
        title: "网络异常",
        detail: "无法提交草稿申请。",
      });
    } finally {
      setBusyKey(null);
    }
  };

  const openSpecModal = (product: CatalogProductItem) => {
    setSpecProduct(product);
    setMaterialName("");
    setSizeSpec("");
    setCertChecked(false);
    setSpecChecked(false);
    setSpecError(null);
    specDialogRef.current?.showModal();
  };

  const openDetailModal = (product: CatalogProductItem) => {
    setDetailProduct(product);
    detailDialogRef.current?.showModal();
  };

  const submitSpecDraft = async (testBlockMode: boolean) => {
    if (!specProduct) {
      return;
    }
    setBusyKey(specProduct.sku);
    setSpecError(null);
    try {
      const bodyPayload = testBlockMode
        ? {
            actor_id: activeBrand.operator_handle,
            material_name: "",
            size_spec: "",
            material_cert_verified: false,
            specs_verified: false,
          }
        : {
            actor_id: activeBrand.operator_handle,
            material_name: materialName,
            size_spec: sizeSpec,
            material_cert_verified: certChecked,
            specs_verified: specChecked,
          };

      const res = await fetch(
        `/api/v2/catalog/products/${encodeURIComponent(specProduct.sku)}/draft-proposal`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...storeHeaders },
          body: JSON.stringify(bodyPayload),
        },
      );
      const payload = (await res.json()) as ProductDraftProposalResponse & { detail?: string };
      if (!res.ok) {
        setSpecError(
          `系统拦截（HTTP ${res.status}）：${payload.detail ?? "缺少材质证明或实测参数，禁止上架。"}`,
        );
        return;
      }
      setData(payload.catalog);
      setPendingCounts(payload.pending_count, payload.pending_l2_count);
      specDialogRef.current?.close("submitted");
      setNotice({
        tone: "success",
        title: `已补全参数并为 ${specProduct.sku} 生成上架草稿`,
        detail: "草稿已送入「待我确认」，左侧角标已同步更新。",
      });
    } catch {
      setSpecError("网络异常，暂时无法提交，请稍后重试。");
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* 顶部标题区 */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-display text-3xl font-semibold text-on-cream tracking-tight">
            商品管理
          </h1>
          <p className="text-sm text-on-cream-muted">
            {data.context.display_name} · 体检商品参数、合并重复写法与新品草稿上架 · 利润底线{" "}
            <span className="font-mono font-semibold text-primary tabular-nums">
              {`${activeBrand.cm3_floor_pct.toFixed(1)}%`}
            </span>
          </p>
        </div>

        <Link
          href="/approvals"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated transition-colors motion-fast whitespace-nowrap"
        >
          <span>前往待我确认</span>
          <span className="font-mono tabular-nums text-secondary-80">
            ({data.pending_count})
          </span>
          <StitchIcon name="arrowRight" size={13} />
        </Link>
      </header>

      {/* 4 单行胶囊 Tabs */}
      <div
        role="tablist"
        aria-label="商品管理视图"
        className="flex flex-wrap items-center gap-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "products"}
          onClick={() => setActiveTab("products")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "products"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          商品体检与上架
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "recipes"}
          onClick={() => setActiveTab("recipes")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "recipes"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          重复属性合并{" "}
          <span className="font-mono tabular-nums">({data.duplicate_group_count})</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "strategy"}
          onClick={() => setActiveTab("strategy")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "strategy"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          选品策略与定价
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "images"}
          onClick={() => setActiveTab("images")}
          className={[
            "px-4 py-2 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
            activeTab === "images"
              ? "bg-store-green text-on-store-green border-store-green"
              : "bg-cream-soft text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
          ].join(" ")}
        >
          主图与短视频工厂
        </button>
      </div>

      {/* 体检与合并视图：保留 3 等高状态卡与重复合并横幅 */}
      {activeTab === "products" || activeTab === "recipes" ? (
        <>
          {/* 3 等高状态卡 */}
          <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
              <div className="text-xs font-medium text-on-cream-muted">全店商品总数</div>
              <div className="font-mono text-3xl font-semibold text-on-cream tabular-nums self-center">
                {data.total_products_count.toLocaleString("en-US")} 个
              </div>
              <div className="text-xs text-on-cream-muted">包含在售主品、0 元赠品与新品草稿</div>
            </article>

            <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
              <div className="text-xs font-medium text-on-cream-muted">待处理与拦截项</div>
              <div className="font-mono text-3xl font-semibold text-error tabular-nums self-center">
                {data.pending_attention_count} 个
              </div>
              <div className="text-xs text-on-cream-muted">缺材质证明或参数的新品默认禁止上架</div>
            </article>

            <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 grid grid-rows-[auto_1fr_auto] gap-2">
              <div className="text-xs font-medium text-on-cream-muted">可合并重复写法</div>
              <div className="font-mono text-3xl font-semibold text-primary tabular-nums self-center">
                {data.duplicate_group_count} 组
              </div>
              <div className="text-xs text-on-cream-muted">
                {data.merge_applied ? "已合并并送审，支持随时撤销" : "合并后筛选更整齐，不计入修好功劳"}
              </div>
            </article>
          </section>

          {/* 结果通知条 */}
          {notice ? (
            <div
              role="status"
              className={[
                "rounded-card px-5 py-3.5 border flex items-center justify-between gap-3",
                notice.tone === "success"
                  ? "bg-store-green text-on-store-green border-primary-40"
                  : notice.tone === "error"
                    ? "bg-error-soft text-error border-error"
                    : "bg-cream-soft text-on-cream border-gold",
              ].join(" ")}
            >
              <div className="space-y-0.5 min-w-0">
                <div className="text-sm font-semibold flex items-center gap-2">
                  <StitchIcon name={notice.tone === "error" ? "alert" : "check"} size={15} />
                  <span>{notice.title}</span>
                </div>
                <div className="text-xs opacity-90">{notice.detail}</div>
              </div>
              <button
                type="button"
                onClick={() => setNotice(null)}
                aria-label="关闭通知"
                className="p-1.5 rounded-pill border border-current/25 cursor-pointer"
              >
                <StitchIcon name="close" size={14} />
              </button>
            </div>
          ) : null}

          {/* 深林绿横幅：发现可合并的重复属性写法 */}
          <section className="rounded-lg bg-store-green text-on-store-green border border-hairline px-5 py-4 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1 min-w-0">
              <div className="text-sm font-semibold">
                {data.merge_applied
                  ? `已完成 ${data.recipes.length} 组重复属性写法合并并送审`
                  : "发现可合并的重复属性写法"}
              </div>
              <p className="text-xs text-neutral-90/85">
                {data.merge_applied
                  ? "当前商品筛选已预览统一写法，如发现不妥可随时点击右侧撤销。"
                  : "同一规格、颜色或属性存在多种同义写法，合并后方便买家精准筛选。"}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={busyKey !== null || data.merge_applied}
                onClick={() => void handleMerge()}
                className="px-4 py-2 rounded-pill bg-gold text-on-gold text-xs font-semibold cursor-pointer hover:bg-secondary-80 transition-colors motion-fast whitespace-nowrap disabled:bg-forest-elevated disabled:text-neutral-70 disabled:cursor-not-allowed"
              >
                {busyKey === "merge"
                  ? "合并中..."
                  : data.merge_applied
                    ? "已合并送审"
                    : "一键合并并送审"}
              </button>

              <button
                type="button"
                disabled={busyKey !== null || !data.merge_applied}
                onClick={() => void handleRevert()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-pill bg-forest-elevated border border-hairline text-on-store-green text-xs font-semibold cursor-pointer hover:border-primary-80 transition-colors motion-fast whitespace-nowrap disabled:text-neutral-70/70 disabled:cursor-not-allowed"
              >
                <StitchIcon name="undo" size={13} />
                <span>{busyKey === "revert" ? "撤销中..." : "撤销上次合并"}</span>
              </button>
            </div>
          </section>
        </>
      ) : null}

      {/* Tab 1: 商品体检与上架 */}
      {activeTab === "products" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="px-5 py-4 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: "all", label: "全部" },
                  { id: "attention", label: "禁止上架" },
                  { id: "ready", label: "可上架" },
                  { id: "gift", label: "0 元赠品" },
                  { id: "normal", label: "正常在售" },
                ] as { id: ProductFilter; label: string }[]
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setProductFilter(opt.id)}
                  className={[
                    "px-3 py-1 rounded-pill text-xs font-semibold border cursor-pointer transition-colors motion-fast whitespace-nowrap",
                    productFilter === opt.id
                      ? "bg-primary text-on-primary border-primary"
                      : "bg-cream text-on-cream-muted border-hairline-cream hover:border-store-green hover:text-on-cream",
                  ].join(" ")}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-64">
              <StitchIcon
                name="search"
                size={14}
                className="absolute left-3.5 top-1/2 -translate-y-1/2 text-on-cream-muted pointer-events-none"
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜商品名或货号"
                aria-label="搜索商品或货号"
                className="w-full pl-9 pr-4 py-1.5 rounded-pill bg-cream border border-hairline-cream text-xs text-on-cream focus:outline-none focus:border-primary"
              />
            </div>
          </div>

          <div className="overflow-x-auto workbench-scroll">
            <table className="w-full text-left border-collapse min-w-[720px]">
              <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">商品与货号</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">商品类型</th>
                  <th className="py-3 px-4 font-semibold whitespace-nowrap">体检状态</th>
                  <th className="py-3 px-4 font-semibold">主要问题 / 说明</th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream text-sm">
                {filteredProducts.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-xs text-on-cream-muted">
                      没有找到符合条件的商品。
                    </td>
                  </tr>
                ) : (
                  filteredProducts.map((item) => (
                    <tr
                      key={item.sku}
                      className="hover:bg-cream-soft/60 transition-colors motion-fast"
                    >
                      <td className="py-4 px-5">
                        <div className="font-semibold text-on-cream">{item.title}</div>
                        <div className="font-mono text-xs text-on-cream-muted tabular-nums mt-0.5">
                          {item.sku} · {item.price_display}
                        </div>
                      </td>
                      <td className="py-4 px-4 text-xs text-on-cream-muted whitespace-nowrap">
                        {item.product_type}
                      </td>
                      <td className="py-4 px-4 whitespace-nowrap">
                        <span
                          className={[
                            "inline-flex items-center px-3 py-0.5 rounded-pill border text-xs font-semibold whitespace-nowrap",
                            statusPillClass(item.health_status),
                          ].join(" ")}
                        >
                          {item.status_label}
                        </span>
                      </td>
                      <td className="py-4 px-4 text-xs text-on-cream-muted max-w-[300px]">
                        {item.issue_note}
                      </td>
                      <td className="py-4 px-5 text-right whitespace-nowrap">
                        {item.health_status === "BLOCKED_MISSING_SPEC" ? (
                          <button
                            type="button"
                            onClick={() => openSpecModal(item)}
                            className="px-3.5 py-1.5 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
                          >
                            补全参数
                          </button>
                        ) : item.health_status === "READY_FOR_DRAFT" ? (
                          <button
                            type="button"
                            disabled={busyKey === item.sku}
                            onClick={() => void handleDirectDraft(item)}
                            className="px-3.5 py-1.5 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap disabled:bg-hairline-cream disabled:text-on-cream-muted"
                          >
                            {busyKey === item.sku ? "生成中..." : "生成草稿"}
                          </button>
                        ) : item.health_status === "DRAFT_SENT" && item.linked_proposal_id ? (
                          <Link
                            href={`/approvals?proposal=${encodeURIComponent(item.linked_proposal_id)}`}
                            className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-pill bg-store-green text-on-store-green text-xs font-semibold hover:bg-forest-elevated whitespace-nowrap"
                          >
                            <span>去确认</span>
                            <StitchIcon name="arrowRight" size={12} />
                          </Link>
                        ) : (
                          <button
                            type="button"
                            onClick={() => openDetailModal(item)}
                            className="px-3.5 py-1.5 rounded-pill bg-cream-soft border border-hairline-cream text-on-cream text-xs font-semibold cursor-pointer hover:border-store-green whitespace-nowrap"
                          >
                            {item.health_status === "GIFT_EXEMPT" ? "查看规则" : "查看详情"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Tab 2: 重复属性合并明细 */}
      {activeTab === "recipes" ? (
        <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
          <div className="overflow-x-auto workbench-scroll">
            <table className="w-full text-left border-collapse min-w-[640px]">
              <thead className="bg-cream-soft border-b border-hairline-cream text-xs text-on-cream-muted">
                <tr>
                  <th className="py-3 px-5 font-semibold">属性类别</th>
                  <th className="py-3 px-4 font-semibold">现有多种写法</th>
                  <th className="py-3 px-4 font-semibold">建议统一写法</th>
                  <th className="py-3 px-4 font-semibold text-right whitespace-nowrap">
                    涉及商品
                  </th>
                  <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">状态</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-cream text-sm">
                {data.recipes.map((recipe) => (
                  <tr key={recipe.recipe_id}>
                    <td className="py-3.5 px-5 font-semibold text-on-cream whitespace-nowrap">
                      {recipe.attribute_name}
                    </td>
                    <td className="py-3.5 px-4 text-xs text-on-cream-muted font-mono">
                      {recipe.raw_values.join(" / ")}
                    </td>
                    <td className="py-3.5 px-4 text-xs font-semibold text-primary font-mono">
                      {recipe.merged_value}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono tabular-nums text-xs">
                      {recipe.affected_skus} 个
                    </td>
                    <td className="py-3.5 px-5 text-right whitespace-nowrap">
                      <span
                        className={[
                          "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold whitespace-nowrap",
                          recipe.status === "MERGED"
                            ? "bg-primary-20 text-primary-80"
                            : "bg-gold text-on-gold",
                        ].join(" ")}
                      >
                        {recipe.status === "MERGED" ? "已合并" : "待合并"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Tab 3: 选品策略与定价（Stitch Screen 14） */}
      {activeTab === "strategy" ? <StrategyMediaPanel mode="strategy" /> : null}

      {/* Tab 4: 主图与短视频工厂（含存量主图合规检查表） */}
      {activeTab === "images" ? (
        <div className="space-y-5">
          <StrategyMediaPanel mode="media" />
          <section className="rounded-lg bg-cream border border-hairline-cream overflow-hidden">
            <div className="px-5 py-3.5 bg-cream-soft border-b border-hairline-cream flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-on-cream">存量主图合规检查表</h2>
              <span className="text-xs font-mono text-on-cream-muted tabular-nums">
                共 {data.images.length} 项
              </span>
            </div>
            <div className="overflow-x-auto workbench-scroll">
              <table className="w-full text-left border-collapse min-w-[680px]">
                <thead className="bg-cream-soft/60 border-b border-hairline-cream text-xs text-on-cream-muted">
                  <tr>
                    <th className="py-3 px-5 font-semibold">商品与货号</th>
                    <th className="py-3 px-4 font-semibold whitespace-nowrap">图片尺寸</th>
                    <th className="py-3 px-4 font-semibold whitespace-nowrap">背景检查</th>
                    <th className="py-3 px-4 font-semibold whitespace-nowrap">文字标语</th>
                    <th className="py-3 px-5 font-semibold text-right whitespace-nowrap">结论</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline-cream text-sm">
                  {data.images.map((img) => (
                    <tr key={img.sku}>
                      <td className="py-3.5 px-5">
                        <div className="font-semibold text-on-cream">{img.product_name}</div>
                        <div className="font-mono text-xs text-on-cream-muted tabular-nums">
                          {img.sku}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-xs tabular-nums">
                        {img.resolution}
                      </td>
                      <td className="py-3.5 px-4 text-xs text-on-cream-muted">
                        {img.background_check}
                      </td>
                      <td className="py-3.5 px-4 text-xs text-on-cream-muted">
                        {img.text_overlay_check}
                      </td>
                      <td className="py-3.5 px-5 text-right whitespace-nowrap">
                        <span
                          className={[
                            "inline-flex px-3 py-0.5 rounded-pill text-xs font-semibold whitespace-nowrap",
                            img.status === "PASS"
                              ? "bg-primary-20 text-primary-80"
                              : "bg-error-soft text-error border border-error/30",
                          ].join(" ")}
                        >
                          {img.status_label}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : null}

      {/* 缺参商品补全参数与 422 拦截验证弹窗 */}
      <dialog
        ref={specDialogRef}
        aria-labelledby="spec-dialog-title"
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="spec-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                补全参数后生成草稿
              </h3>
              <p className="text-xs text-on-cream-muted mt-1 font-mono tabular-nums">
                {specProduct?.sku} · {specProduct?.title}
              </p>
            </div>
            <button
              type="button"
              onClick={() => specDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="space-y-3 text-xs">
            <div className="space-y-1">
              <label htmlFor="material-input" className="block font-semibold text-on-cream">
                主要材质名称（必填）
              </label>
              <input
                id="material-input"
                type="text"
                value={materialName}
                onChange={(e) => setMaterialName(e.target.value)}
                placeholder="例如：已通过检测的主体材质与认证编号"
                className="w-full px-3.5 py-2 rounded-card bg-cream-soft border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary"
              />
            </div>

            <div className="space-y-1">
              <label htmlFor="size-input" className="block font-semibold text-on-cream">
                实测尺寸规格（必填）
              </label>
              <input
                id="size-input"
                type="text"
                value={sizeSpec}
                onChange={(e) => setSizeSpec(e.target.value)}
                placeholder="例如：核心尺寸、容量或功率实测规格"
                className="w-full px-3.5 py-2 rounded-card bg-cream-soft border border-hairline-cream text-sm text-on-cream focus:outline-none focus:border-primary"
              />
            </div>

            <label className="flex items-start gap-2.5 p-3 rounded-card bg-cream-soft border border-hairline-cream cursor-pointer">
              <input
                type="checkbox"
                checked={certChecked}
                onChange={(e) => setCertChecked(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-on-cream">我已核对材质安全检测证明且在有效期内</span>
            </label>

            <label className="flex items-start gap-2.5 p-3 rounded-card bg-cream-soft border border-hairline-cream cursor-pointer">
              <input
                type="checkbox"
                checked={specChecked}
                onChange={(e) => setSpecChecked(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-on-cream">我已核对尺寸、容量与实测包装清单一致</span>
            </label>

            {specError ? <MissingSpecBlockedCard detail={specError} /> : null}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-hairline-cream">
            <button
              type="button"
              disabled={busyKey !== null}
              onClick={() => void submitSpecDraft(true)}
              className="px-3.5 py-2 rounded-pill bg-cream-soft border border-error/40 text-error text-xs font-semibold cursor-pointer hover:border-error whitespace-nowrap"
            >
              直接提交（测试拦截）
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => specDialogRef.current?.close()}
                className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
              >
                取消
              </button>
              <button
                type="button"
                disabled={busyKey !== null}
                onClick={() => void submitSpecDraft(false)}
                className="px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
              >
                保存并生成草稿
              </button>
            </div>
          </div>
        </div>
      </dialog>

      {/* 商品详情 / 赠品规则弹窗 */}
      <dialog
        ref={detailDialogRef}
        aria-labelledby="detail-dialog-title"
        className="m-auto w-full max-w-md rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="detail-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                {detailProduct?.health_status === "GIFT_EXEMPT" ? "0 元赠品放行说明" : "商品体检详情"}
              </h3>
              <p className="font-mono text-xs text-on-cream-muted mt-1 tabular-nums">
                {detailProduct?.sku} · {detailProduct?.price_display}
              </p>
            </div>
            <button
              type="button"
              onClick={() => detailDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>
          <p className="text-sm text-on-cream-muted leading-relaxed">
            {detailProduct?.detail_summary}
          </p>
          <div className="flex justify-end pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => detailDialogRef.current?.close()}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer whitespace-nowrap"
            >
              知道了
            </button>
          </div>
        </div>
      </dialog>
    </div>
  );
}
