"use client";

import * as LabelPrimitive from "@radix-ui/react-label";
import { CircleAlert } from "lucide-react";
import { cloneElement, isValidElement, useId, type ReactElement, type ReactNode } from "react";
import { cn } from "@/lib/cn";

type FieldProps = {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  required?: boolean;
  className?: string;
  /** Tek bir form denetimi (Input, Select…); id ve aria öznitelikleri otomatik bağlanır. */
  children: ReactElement<Record<string, unknown>>;
  labelAside?: ReactNode;
};

export function Field({ label, hint, error, required, className, children, labelAside }: FieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [errorId, hintId].filter(Boolean).join(" ") || undefined;
  const control = isValidElement(children)
    ? cloneElement(children, {
        id,
        "aria-describedby": describedBy,
        "aria-invalid": error ? true : undefined,
        "aria-required": required || undefined,
      })
    : children;

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex items-baseline justify-between gap-2">
        <LabelPrimitive.Root htmlFor={id} className="text-sm font-medium text-fg">
          {label}
          {required ? <span className="ms-0.5 text-danger" aria-hidden="true">*</span> : null}
        </LabelPrimitive.Root>
        {labelAside}
      </div>
      {control}
      {error ? (
        <p id={errorId} className="flex items-start gap-1.5 text-xs text-danger" role="alert">
          <CircleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      ) : hint ? (
        <p id={hintId} className="text-xs text-muted">{hint}</p>
      ) : null}
    </div>
  );
}
