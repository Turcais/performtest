"use client";

import * as S from "@radix-ui/react-switch";
import type { ComponentProps } from "react";
import { cn } from "@/lib/cn";

export function Switch({ className, ...props }: ComponentProps<typeof S.Root>) {
  return (
    <S.Root
      className={cn(
        "relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border border-transparent",
        "bg-border-strong transition-colors data-[state=checked]:bg-primary disabled:cursor-not-allowed disabled:opacity-50",
        "after:absolute after:-inset-2.5 after:content-['']",
        className,
      )}
      {...props}
    >
      <S.Thumb
        className={cn(
          "block size-5 rounded-full bg-white shadow-sm transition-transform duration-150",
          "translate-x-0.5 data-[state=checked]:translate-x-[1.375rem]",
          "rtl:-translate-x-0.5 rtl:data-[state=checked]:-translate-x-[1.375rem]",
        )}
      />
    </S.Root>
  );
}
