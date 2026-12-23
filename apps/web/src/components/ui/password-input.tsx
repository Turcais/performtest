"use client";

import { Eye, EyeOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type InputHTMLAttributes } from "react";
import { cn } from "@/lib/cn";
import { Input } from "./input";

/** Göster/gizle düğmeli parola alanı. `Field`in verdiği id ve aria öznitelikleri doğrudan girişe gider (etiket ona bağlanır). */
export function PasswordInput({ className, ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const t = useTranslations("auth");
  const [show, setShow] = useState(false);
  const Icon = show ? EyeOff : Eye;
  return (
    <div className="relative">
      <Input {...props} type={show ? "text" : "password"} dir="ltr" className={cn("pe-12", className)} />
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        className="absolute inset-y-0 end-0 flex w-11 items-center justify-center rounded-e-md text-subtle hover:text-fg"
        aria-label={show ? t("hidePassword") : t("showPassword")}
      >
        <Icon className="size-[1.125rem]" aria-hidden="true" />
      </button>
    </div>
  );
}
