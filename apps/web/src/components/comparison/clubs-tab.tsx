"use client";

import type { ClubLabel, CompareClubs, CompareClubsInput } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { Info, Lock } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api-browser";
import { useNum } from "@/components/results/charts";
import { Notice, resolvePick, ResultFrame, ResultTitle, TestVariablePicker } from "./shared";

export function useClubLabel() {
  const tk = useTranslations("comparison.clubs");
  return (c: ClubLabel) => (c.own ? (c.name ?? "") : tk("clubN", { n: c.index ?? 0 }));
}

/**
 * Kulüpler arası (eski 38o): yalnız onaylı kulüpler, yalnız toplu değerler. Seçili kulüp adıyla, ötekiler
 * "Kulüp 1, 2…"; n < 10 hücrede değer yok; en küçük / en büyük yok; sıra bant → cinsiyet → kulüp.
 */
export function ClubsTab({ club }: { club: WorkClub }) {
  const t = useTranslations("comparison");
  const tk = useTranslations("comparison.clubs");
  const label = useClubLabel();
  const opts = useQuery({ queryKey: ["cmp-club-opts", club.id], queryFn: () => api.comparison.clubsOptions(club.id) });
  const [pick, setPick] = useState({ test: "", variable: "" });
  const [z, setZ] = useState(false);
  const [submitted, setSubmitted] = useState<CompareClubsInput | null>(null);
  const { test, variable, normed } = resolvePick(opts.data?.tests, pick.test, pick.variable);
  const params: CompareClubsInput = { test, variable, z: normed && z };
  const stale = submitted != null && JSON.stringify(submitted) !== JSON.stringify(params);
  const result = useQuery({
    queryKey: ["cmp-club", club.id, submitted],
    queryFn: () => api.comparison.clubs(club.id, submitted!),
    enabled: submitted != null,
  });
  const o = opts.data;

  return (
    <div className="flex flex-col gap-5">
      <p className="text-sm text-muted">{tk("about", { n: o?.min_n ?? 10 })}</p>
      {!o ? <Skeleton className="h-32" /> : o.status === "no_consent" ? (
        <Notice icon={<Lock />}>{tk("noConsent")}</Notice>
      ) : o.status === "too_few_clubs" ? (
        <Notice icon={<Info />}>{tk("tooFew", { count: o.consenting })}</Notice>
      ) : (
        <>
          <p className="text-sm">{tk("participants", { list: o.participants.map(label).join(t("listSeparator")) })}</p>
          {o.status === "no_common_test" ? <Notice icon={<Info />}>{tk("noCommonTest")}</Notice> : (
            <>
              <TestVariablePicker label={tk("testLabel")} tests={o.tests} test={test} variable={variable}
                onChange={(te, va) => setPick({ test: te, variable: va })} />
              {normed ? (
                <label className="flex min-h-11 items-center gap-3 text-sm">
                  <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={z}
                    onChange={(e) => setZ(e.target.checked)} />
                  <span>{tk("z")}<span className="block text-xs text-muted">{tk("zHint", { n: o.min_n })}</span></span>
                </label>
              ) : null}
              <div>
                <Button type="button" disabled={!test || !variable} onClick={() => setSubmitted(params)}>{t("compare")}</Button>
              </div>
              <ResultFrame pending={submitted ? null : tk("pending")} stale={stale} loading={result.isLoading}>
                {result.data ? <ClubsResult r={result.data} /> : null}
              </ResultFrame>
            </>
          )}
        </>
      )}
    </div>
  );
}

function ClubsResult({ r }: { r: CompareClubs }) {
  const tk = useTranslations("comparison.clubs");
  const ta = useTranslations("athletes");
  const label = useClubLabel();
  const num = useNum();
  if (!r.rows.length) return <><ResultTitle test={r.test} variable={r.variable} unit={r.unit} /><p className="text-muted">{tk("empty")}</p></>;
  return (
    <>
      <ResultTitle test={r.test} variable={r.variable} unit={r.unit} />
      <p className="text-sm text-muted">{tk("ageNote")}</p>
      <Table>
        <THead>
          <tr>
            <TH>{tk("col.band")}</TH><TH>{tk("col.sex")}</TH><TH>{tk("col.club")}</TH>
            <TH className="text-end">{tk("col.n")}</TH><TH className="text-end">{tk("col.meanAge")}</TH>
            <TH className="text-end">{tk("col.mean")}</TH>
            {r.z_shown ? <TH className="text-end">{tk("col.meanZ")}</TH> : null}
            <TH className="text-end">{tk("col.p25")}</TH><TH className="text-end">{tk("col.p75")}</TH>
            <TH>{tk("col.note")}</TH>
          </tr>
        </THead>
        <TBody>
          {r.rows.map((x, i) => (
            <TR key={i} className={x.club.own ? "font-medium" : undefined}>
              <TD className="whitespace-nowrap">{x.age_band}</TD>
              <TD>{ta(`sexValue.${x.sex}`)}</TD>
              <TD className="whitespace-nowrap">{label(x.club)}</TD>
              <TD className="text-end tabular">{x.n}</TD>
              <TD className="text-end tabular">{num(x.mean_age, 1)}</TD>
              <TD className="text-end tabular">{num(x.mean)}</TD>
              {r.z_shown ? <TD className="text-end tabular">{num(x.mean_z)}</TD> : null}
              <TD className="text-end tabular">{num(x.p25)}</TD>
              <TD className="text-end tabular">{num(x.p75)}</TD>
              <TD className="text-sm text-muted">{x.insufficient ? tk("insufficient", { n: r.min_n }) : ""}</TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </>
  );
}
