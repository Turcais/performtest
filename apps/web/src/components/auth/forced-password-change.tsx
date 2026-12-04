"use client";

import { useLocale } from "next-intl";
import { PasswordForm } from "./password-form";

export function ForcedPasswordChange() {
  const locale = useLocale();
  return <PasswordForm onDone={() => window.location.assign(`/${locale}`)} />;
}
