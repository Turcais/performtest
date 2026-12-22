import { CircleAlert, CircleCheck, Info, ShieldAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

const TONES = {
  danger: { cls: "bg-danger-soft text-danger", Icon: CircleAlert, role: "alert" },
  warning: { cls: "bg-warning-soft text-warning", Icon: ShieldAlert, role: undefined },
  success: { cls: "bg-success-soft text-success", Icon: CircleCheck, role: "status" },
  info: { cls: "bg-sunken text-muted", Icon: Info, role: undefined },
} as const;

/** Form ve pencere içi bildirim kutusu (simge + metin; renk tek başına anlam taşımaz). */
export function Notice({ tone, children, className }: { tone: keyof typeof TONES; children: ReactNode; className?: string }) {
  const { cls, Icon, role } = TONES[tone];
  return (
    <div className={cn("flex items-start gap-2.5 rounded-lg px-3.5 py-3 text-sm", cls, className)} role={role}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}
