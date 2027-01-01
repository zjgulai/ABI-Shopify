"use client";

import Link from "next/link";
import { useEffect } from "react";
import type { CheckoutCheckStep } from "@/lib/types";
import { StitchIcon } from "./StitchIcon";

/* ---------- Screen 08: Reusable Empty / Blocked / Busy Cards ---------- */

interface EmptyStateCardProps {
  title?: string;
  description?: string;
  actionLabel?: string;
  actionHref?: string;
  onAction?: () => void;
}

export function EmptyStateCard({
  title = "今日待确认已全部清零",
  description = "当前没有需要您人工确认的店铺修改，自动巡检仍在后台持续盯盘，有异常会第一时间通知。",
  actionLabel = "去看看自动巡检",
  actionHref = "/routines",
  onAction,
}: EmptyStateCardProps) {
  return (
    <article className="h-full rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col justify-between gap-4">
      <div className="space-y-2.5">
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
          <StitchIcon name="check" size={13} />
          <span>空态</span>
        </span>
        <h3 className="font-display text-lg font-semibold text-on-cream">{title}</h3>
        <p className="text-xs text-on-cream-muted leading-relaxed">{description}</p>
      </div>
      <div>
        {onAction ? (
          <button
            type="button"
            onClick={onAction}
            className="inline-flex items-center justify-center min-h-[40px] px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap"
          >
            {actionLabel}
          </button>
        ) : (
          <Link
            href={actionHref}
            className="inline-flex items-center justify-center min-h-[40px] px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold hover:bg-primary-30 transition-colors motion-fast whitespace-nowrap"
          >
            {actionLabel}
          </Link>
        )}
      </div>
    </article>
  );
}

interface MissingSpecBlockedCardProps {
  title?: string;
  detail: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function MissingSpecBlockedCard({
  title = "该商品暂不可自动上架",
  detail,
  actionLabel = "去补充参数",
  onAction,
}: MissingSpecBlockedCardProps) {
  return (
    <article
      role="alert"
      className="h-full rounded-card bg-error-soft border border-error p-5 flex flex-col justify-between gap-3"
    >
      <div className="space-y-2">
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-error text-on-error text-xs font-semibold whitespace-nowrap">
          <StitchIcon name="alert" size={13} />
          <span>缺参拦截态</span>
        </span>
        <h3 className="font-display text-lg font-semibold text-on-cream">{title}</h3>
        <p className="text-xs leading-relaxed text-error font-medium">{detail}</p>
      </div>
      {onAction ? (
        <div>
          <button
            type="button"
            onClick={onAction}
            className="inline-flex items-center justify-center min-h-[40px] px-5 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
          >
            {actionLabel}
          </button>
        </div>
      ) : null}
    </article>
  );
}

interface ApiBusyRetryCardProps {
  title?: string;
  description?: string;
  retrySeconds?: number;
  onRetry: () => void;
}

export function ApiBusyRetryCard({
  title = "Shopify 店铺接口当前繁忙",
  description = "大促期间同步请求较多，系统已自动排队保护，将在 45 秒后自动重试，您的修改不会丢失。",
  retrySeconds = 45,
  onRetry,
}: ApiBusyRetryCardProps) {
  return (
    <article className="h-full rounded-card bg-cream-soft border border-gold p-5 flex flex-col justify-between gap-4">
      <div className="space-y-2">
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-gold text-on-gold text-xs font-semibold whitespace-nowrap">
          <StitchIcon name="sync" size={13} />
          <span>接口繁忙态</span>
        </span>
        <h3 className="font-display text-lg font-semibold text-on-cream">{title}</h3>
        <p className="text-xs text-on-cream-muted leading-relaxed">{description}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center justify-center min-h-[40px] px-5 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold cursor-pointer hover:bg-primary-30 whitespace-nowrap"
        >
          立即重试
        </button>
        <span className="font-mono text-xs text-on-cream-muted tabular-nums whitespace-nowrap">
          {retrySeconds}s 后重试
        </span>
      </div>
    </article>
  );
}

/* ---------- Screen 08: 480px Right Slide-Over Drawer ---------- */

interface E2EReplayDrawerProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  subtitle?: string;
  badgeText?: string;
  steps?: CheckoutCheckStep[];
  summaryCards?: Array<{ label: string; value: string; detail: string }>;
}

export function E2EReplayDrawer({
  open,
  onClose,
  title = "模拟下单实测详情",
  subtitle = "已完成全链路加购与结账校验",
  badgeText = "模拟下单实测通过",
  steps = [],
  summaryCards = [],
}: E2EReplayDrawerProps) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      style={{ backgroundColor: "rgba(4, 32, 26, 0.56)" }}
      onClick={onClose}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        className="h-full w-full max-w-[480px] bg-cream text-on-cream border-l border-store-green shadow-2xl flex flex-col"
      >
        <header className="px-6 py-5 bg-cream-soft border-b border-hairline-cream flex items-start justify-between gap-3">
          <div className="space-y-1.5 min-w-0">
            <span className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-pill bg-primary-20 text-primary-80 text-xs font-semibold whitespace-nowrap">
              <StitchIcon name="check" size={12} />
              <span>{badgeText}</span>
            </span>
            <h2 className="font-display text-2xl font-semibold text-on-cream leading-snug">
              {title}
            </h2>
            <p className="text-xs text-on-cream-muted">{subtitle}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭抽屉"
            className="p-2 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer shrink-0"
          >
            <StitchIcon name="close" size={16} />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto workbench-scroll p-6 space-y-4">
          {steps.length > 0 ? (
            <ul className="space-y-3 list-none p-0 m-0">
              {steps.map((step) => (
                <li
                  key={step.title}
                  className="rounded-card bg-cream-soft border border-hairline-cream p-4 flex items-start gap-3"
                >
                  <span
                    className={[
                      "inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full mt-0.5",
                      step.passed
                        ? "bg-primary text-on-primary"
                        : "bg-error text-on-error",
                    ].join(" ")}
                  >
                    <StitchIcon name={step.passed ? "check" : "alert"} size={11} />
                  </span>
                  <div className="space-y-0.5 min-w-0">
                    <div className="text-sm font-semibold text-on-cream">{step.title}</div>
                    <p className="text-xs text-on-cream-muted leading-relaxed">{step.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}

          {summaryCards.length > 0 ? (
            <div className="space-y-2.5">
              {summaryCards.map((card) => (
                <div
                  key={card.label}
                  className="rounded-card bg-store-green text-on-store-green border border-hairline p-4 space-y-1"
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-primary-80">{card.label}</span>
                    <span className="font-mono tabular-nums text-secondary-80">{card.value}</span>
                  </div>
                  <p className="text-xs text-neutral-90/90 leading-relaxed">{card.detail}</p>
                </div>
              ))}
            </div>
          ) : null}
        </div>

        <footer className="px-6 py-4 bg-cream-soft border-t border-hairline-cream flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[42px] px-6 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
          >
            关闭
          </button>
        </footer>
      </aside>
    </div>
  );
}

/* ---------- Screen 08: 460px Centered High-Risk Rollback Modal ---------- */

interface RollbackConfirmModalProps {
  open: boolean;
  title: string;
  description?: string;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function RollbackConfirmModal({
  open,
  title,
  description,
  busy = false,
  onCancel,
  onConfirm,
}: RollbackConfirmModalProps) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onCancel();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onCancel]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: "rgba(4, 32, 26, 0.56)" }}
      onClick={onCancel}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="shared-rollback-modal-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[460px] rounded-lg bg-cream text-on-cream border border-error p-6 shadow-2xl space-y-4"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-error">
              <StitchIcon name="undo" size={14} />
              <span>高危操作 · 二次确认</span>
            </div>
            <h2
              id="shared-rollback-modal-title"
              className="font-display text-2xl font-semibold text-on-cream"
            >
              一键撤回此次修改
            </h2>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="关闭弹窗"
            className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
          >
            <StitchIcon name="close" size={16} />
          </button>
        </div>

        <p className="text-xs text-on-cream-muted leading-relaxed">
          {description ?? `确认将「${title}」恢复到修改前的线上状态？`}
        </p>

        <div className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 space-y-2 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="text-on-cream-muted">恢复内容</span>
            <span className="font-semibold text-on-cream">修改前原版快照</span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-on-cream-muted">预计生效时间</span>
            <span className="font-mono font-semibold text-primary tabular-nums">30 秒内生效</span>
          </div>
        </div>

        <div className="flex items-center gap-2 rounded-sm bg-store-green text-on-store-green px-3 py-2 text-[11px]">
          <StitchIcon name="shield" size={14} className="text-primary-80 shrink-0" />
          <span>撤回会保留完整操作记录，绝不删除商品或历史订单</span>
        </div>

        <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
          <button
            type="button"
            onClick={onCancel}
            className="min-h-[42px] px-5 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
          >
            取消
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirm}
            className="min-h-[42px] px-5 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap disabled:opacity-70"
          >
            {busy ? "撤回中..." : "确认撤回"}
          </button>
        </div>
      </div>
    </div>
  );
}
