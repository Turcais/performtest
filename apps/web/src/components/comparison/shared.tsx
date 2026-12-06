"use client";

import type { CompareTest, ExportFormat, Locale } from "@performetre/api-client";
import { Download, History, Search, Sheet } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useId, useMemo, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useApiErrorToast } from "@/lib/use-api-error";
import { cn } from "@/lib/cn";

/** Yön simgeleri (eski KARS_YON_ISARETI): renk tek başına anlam taşımaz, simge + sözcük birlikte. */
export const VERDICT_MARK = { better: "✓", worse: "!", same: "=", increased: "▲", decreased: "▼" } as const;

export type PickItem = { id: string; label: string; sub?: string };

/**
 * Onay kutulu çoklu seçim sütunu (eski `secim_sutunu`): arama yalnız görünümü süzer (gizlenen seçim kalır);
 * "Tümünü seç" görünenleri seçer, "Temizle" hepsini bırakır.
 */
export function PickList({ title, hint, items, selected, onChange }: {
  title: string; hint?: string; items: PickItem[]; selected: string[]; onChange: (ids: string[]) => void;
}) {
  const t = useTranslations("comparison.pick");
  const [q, setQ] = useState("");
  const id = useId();
  const visible = useMemo(() => {
    const needle = q.trim().toLocaleLowerCase();
    return needle ? items.filter((i) => i.label.toLocaleLowerCase().includes(needle)) : items;
  }, [items, q]);
  const set = new Set(selected);
  const toggle = (k: string, on: boolean) =>
    onChange(on ? items.filter((i) => set.has(i.id) || i.id === k).map((i) => i.id) : selected.filter((s) => s !== k));
  return (
    <Card className="min-w-0">
      <CardContent className="flex flex-col gap-3 pt-5">
        <div>
          <h3 id={`${id}-title`} className="font-semibold">{title}</h3>
          {hint ? <p className="text-sm text-muted">{hint}</p> : null}
        </div>
        <div className="relative">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} className="ps-9"
            placeholder={t("searchPlaceholder")} aria-label={t("search")} />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Button type="button" variant="secondary" title={t("selectAllHint")}
            onClick={() => onChange(items.filter((i) => set.has(i.id) || visible.some((v) => v.id === i.id)).map((i) => i.id))}>
            {t("selectAll")}
          </Button>
          <Button type="button" variant="secondary" onClick={() => onChange([])}>{t("clear")}</Button>
        </div>
        <ul className="max-h-72 overflow-y-auto rounded-lg border border-border" aria-labelledby={`${id}-title`}>
          {visible.length === 0 ? <li className="px-3 py-3 text-sm text-muted">{t("noMatch")}</li> : null}
          {visible.map((i) => (
            <li key={i.id} className="border-b border-border last:border-b-0">
              <label className="flex min-h-11 cursor-pointer items-center gap-3 px-3 py-1.5 text-sm hover:bg-sunken/60">
                <input type="checkbox" className="size-5 shrink-0 accent-[var(--pf-primary)]" checked={set.has(i.id)}
                  onChange={(e) => toggle(i.id, e.target.checked)} />
                <span className="min-w-0">
                  <span className="block truncate">{i.label}</span>
                  {i.sub ? <span className="block truncate text-xs text-muted">{i.sub}</span> : null}
                </span>
              </label>
            </li>
          ))}
        </ul>
        <p className="text-sm text-muted" aria-live="polite">{t("selected", { count: selected.length })}</p>
      </CardContent>
    </Card>
  );
}

/** Test ve değişken seçimi; seçili test listede yoksa ilk test. */
export function TestVariablePicker({ label, tests, test, variable, onChange }: {
  label: string; tests: CompareTest[]; test: string; variable: string; onChange: (test: string, variable: string) => void;
}) {
  const t = useTranslations("comparison");
  const current = tests.find((x) => x.test === test) ?? tests[0];
  const vars = current?.variables ?? [];
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Field label={label}>
        <Select value={current?.test ?? ""} disabled={!tests.length}
          onChange={(e) => onChange(e.target.value, tests.find((x) => x.test === e.target.value)?.variables[0]?.name ?? "")}>
          {!tests.length ? <option value="">—</option> : null}
          {tests.map((x) => <option key={x.test} value={x.test}>{x.test}</option>)}
        </Select>
      </Field>
      <Field label={t("variable")}>
        <Select value={vars.some((v) => v.name === variable) ? variable : (vars[0]?.name ?? "")} disabled={!vars.length}
          onChange={(e) => onChange(current?.test ?? "", e.target.value)}>
          {!vars.length ? <option value="">—</option> : null}
          {vars.map((v) => <option key={v.name} value={v.name}>{withUnit(v.name, v.unit)}</option>)}
        </Select>
      </Field>
    </div>
  );
}

/** Ekranda seçili test/değişken (liste değişince düşen seçim yerine ilk geçerli olan). */
export function resolvePick(tests: CompareTest[] | undefined, test: string, variable: string) {
  const cur = tests?.find((x) => x.test === test) ?? tests?.[0];
  const v = cur?.variables.find((x) => x.name === variable) ?? cur?.variables[0];
  return { test: cur?.test ?? "", variable: v?.name ?? "", normed: v?.normed ?? false };
}

/** Sonuç bölümü: basılana kadar pasif; seçim değişince "sonuç eski" (eski `_pasif` / `_durum`). */
export function ResultFrame({ pending, stale, loading, children }: {
  pending: string | null; stale: boolean; loading: boolean; children: ReactNode;
}) {
  const t = useTranslations("comparison");
  return (
    <section aria-live="polite" className={cn("min-w-0 rounded-xl border border-border bg-surface p-4 sm:p-6",
      pending ? "border-dashed" : "")}>
      {pending ? <p className="py-6 text-center text-muted">{pending}</p> : (
        <div className="flex flex-col gap-4">
          {stale ? (
            <p className="flex items-start gap-2 rounded-lg border border-border bg-sunken px-3 py-2 text-sm">
              <History className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{t("stale")}
            </p>
          ) : null}
          {loading ? <div className="flex justify-center py-8"><Spinner /></div> : children}
        </div>
      )}
    </section>
  );
}

export function Notice({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-lg border border-border bg-sunken px-3 py-2 text-sm [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0">
      {icon}<span>{children}</span>
    </p>
  );
}

/** Excel / CSV indirme: sunucu ekrandaki sonucu yazar (hesap yok); dil kullanıcının dili. */
export function ExportButtons({ run }: { run: (format: ExportFormat, lang: Locale) => Promise<{ blob: Blob; filename: string }> }) {
  const t = useTranslations("comparison");
  const locale = useLocale() as Locale;
  const onError = useApiErrorToast();
  const [busy, setBusy] = useState<ExportFormat | null>(null);
  const go = async (f: ExportFormat) => {
    setBusy(f);
    try {
      const { blob, filename } = await run(f, locale);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      onError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <Button type="button" variant="secondary" onClick={() => go("xlsx")} disabled={busy != null}>
        {busy === "xlsx" ? <Spinner /> : <Sheet aria-hidden="true" />}{t("exportXlsx")}
      </Button>
      <Button type="button" variant="secondary" onClick={() => go("csv")} disabled={busy != null}>
        {busy === "csv" ? <Spinner /> : <Download aria-hidden="true" />}{t("exportCsv")}
      </Button>
    </div>
  );
}

/** Sonuç başlığı: "Test — Değişken (birim)". */
export function ResultTitle({ test, variable, unit }: { test: string; variable: string; unit: string }) {
  return <h3 className="text-base font-semibold">{test} — {withUnit(variable, unit)}</h3>;
}

/** "Deneme 1 (cm)" zaten birimi taşıyorsa birim yeniden eklenmez. */
export function withUnit(name: string, unit: string) {
  return unit && !name.includes(`(${unit})`) ? `${name} (${unit})` : name;
}
