"use client";

import type { RefObject } from "react";
import type { ApprovalItemView } from "@/lib/types";
import { StitchIcon } from "./StitchIcon";

export interface RollbackTargetState {
  recordId: string;
  proposalId: string | null;
  title: string;
}

interface ApprovalsDialogsProps {
  selectedItem: ApprovalItemView | null;
  checkoutDialogRef: RefObject<HTMLDialogElement | null>;
  rewriteDialogRef: RefObject<HTMLDialogElement | null>;
  rollbackDialogRef: RefObject<HTMLDialogElement | null>;
  rewriteNote: string;
  onRewriteNoteChange: (next: string) => void;
  rewriteError: string | null;
  busyAction: string | null;
  rollbackTarget: RollbackTargetState | null;
  onSubmitRewrite: (item: ApprovalItemView) => void;
  onConfirmRollback: () => void;
}

export function ApprovalsDialogs({
  selectedItem,
  checkoutDialogRef,
  rewriteDialogRef,
  rollbackDialogRef,
  rewriteNote,
  onRewriteNoteChange,
  rewriteError,
  busyAction,
  rollbackTarget,
  onSubmitRewrite,
  onConfirmRollback,
}: ApprovalsDialogsProps) {
  return (
    <>
      {/* 模拟下单结账实测详情弹窗 */}
      <dialog
        ref={checkoutDialogRef}
        aria-labelledby="checkout-dialog-title"
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="checkout-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                模拟下单结账实测详情
              </h3>
              <p className="text-xs text-on-cream-muted mt-1">
                上线前已自动模拟完整加购与结账步骤，以下结果全部通过：
              </p>
            </div>
            <button
              type="button"
              onClick={() => checkoutDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <ul className="space-y-2.5 list-none p-0 m-0">
            {(selectedItem?.checkout_check_steps ?? []).map((step) => (
              <li
                key={step.title}
                className="rounded-card bg-cream-soft border border-hairline-cream p-3.5 flex items-start gap-3"
              >
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary mt-0.5">
                  <StitchIcon name="check" size={11} />
                </span>
                <div className="space-y-0.5">
                  <div className="text-sm font-semibold text-on-cream">{step.title}</div>
                  <p className="text-xs text-on-cream-muted leading-relaxed">{step.detail}</p>
                </div>
              </li>
            ))}
          </ul>

          <div className="flex justify-end pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => checkoutDialogRef.current?.close()}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
            >
              知道了
            </button>
          </div>
        </div>
      </dialog>

      {/* 打回重写弹窗 */}
      <dialog
        ref={rewriteDialogRef}
        aria-labelledby="rewrite-dialog-title"
        className="m-auto w-full max-w-lg rounded-lg bg-cream text-on-cream border border-store-green p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="rewrite-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                打回重写
              </h3>
              <p className="text-xs text-on-cream-muted mt-1">{selectedItem?.title}</p>
            </div>
            <button
              type="button"
              onClick={() => rewriteDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="rewrite-note-input"
              className="block text-xs font-semibold text-on-cream"
            >
              请说明需要修改的地方（必填）
            </label>
            <textarea
              id="rewrite-note-input"
              rows={4}
              autoFocus
              value={rewriteNote}
              onChange={(e) => onRewriteNoteChange(e.target.value)}
              placeholder="例如：把尺码说明写得更简短一些，再补充洗护注意事项。"
              className="w-full rounded-card border border-hairline-cream bg-cream-soft p-3 text-sm text-on-cream focus:outline-none focus:border-primary"
            />
            {rewriteError ? (
              <p className="text-xs text-error font-medium">{rewriteError}</p>
            ) : null}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => rewriteDialogRef.current?.close()}
              className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
            >
              取消
            </button>
            <button
              type="button"
              disabled={busyAction !== null || !selectedItem}
              onClick={() => {
                if (selectedItem) {
                  onSubmitRewrite(selectedItem);
                }
              }}
              className="px-5 py-2 rounded-pill bg-store-green text-on-store-green text-xs font-semibold cursor-pointer hover:bg-forest-elevated whitespace-nowrap"
            >
              {busyAction === "rewrite" ? "提交中..." : "确认打回重写"}
            </button>
          </div>
        </div>
      </dialog>

      {/* 一键撤回二次确认弹窗 */}
      <dialog
        ref={rollbackDialogRef}
        aria-labelledby="rollback-dialog-title"
        className="m-auto w-full max-w-md rounded-lg bg-cream text-on-cream border border-error p-0 shadow-xl"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3
                id="rollback-dialog-title"
                className="font-display text-2xl font-semibold text-on-cream"
              >
                确认撤回这次上线？
              </h3>
              <p className="text-xs text-on-cream-muted mt-1 leading-relaxed">
                撤回后将把「{rollbackTarget?.title}」恢复到修改前的线上版本，并保留本次操作记录。
              </p>
            </div>
            <button
              type="button"
              onClick={() => rollbackDialogRef.current?.close()}
              aria-label="关闭弹窗"
              className="p-1.5 rounded-pill border border-hairline-cream text-on-cream-muted hover:text-on-cream cursor-pointer"
            >
              <StitchIcon name="close" size={16} />
            </button>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline-cream">
            <button
              type="button"
              onClick={() => rollbackDialogRef.current?.close()}
              className="px-4 py-2 rounded-pill bg-cream-soft border border-hairline-cream text-xs font-semibold text-on-cream cursor-pointer whitespace-nowrap"
            >
              先不撤回
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={onConfirmRollback}
              className="px-5 py-2 rounded-pill bg-error text-on-error text-xs font-semibold cursor-pointer hover:bg-error/90 whitespace-nowrap"
            >
              {busyAction === "rollback" ? "撤回中..." : "确认立即撤回"}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
