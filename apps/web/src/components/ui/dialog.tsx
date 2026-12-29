"use client";

import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

export function DialogContent({
  title,
  description,
  children,
  className,
  closeLabel,
  persistent,
}: {
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  className?: string;
  closeLabel: string;
  /** Dışına dokununca kapanmaz (süren ölçüm yanlışlıkla bitmesin). */
  persistent?: boolean;
}) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-[var(--pf-overlay)] backdrop-blur-[2px] data-[state=open]:animate-fade-in" />
      <D.Content
        onInteractOutside={persistent ? (e) => e.preventDefault() : undefined}
        className={cn(
          "fixed start-1/2 top-1/2 z-50 flex max-h-[min(90dvh,760px)] w-[calc(100vw-2rem)] max-w-lg -translate-y-1/2 flex-col",
          "rounded-2xl border border-border bg-raised shadow-lg ltr:-translate-x-1/2 rtl:translate-x-1/2",
          "data-[state=open]:animate-scale-in focus:outline-none",
          className,
        )}
      >
        <div className="flex items-start justify-between gap-4 px-6 pt-6">
          <div className="flex flex-col gap-1">
            <D.Title className="text-lg font-semibold tracking-[-0.01em]">{title}</D.Title>
            {description ? <D.Description className="text-sm text-muted">{description}</D.Description> : null}
          </div>
          <D.Close
            className="-me-2 -mt-2 inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-fg"
            aria-label={closeLabel}
          >
            <X className="size-5" aria-hidden="true" />
          </D.Close>
        </div>
        <div className="min-h-0 overflow-y-auto px-6 pb-6 pt-5">{children}</div>
      </D.Content>
    </D.Portal>
  );
}
