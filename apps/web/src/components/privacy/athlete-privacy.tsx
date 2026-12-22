"use client";

import type { Athlete, LinkedAthlete } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Download, Merge, UserX } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { useActiveClub } from "@/components/shell/club-context";
import { useSessionUser } from "@/components/shell/session-context";
import { AthletePicker } from "@/components/team/athlete-picker";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { fullName } from "@/components/work/common";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { saveFile } from "@/lib/save-file";
import { useApiErrorToast } from "@/lib/use-api-error";
import { EraseDialog } from "./erase-dialog";

function Counts({ rows }: { rows: [string, number][] }) {
  return (
    <dl className="divide-y divide-border rounded-lg border border-border text-sm">
      {rows.map(([k, n]) => (
        <div key={k} className="flex items-baseline justify-between gap-4 px-3.5 py-2.5">
          <dt className="text-muted">{k}</dt>
          <dd className="font-medium tabular">{n}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Sporcu profilinde: KVKK talepleri, yinelenen kayıt ve kulüp değiştirme. Antrenör görmez (sunucu da reddeder). */
export function AthletePrivacyCard({ athlete: a }: { athlete: Athlete }) {
  const t = useTranslations("privacy");
  const user = useSessionUser();
  const qc = useQueryClient();
  const router = useRouter();
  const showError = useApiErrorToast();
  const [dialog, setDialog] = useState<"erase" | "merge" | "transfer" | null>(null);
  const [downloading, setDownloading] = useState(false);
  const impact = useQuery({ queryKey: ["athlete-impact", a.id], queryFn: () => api.privacy.impact(a.id), enabled: dialog === "erase", staleTime: 0 });
  const allowed = user.is_superadmin || user.memberships.some((m) => m.club.id === a.club_id && m.role === "club_admin");
  if (!allowed) return null;

  // Bu sporcunun adı pek çok sorguda durur (listeler, raporlar, karşılaştırma): hepsi tazelenir.
  // (Birleştirme önizlemesi hariç: kaynağı artık yok, 404 olurdu.)
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "athlete-merge" });

  async function download() {
    setDownloading(true);
    try {
      saveFile(await api.privacy.personalData(a.id));
    } catch (e) {
      showError(e);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("cardTitle")}</CardTitle>
        <CardDescription>{t("cardHint")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {a.anonymized_at ? <Notice tone="info">{t("anonymizedNotice")}</Notice> : null}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" loading={downloading} onClick={download}>
            {downloading ? null : <Download aria-hidden="true" />}{t("download")}
          </Button>
          {a.anonymized_at ? null : (
            <>
              <Button variant="secondary" onClick={() => setDialog("merge")}><Merge aria-hidden="true" />{t("merge")}</Button>
              {user.is_superadmin ? (
                <Button variant="secondary" onClick={() => setDialog("transfer")}><Building2 aria-hidden="true" />{t("transfer")}</Button>
              ) : null}
              <Button variant="danger" onClick={() => setDialog("erase")}><UserX aria-hidden="true" />{t("erase")}</Button>
            </>
          )}
        </div>
      </CardContent>

      <EraseDialog
        open={dialog === "erase"}
        title={t("eraseTitle")}
        confirmText={fullName(a)}
        confirmLabel={t("erase")}
        onClose={() => setDialog(null)}
        onConfirm={async (typed) => {
          const r = await api.privacy.anonymize(a.id, typed);
          toast.success(t("eraseDone"));
          if (r.ambiguous_studies) toast.warning(t("ambiguous"), { duration: 15_000 });
          qc.setQueryData(["athlete", a.id], r.athlete);
          void refresh();
        }}
      >
        <p>{t("eraseRemoves")}</p>
        <p>{t("eraseKeeps")}</p>
        {impact.data ? (
          <Counts rows={[
            [t("cResults"), impact.data.results + impact.data.deleted_results],
            [t("cSurveys"), impact.data.surveys],
            [t("cGuardians"), impact.data.guardians],
          ]} />
        ) : impact.isLoading ? <Skeleton className="h-28" /> : null}
      </EraseDialog>
      {dialog === "merge" ? <MergeDialog athlete={a} onClose={() => setDialog(null)} onDone={refresh} /> : null}
      {dialog === "transfer" ? (
        <TransferDialog athlete={a} onClose={() => setDialog(null)} onDone={() => { void refresh(); router.push("/athletes"); }} />
      ) : null}
    </Card>
  );
}

function MergeDialog({ athlete: a, onClose, onDone }: { athlete: Athlete; onClose: () => void; onDone: () => void }) {
  const t = useTranslations();
  const [picked, setPicked] = useState<LinkedAthlete[]>([]);
  const [samePerson, setSamePerson] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const source = picked[0];
  const preview = useQuery({
    queryKey: ["athlete-merge", a.id, source?.id],
    queryFn: () => api.privacy.mergePreview(a.id, source!.id),
    enabled: !!source,
    staleTime: 0,
    retry: false,
  });
  const p = preview.data;
  const blocked = !p || p.sex_conflict || p.open_drafts > 0 || (p.birth_date_conflict && !samePerson);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.privacy.merge(a.id, source!.id, samePerson);
      toast.success(t("privacy.mergeDone"));
      if (r.ambiguous_studies) toast.warning(t("privacy.ambiguous"), { duration: 15_000 });
      onClose();
      onDone();
    } catch (e) {
      setError(t(`errors.${errorKey(e)}`));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <DialogContent title={t("privacy.mergeTitle")} description={t("privacy.mergeBody", { name: fullName(a) })} closeLabel={t("common.close")}>
        <div className="flex flex-col gap-5">
          <AthletePicker
            clubId={a.club_id}
            value={picked}
            onChange={(v) => { setPicked(v); setSamePerson(false); setError(null); }}
            legend={t("privacy.mergeSource")}
            single
            excludeId={a.id}
          />
          {source && preview.isLoading ? <Skeleton className="h-28" /> : null}
          {preview.isError ? <Notice tone="danger">{t(`errors.${errorKey(preview.error)}`)}</Notice> : null}
          {p ? (
            <>
              <Counts rows={[
                [t("privacy.cResults"), p.results],
                [t("privacy.cDuplicates"), p.duplicates],
                [t("privacy.cRecalculated"), p.recalculated],
                [t("privacy.cFilled"), p.filled_fields.length],
              ]} />
              {p.sex_conflict ? <Notice tone="danger">{t("errors.privacy_merge_sex_conflict")}</Notice> : null}
              {p.open_drafts ? <Notice tone="danger">{t("errors.privacy_in_open_draft")}</Notice> : null}
              {p.birth_date_conflict && !p.sex_conflict ? (
                <label className="flex min-h-11 items-start gap-3 text-sm">
                  <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-[var(--pf-primary)]" checked={samePerson} onChange={(e) => setSamePerson(e.target.checked)} />
                  <span>{t("privacy.mergeBirth", { name: fullName(a) })}</span>
                </label>
              ) : null}
              <Notice tone="warning">{t("privacy.irreversible")}</Notice>
            </>
          ) : null}
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("common.cancel")}</Button>
            <Button variant="danger" loading={busy} disabled={blocked} onClick={submit}>{t("privacy.merge")}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function TransferDialog({ athlete: a, onClose, onDone }: { athlete: Athlete; onClose: () => void; onDone: () => void }) {
  const t = useTranslations();
  const { clubs } = useActiveClub();
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.privacy.transfer(a.id, target);
      toast.success(t("privacy.transferDone"));
      onClose();
      onDone();
    } catch (e) {
      setError(t(`errors.${errorKey(e)}`));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <DialogContent title={t("privacy.transferTitle")} description={t("privacy.transferBody", { name: fullName(a) })} closeLabel={t("common.close")}>
        <div className="flex flex-col gap-5">
          <Field label={t("privacy.transferTarget")} required>
            <Select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">{t("privacy.choose")}</option>
              {clubs.filter((c) => c.id !== a.club_id).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("common.cancel")}</Button>
            <Button loading={busy} disabled={!target} onClick={submit}>{t("privacy.transfer")}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
