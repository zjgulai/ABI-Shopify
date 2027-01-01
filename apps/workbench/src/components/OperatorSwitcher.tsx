"use client";

import { useEffect, useRef, useState } from "react";
import { StitchIcon } from "./StitchIcon";
import { useWorkbenchState } from "./WorkbenchContext";

export function OperatorSwitcher() {
  const {
    currentOperator,
    operatorOptions,
    canSwitchOperator,
    operatorSwitching,
    switchOperator,
  } = useWorkbenchState();
  const [open, setOpen] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    function handleOutsideClick(event: MouseEvent) {
      if (
        menuRef.current &&
        event.target instanceof Node &&
        !menuRef.current.contains(event.target)
      ) {
        setOpen(false);
      }
    }
    function handleEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [open]);

  const handleSelect = async (operatorId: string) => {
    if (!canSwitchOperator || operatorSwitching) {
      return;
    }
    if (operatorId === currentOperator.operator_id) {
      setOpen(false);
      return;
    }
    setSwitchError(null);
    const result = await switchOperator(operatorId);
    if (!result.ok) {
      setSwitchError(result.error ?? "切换身份未完成，请稍后再试");
      return;
    }
    setOpen(false);
  };

  return (
    <div className="relative" ref={menuRef}>
      <button
        type="button"
        onClick={() => {
          setSwitchError(null);
          setOpen((prev) => !prev);
        }}
        aria-expanded={open}
        aria-haspopup="menu"
        data-testid="operator-switcher-button"
        className="inline-flex items-center gap-2 pl-1 pr-2.5 py-1 rounded-pill bg-store-green text-on-store-green border border-hairline text-xs cursor-pointer hover:bg-forest-elevated transition-colors motion-fast whitespace-nowrap"
      >
        <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-pill bg-gold text-on-gold font-mono text-[11px] font-bold">
          {currentOperator.initials}
        </span>
        <span className="font-medium whitespace-nowrap">
          {operatorSwitching ? "切换中..." : currentOperator.compact_label}
        </span>
        <StitchIcon
          name="chevronDown"
          size={13}
          className={[
            "text-neutral-70 shrink-0 transition-transform motion-fast",
            open ? "rotate-180" : "",
          ].join(" ")}
        />
      </button>

      {open ? (
        <div
          role="menu"
          aria-label="当前操作身份与岗位切换"
          data-testid="operator-switcher-menu"
          className="absolute right-0 mt-2 w-[310px] sm:w-[340px] rounded-card bg-cream border border-store-green p-3 shadow-xl z-40 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2 px-1">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-cream">
              <StitchIcon name="shield" size={13} className="text-primary shrink-0" />
              <span>当前身份：{currentOperator.title_zh}</span>
            </span>
            <span className="px-2 py-0.5 rounded-pill bg-cream-soft border border-hairline-cream text-[11px] text-on-cream-muted whitespace-nowrap">
              {canSwitchOperator ? "演练角色可切换" : "统一登录托管"}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-1.5">
            {operatorOptions.map((item) => {
              const selected = item.operator_id === currentOperator.operator_id;
              return (
                <button
                  key={item.operator_id}
                  type="button"
                  role="menuitemradio"
                  aria-checked={selected}
                  disabled={!canSwitchOperator || operatorSwitching}
                  data-testid={`operator-option-${item.operator_id}`}
                  onClick={() => void handleSelect(item.operator_id)}
                  className={[
                    "w-full text-left px-3 py-2.5 rounded-card border transition-colors motion-fast space-y-1",
                    canSwitchOperator ? "cursor-pointer" : "cursor-default",
                    selected
                      ? "bg-store-green text-on-store-green border-gold"
                      : "bg-cream-soft text-on-cream border-hairline-cream hover:border-store-green",
                  ].join(" ")}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <span
                        className={[
                          "inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-pill font-mono text-[11px] font-bold",
                          selected
                            ? "bg-gold text-on-gold"
                            : "bg-cream text-on-cream border border-hairline-cream",
                        ].join(" ")}
                      >
                        {item.initials}
                      </span>
                      <span className="text-xs font-semibold truncate">
                        {item.display_label}
                      </span>
                    </span>
                    {selected ? (
                      <span className="px-2 py-0.5 rounded-pill bg-gold text-on-gold text-[10px] font-semibold whitespace-nowrap">
                        当前使用
                      </span>
                    ) : null}
                  </div>
                  <p
                    className={[
                      "text-[11px] leading-relaxed pl-8",
                      selected ? "text-neutral-90/85" : "text-on-cream-muted",
                    ].join(" ")}
                  >
                    {item.permissions_summary}
                  </p>
                </button>
              );
            })}
          </div>

          {switchError ? (
            <div
              role="alert"
              className="rounded-sm bg-error-soft border border-error px-3 py-2 text-[11px] font-semibold text-error"
            >
              {switchError}
            </div>
          ) : null}

          <div className="rounded-sm bg-cream-soft border border-hairline-cream px-3 py-2 text-[11px] text-on-cream-muted leading-relaxed">
            不同岗位严格分权：运营专员起草送审，审批主管复核上线，且不能审批自己提交的申请。
          </div>
        </div>
      ) : null}
    </div>
  );
}
