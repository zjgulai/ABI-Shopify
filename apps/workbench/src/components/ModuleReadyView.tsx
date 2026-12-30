import Link from "next/link";
import { StitchIcon, type StitchIconName } from "./StitchIcon";

interface CapabilityItem {
  code: string;
  title: string;
  detail: string;
  grade: "R" | "E" | "M";
}

interface ModuleReadyViewProps {
  waveLabel: string;
  title: string;
  subtitle: string;
  icon: StitchIconName;
  operatorFamilies: string[];
  capabilities: CapabilityItem[];
}

export function ModuleReadyView({
  waveLabel,
  title,
  subtitle,
  icon,
  operatorFamilies,
  capabilities,
}: ModuleReadyViewProps) {
  return (
    <div className="space-y-6">
      <section className="rounded-lg bg-store-green text-on-store-green border border-hairline p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-gold text-on-gold font-mono text-xs font-semibold tabular-nums">
                {waveLabel}
              </span>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-pill bg-forest-elevated border border-hairline font-mono text-xs text-primary-80">
                RLS: tnt_momcozy / str_momcozy_us
              </span>
            </div>
            <h1 className="font-display text-3xl font-semibold tracking-tight flex items-center gap-3">
              <StitchIcon name={icon} size={24} className="text-primary-80" />
              <span>{title}</span>
            </h1>
            <p className="text-sm text-neutral-90/85 leading-relaxed">{subtitle}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/cockpit"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-pill bg-forest-elevated border border-hairline text-xs font-medium text-on-store-green hover:border-primary-80 transition-colors motion-fast"
            >
              返回经营驾驶舱
            </Link>
            <Link
              href="/approvals"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-pill bg-primary text-on-primary text-xs font-semibold hover:bg-primary-30 transition-colors motion-fast"
            >
              <span>前往审批中心</span>
              <StitchIcon name="arrowRight" size={14} />
            </Link>
          </div>
        </div>

        <div className="mt-5 pt-4 border-t border-hairline flex flex-wrap items-center gap-2">
          <span className="text-xs text-neutral-70">已注册算子家族：</span>
          {operatorFamilies.map((op) => (
            <span
              key={op}
              className="px-3 py-1 rounded-pill bg-neutral-10/60 border border-hairline font-mono text-xs text-neutral-90"
            >
              {op}
            </span>
          ))}
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {capabilities.map((cap) => (
          <article
            key={cap.code}
            className="rounded-card bg-cream-soft border border-hairline-cream p-5 flex flex-col gap-3"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-primary tabular-nums">
                {cap.code}
              </span>
              <span className="px-2.5 py-0.5 rounded-pill bg-store-green text-on-store-green font-mono text-[11px] font-semibold">
                {cap.grade} 级证据
              </span>
            </div>
            <h2 className="font-display text-lg font-semibold text-on-cream">{cap.title}</h2>
            <p className="text-xs text-on-cream-muted leading-relaxed">{cap.detail}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
