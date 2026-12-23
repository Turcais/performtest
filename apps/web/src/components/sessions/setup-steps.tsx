"use client";

import type { Athlete, CatalogTest, Study } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Check, Info, Plus, Search, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useDeferredValue, useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { ageOf, fullName } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { prune, todayIso, type Payload } from "./queue";

type Update = (fn: (p: Payload) => Payload) => void;

const fold = (s: string) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/\p{M}/gu, "").replace(/ı/g, "i");

export function TestsStep({ payload, update, tests }: { payload: Payload; update: Update; tests: Record<string, CatalogTest> }) {
  const t = useTranslations();
  const c = useCatalogText();
  const [q, setQ] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const available = useMemo(
    () => Object.values(tests).filter((x) => x.bulk_entry && !x.closed && !payload.tests.includes(x.name) && (!query || fold([x.name, x.category, x.battery ?? ""].flatMap((s) => [s, c.name(s)]).join(" ")).includes(query))),
    [payload.tests, query, tests, c],
  );
  const order = useQuery({
    queryKey: ["catalog", "order", payload.tests],
    queryFn: () => api.catalog.orderWarnings(payload.tests),
    enabled: payload.tests.length > 1,
    staleTime: Infinity,
  });
  const move = (i: number, d: -1 | 1) =>
    update((p) => {
      const list = [...p.tests];
      [list[i], list[i + d]] = [list[i + d]!, list[i]!];
      return { ...p, tests: list };
    });

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>{t("sessions.selectedTests", { count: payload.tests.length })}</CardTitle>
          <CardDescription>{t("sessions.testsOrderHint")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {!payload.tests.length ? <p className="text-sm text-muted">{t("sessions.noTestsYet")}</p> : null}
          <ol className="flex flex-col gap-2">
            {payload.tests.map((name, i) => (
              <li key={name} className="flex items-center gap-2 rounded-lg border border-border bg-surface p-2 ps-3">
                <span className="w-6 text-sm tabular text-muted">{i + 1}.</span>
                <span className="min-w-0 flex-1 text-sm font-medium">{c.name(name)}</span>
                <Button variant="ghost" size="icon" disabled={i === 0} onClick={() => move(i, -1)} aria-label={t("sessions.moveUp", { name: c.name(name) })}><ArrowUp aria-hidden="true" /></Button>
                <Button variant="ghost" size="icon" disabled={i === payload.tests.length - 1} onClick={() => move(i, 1)} aria-label={t("sessions.moveDown", { name: c.name(name) })}><ArrowDown aria-hidden="true" /></Button>
                <Button variant="ghost" size="icon" onClick={() => update((p) => prune({ ...p, tests: p.tests.filter((x) => x !== name) }))} aria-label={t("sessions.removeTest", { name: c.name(name) })}><X aria-hidden="true" /></Button>
              </li>
            ))}
          </ol>
          {order.data?.length ? (
            <div className="flex flex-col gap-2 rounded-lg bg-info-soft p-3 text-sm" role="note">
              <p className="flex items-center gap-2 font-medium"><Info className="size-4 text-info" aria-hidden="true" />{t("sessions.orderTitle")}</p>
              <ul className="list-disc ps-5">
                {order.data.map((w, i) => (
                  <li key={i}>
                    {t("sessions.orderWarning", {
                      earlier: c.name(w.earlier), later: c.name(w.later),
                      earlierComponent: t(`catalog.component.${w.earlier_component as "power"}`),
                      laterComponent: t(`catalog.component.${w.later_component as "power"}`),
                    })}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("sessions.addTests")}</CardTitle>
          <CardDescription>{t("sessions.addTestsHint")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <label className="relative block">
            <span className="sr-only">{t("catalog.search")}</span>
            <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("catalog.search")} className="ps-9" />
          </label>
          {!Object.keys(tests).length ? <Skeleton className="h-40" /> : null}
          <ul className="flex max-h-[28rem] flex-col gap-1 overflow-y-auto">
            {available.map((x) => (
              <li key={x.name}>
                <button
                  type="button"
                  disabled={payload.tests.length >= 40}
                  onClick={() => update((p) => ({ ...p, tests: [...p.tests, x.name] }))}
                  className="flex min-h-11 w-full items-center gap-3 rounded-md px-3 py-2 text-start text-sm hover:bg-sunken disabled:opacity-50"
                >
                  <Plus className="size-4 shrink-0 text-primary" aria-hidden="true" />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{c.name(x.name)}</span>
                    <span className="block truncate text-muted">{c.name(x.battery ?? x.branch ?? x.category)}</span>
                  </span>
                  <Badge>{t(`catalog.card.${x.card}`)}</Badge>
                </button>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}

export function AthletesStep({ payload, update, athletes, study }: { payload: Payload; update: Update; athletes: Athlete[]; study?: Study }) {
  const t = useTranslations();
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const [studyGroup, setStudyGroup] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const selected = new Set(payload.athletes);
  const groups = useMemo(() => [...new Set(athletes.map((a) => a.group_name).filter(Boolean))].sort(), [athletes]);
  const visible = athletes.filter((a) => !a.archived_at && (!group || a.group_name === group) && (!studyGroup || study?.assignments[a.id] === studyGroup) && (!query || fold(fullName(a)).includes(query)));
  const toggle = (id: string) =>
    update((p) => prune({ ...p, athletes: p.athletes.includes(id) ? p.athletes.filter((x) => x !== id) : [...p.athletes, id] }));

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("sessions.selectedAthletes", { count: payload.athletes.length })}</CardTitle>
        <CardDescription>{t("sessions.athletesHint")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <label className="relative block w-full sm:max-w-sm">
            <span className="sr-only">{t("athletes.search")}</span>
            <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("athletes.search")} className="ps-9" />
          </label>
          {groups.length ? (
            <Select value={group} onChange={(e) => setGroup(e.target.value)} className="w-full sm:w-56" aria-label={t("athletes.group")}>
              <option value="">{t("sessions.allGroups")}</option>
              {groups.map((g) => <option key={g} value={g}>{g}</option>)}
            </Select>
          ) : null}
          {study?.groups.length ? (
            <Select value={studyGroup} onChange={(e) => setStudyGroup(e.target.value)} className="w-full sm:w-56" aria-label={t("sessions.studyGroup")}>
              <option value="">{t("sessions.studyGroup")}</option>
              {study.groups.map((g) => <option key={g} value={g}>{g}</option>)}
            </Select>
          ) : null}
          <div className="flex gap-2 sm:ms-auto">
            <Button variant="secondary" size="sm" onClick={() => update((p) => ({ ...p, athletes: [...p.athletes, ...visible.map((a) => a.id).filter((id) => !p.athletes.includes(id))].slice(0, 300) }))}>
              {t("sessions.selectAll")}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => update((p) => prune({ ...p, athletes: p.athletes.filter((id) => !visible.some((a) => a.id === id)) }))}>
              {t("sessions.clearSelection")}
            </Button>
          </div>
        </div>
        {!athletes.length ? <p className="text-sm text-muted">{t("sessions.noAthletes")}</p> : null}
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {visible.map((a) => {
            const on = selected.has(a.id);
            return (
              <li key={a.id}>
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={on}
                  onClick={() => toggle(a.id)}
                  className={cn(
                    "flex min-h-14 w-full items-center gap-3 rounded-lg border px-3 py-2 text-start text-sm transition-colors",
                    on ? "border-primary bg-primary-soft text-on-primary-soft" : "border-border bg-surface hover:bg-sunken",
                  )}
                >
                  <span className={cn("flex size-6 shrink-0 items-center justify-center rounded border", on ? "border-primary bg-primary text-on-primary" : "border-border-strong")}>
                    {on ? <Check className="size-4" aria-hidden="true" /> : null}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{fullName(a)}</span>
                    <span className="block text-muted">
                      {[ageOf(a) != null ? t("sessions.ageShort", { age: ageOf(a)! }) : null, t(`athletes.sexValue.${a.sex as "female"}`), study?.assignments[a.id] || a.group_name || null].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  {on ? <span className="tabular text-sm font-semibold">{payload.athletes.indexOf(a.id) + 1}</span> : null}
                </button>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

export function InfoStep({ payload, update }: { payload: Payload; update: Update }) {
  const t = useTranslations("sessions");
  const info = payload.info ?? { name: "", location: "", administrator: "" };
  const set = (k: "name" | "held_on" | "location" | "administrator", v: string) =>
    update((p) => ({ ...p, info: { ...(p.info ?? { name: "", location: "", administrator: "" }), [k]: k === "held_on" ? v || null : v } }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("infoTitle")}</CardTitle>
        <CardDescription>{t("infoHint")}</CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {payload.study ? null : (
          <Field label={t("name")} hint={t("nameHint")}>
            <Input value={info.name ?? ""} onChange={(e) => set("name", e.target.value)} maxLength={200} placeholder={t("namePlaceholder")} />
          </Field>
        )}
        <Field label={t("date")} hint={t("dateHint")}>
          <Input type="date" value={info.held_on ?? ""} max={todayIso()} onChange={(e) => set("held_on", e.target.value)} />
        </Field>
        <Field label={t("location")}>
          <Input value={info.location ?? ""} onChange={(e) => set("location", e.target.value)} maxLength={200} />
        </Field>
        <Field label={t("administrator")}>
          <Input value={info.administrator ?? ""} onChange={(e) => set("administrator", e.target.value)} maxLength={200} />
        </Field>
      </CardContent>
    </Card>
  );
}
