"use client";

import * as M from "@radix-ui/react-dropdown-menu";
import { Check } from "lucide-react";
import type { ComponentProps } from "react";
import { cn } from "@/lib/cn";

export const Dropdown = M.Root;
export const DropdownTrigger = M.Trigger;
export const DropdownGroup = M.Group;
export const DropdownRadioGroup = M.RadioGroup;

export function DropdownContent({ className, sideOffset = 6, ...props }: ComponentProps<typeof M.Content>) {
  return (
    <M.Portal>
      <M.Content
        sideOffset={sideOffset}
        className={cn(
          "z-50 min-w-56 overflow-hidden rounded-xl border border-border bg-raised p-1.5 shadow-lg",
          "data-[state=open]:animate-scale-in",
          className,
        )}
        {...props}
      />
    </M.Portal>
  );
}

const itemBase =
  "relative flex min-h-11 cursor-pointer select-none items-center gap-2.5 rounded-md px-3 text-sm text-fg outline-none data-[highlighted]:bg-sunken data-[disabled]:pointer-events-none data-[disabled]:opacity-50 [&_svg]:size-4 [&_svg]:text-muted";

export function DropdownItem({ className, ...props }: ComponentProps<typeof M.Item>) {
  return <M.Item className={cn(itemBase, className)} {...props} />;
}

export function DropdownRadioItem({ className, children, ...props }: ComponentProps<typeof M.RadioItem>) {
  return (
    <M.RadioItem className={cn(itemBase, "pe-9", className)} {...props}>
      {children}
      <M.ItemIndicator className="absolute end-3 inline-flex">
        <Check className="!text-primary" aria-hidden="true" />
      </M.ItemIndicator>
    </M.RadioItem>
  );
}

export function DropdownLabel({ className, ...props }: ComponentProps<typeof M.Label>) {
  return <M.Label className={cn("px-3 pb-1 pt-2 text-xs font-medium text-muted", className)} {...props} />;
}

export function DropdownSeparator({ className, ...props }: ComponentProps<typeof M.Separator>) {
  return <M.Separator className={cn("-mx-1.5 my-1.5 h-px bg-border", className)} {...props} />;
}
