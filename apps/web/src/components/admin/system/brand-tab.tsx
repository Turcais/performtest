"use client";

import type { Brand } from "@performetre/api-client";
import { accents, type AccentName } from "@performetre/tokens";
import { useMutation } from "@tanstack/react-query";
import { Check, ImageUp, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { useBrand } from "@/components/shell/brand-context";
import { Logo } from "@/components/shell/logo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { fileToBase64 } from "@/lib/file-base64";
import { useApiErrorToast } from "@/lib/use-api-error";

const MAX_LOGO = 512 * 1024;

export function BrandTab() {
  const t = useTranslations();
  const brand = useBrand();
  const router = useRouter();
  const showError = useApiErrorToast();
  const file = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(brand.org_name);
  const [accent, setAccent] = useState<AccentName>(brand.accent);
  // Marka sunucuda <html>'e yazılır: kayıttan sonra sayfa verisi yenilenir, her yerde birlikte değişir.
  const done = (_: Brand) => { toast.success(t("system.saved")); router.refresh(); };
  const save = useMutation({ mutationFn: () => api.system.saveBrand({ org_name: name.trim(), accent }), onSuccess: done, onError: showError });
  const logo = useMutation({
    mutationFn: async (f: File | null) => (f ? api.system.saveLogo(await fileToBase64(f)) : api.system.deleteLogo()),
    onSuccess: done, onError: showError,
  });

  function pick(f: File | undefined) {
    if (file.current) file.current.value = "";
    if (!f) return;
    if (f.size > MAX_LOGO) toast.error(t("errors.system_logo_too_large"));
    else logo.mutate(f);
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <CardHeader>
            <CardTitle>{t("system.brand.title")}</CardTitle>
            <CardDescription>{t("system.brand.about")}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <Field label={t("system.brand.name")} hint={t("system.brand.nameHint")} className="max-w-md">
              <Input value={name} maxLength={60} autoComplete="organization" onChange={(e) => setName(e.target.value)} />
            </Field>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2 text-sm font-medium">{t("system.brand.accent")}</legend>
              <div className="flex flex-wrap gap-3">
                {(Object.keys(accents) as AccentName[]).map((k) => (
                  <label key={k} className={cn("flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg border px-3 text-sm has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-primary/30",
                    accent === k ? "border-primary bg-primary-soft font-semibold text-on-primary-soft" : "border-border hover:bg-sunken")}>
                    <input type="radio" name="accent" value={k} checked={accent === k} onChange={() => setAccent(k)} className="sr-only" />
                    <span className="flex size-6 items-center justify-center rounded-full" style={{ background: accents[k].light.primary, color: accents[k].light.primaryText }} aria-hidden="true">
                      {accent === k ? <Check className="size-4" /> : null}
                    </span>
                    {t(`system.brand.color.${k}`)}
                  </label>
                ))}
              </div>
              <p className="text-xs text-muted">{t("system.brand.accentHint")}</p>
            </fieldset>
          </CardContent>
          <CardFooter><Button type="submit" loading={save.isPending} disabled={name.trim() === brand.org_name && accent === brand.accent}>{t("common.save")}</Button></CardFooter>
        </form>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("system.brand.logo")}</CardTitle>
          <CardDescription>{t("system.brand.logoHint")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-start gap-5">
          <div className="flex h-16 max-w-full items-center rounded-lg border border-border bg-canvas px-5"><Logo /></div>
          <input ref={file} type="file" accept="image/png,image/jpeg" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => pick(e.target.files?.[0])} />
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" loading={logo.isPending} onClick={() => file.current?.click()}>
              {logo.isPending ? null : <ImageUp aria-hidden="true" />}{t("system.brand.upload")}
            </Button>
            {brand.logo_version ? (
              <Button variant="ghost" disabled={logo.isPending} onClick={() => logo.mutate(null)}><Trash2 aria-hidden="true" />{t("system.brand.remove")}</Button>
            ) : null}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
