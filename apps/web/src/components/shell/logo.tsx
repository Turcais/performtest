import { cn } from "@/lib/cn";

/** Performetre işareti: ölçek çentikleri üzerinde yükselen gelişim eğrisi ve ölçüm noktası. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--pf-primary)" />
      <path d="M7 24.5h18" stroke="var(--pf-primary-text)" strokeOpacity="0.35" strokeWidth="1.5" strokeLinecap="round" />
      <path
        d="M9 24.5v-2M13 24.5v-2M17 24.5v-2M21 24.5v-2"
        stroke="var(--pf-primary-text)"
        strokeOpacity="0.35"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M7.5 19.5c3.2 0 4.3-1.6 6-5s3.4-6 9.5-6"
        fill="none"
        stroke="var(--pf-primary-text)"
        strokeWidth="2.25"
        strokeLinecap="round"
      />
      <circle cx="23" cy="8.5" r="2.6" fill="var(--pf-accent)" stroke="var(--pf-primary-text)" strokeWidth="1.5" />
    </svg>
  );
}

export function Logo({ className, compact }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      {compact ? null : (
        <span className="text-[1.0625rem] font-semibold tracking-[-0.02em] text-fg" dir="ltr">
          Performetre
        </span>
      )}
    </span>
  );
}
