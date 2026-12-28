import { ApiError, type Athlete, type AthleteInput, type PlausibilityWarning } from "@performetre/api-client";
import { ageOf, parseNumber } from "@performetre/field";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import { useState } from "react";
import { View } from "react-native";
import { useTranslations } from "use-intl";
import { useOptionLabel, useWarningText } from "@/features/text";
import { api } from "@/lib/api";
import { useRoster } from "@/lib/data";
import { queryClient } from "@/lib/query";
import { useSession } from "@/lib/session";
import { Banner, Button, Chip, Field, Input, Loading, T } from "@/ui/base";
import { DateField } from "@/ui/date-field";
import { Screen, Select, useErrorToast, useToast } from "@/ui/layout";

type FieldError = { field: string; code: string; limit?: number | null };
type Warn = { kind: string; [k: string]: unknown };

export default function EditScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { club } = useSession();
  const t = useTranslations("athletes");
  const roster = useRoster(club?.id);
  const athlete = id ? roster.byId[id] : null;
  if (!club || (id && !athlete)) return <Loading />;
  return <><Stack.Screen options={{ title: id ? t("editTitle") : t("newTitle") }} /><Form clubId={club.id} athlete={athlete ?? null} /></>;
}

function Form({ clubId, athlete: a }: { clubId: string; athlete: Athlete | null }) {
  const t = useTranslations();
  const router = useRouter();
  const toast = useToast();
  const onError = useErrorToast();
  const warningText = useWarningText();
  const { options, label } = useOptionLabel();
  const [form, setForm] = useState({
    first_name: a?.first_name ?? "", last_name: a?.last_name ?? "", sex: a?.sex ?? "", birth_date: a?.birth_date ?? "",
    age: a?.profile_age != null && !a.birth_date ? String(a.profile_age) : "", height_cm: a?.height_cm != null ? String(a.height_cm) : "", weight_kg: a?.weight_kg != null ? String(a.weight_kg) : "",
    sport: a?.sport ?? "", level: a?.level ?? "", group_name: a?.group_name ?? "", weekly_training: a?.weekly_training || "Bilinmiyor",
  });
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [warnings, setWarnings] = useState<Warn[]>([]);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (v: string) => {
    setForm((f) => ({ ...f, [k]: v }));
    setWarnings([]);
  };
  const err = (field: string) => {
    const e = errors.find((x) => x.field === field);
    return e ? t(`athletes.fieldErrors.${e.code as "required"}`, { limit: e.limit ?? 0 }) : undefined;
  };
  const fromBirth = form.birth_date ? ageOf({ birth_date: form.birth_date }) : null;
  const warn = (w: Warn): string => {
    if (w.kind === "age_birth_mismatch") return t("athletes.warnings.ageBirth", { age: Number(w.age), fromBirth: Number(w.age_from_birth) });
    if (w.kind === "height_equals_weight") return t("athletes.warnings.heightWeight", { value: Number(w.value) });
    if (w.kind === "duplicate_name") return t("athletes.warnings.duplicate", { count: Number(w.count ?? 1) });
    return w.kind.startsWith("profile_") ? warningText({ ...(w as unknown as PlausibilityWarning), kind: w.kind.slice(8) as PlausibilityWarning["kind"] }) : w.kind;
  };

  async function save(confirmed: boolean) {
    const nums = { age: parseNumber(form.age), height_cm: parseNumber(form.height_cm), weight_kg: parseNumber(form.weight_kg) };
    const bad = Object.entries(nums).filter(([, v]) => Number.isNaN(v)).map(([field]) => ({ field, code: "not_a_number" }));
    setErrors(bad);
    if (bad.length) return;
    const body: AthleteInput = {
      ...form, ...nums, sex: (form.sex || null) as AthleteInput["sex"], birth_date: form.birth_date || null, age: form.birth_date ? null : nums.age, confirm_warnings: confirmed,
    };
    setBusy(true);
    try {
      const saved = a ? await api.athletes.update(a.id, body) : await api.athletes.create(clubId, body);
      await queryClient.invalidateQueries({ queryKey: ["athletes", clubId] });
      toast(t(a ? "athletes.updated" : "athletes.created"));
      if (a) router.back();
      else router.replace(`/athlete/${saved.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "athletes.invalid") {
        setErrors((e.details.fields as FieldError[]) ?? []);
        toast(t("mobile.fixFields"), "danger");
      } else if (e instanceof ApiError && e.code === "athletes.confirm_warnings") setWarnings((e.details.warnings as Warn[]) ?? []);
      else onError(e);
    }
    setBusy(false);
  }

  const text = (k: "first_name" | "last_name" | "group_name", l: string, max: number, required?: boolean, hint?: string) => (
    <Field label={l} required={required} error={err(k)} hint={hint}><Input value={form[k]} onChangeText={set(k)} maxLength={max} accessibilityLabel={l} invalid={!!err(k)} autoCapitalize={k === "group_name" ? "sentences" : "words"} autoCorrect={false} /></Field>
  );
  const number = (k: "height_cm" | "weight_kg", l: string) => (
    <Field label={l} required error={err(k)}><Input value={form[k]} onChangeText={set(k)} keyboardType="decimal-pad" accessibilityLabel={l} invalid={!!err(k)} /></Field>
  );
  const pick = (k: "sport" | "level" | "weekly_training", kind: "sports" | "levels" | "training", l: string) => {
    const known = (options?.[kind] ?? []).map((o) => ({ value: o.value, label: label(kind, o.value) }));
    return (
      <Field label={l} error={err(k)}>
        <Select label={l} value={form[k]} onChange={set(k)}
          options={[...(kind === "training" ? [] : [{ value: "", label: t("common.notSpecified") }]), ...(form[k] && !known.some((o) => o.value === form[k]) ? [{ value: form[k], label: form[k] }] : []), ...known]} />
      </Field>
    );
  };

  return (
    <Screen footer={warnings.length ? (
      <><Button variant="secondary" title={t("sessions.fix")} onPress={() => setWarnings([])} style={{ flex: 1 }} /><Button title={t("athletes.confirmValues")} loading={busy} onPress={() => void save(true)} style={{ flex: 2 }} /></>
    ) : <Button size="lg" title={t("common.save")} loading={busy} onPress={() => void save(false)} style={{ flex: 1 }} />}>
      <T tone="muted">{t("athletes.formHint")}</T>
      {warnings.length ? <Banner tone="warning" icon={TriangleAlert}><T weight="semibold">{t("athletes.checkValues")}</T>{warnings.map((w, i) => <T key={i}>{warn(w)}</T>)}</Banner> : null}
      {text("first_name", t("athletes.firstName"), 100, true)}
      {text("last_name", t("athletes.lastName"), 100, true)}
      <Field label={t("athletes.sex")} required error={err("sex")}>
        <View style={{ flexDirection: "row", gap: 8 }} accessibilityRole="radiogroup">{(["female", "male"] as const).map((s) => <Chip key={s} role="radio" label={t(`athletes.sexValue.${s}`)} selected={form.sex === s} onPress={() => set("sex")(s)} />)}</View>
      </Field>
      <Field label={t("athletes.birthDate")} error={err("birth_date")} hint={fromBirth != null ? t("athletes.ageFromBirth", { age: fromBirth }) : t("athletes.birthDateHint")}>
        <DateField label={t("athletes.birthDate")} value={form.birth_date} onChange={set("birth_date")} invalid={!!err("birth_date")} />
      </Field>
      {form.birth_date ? null : <Field label={t("athletes.age")} required error={err("age")}><Input value={form.age} onChangeText={set("age")} keyboardType="number-pad" accessibilityLabel={t("athletes.age")} invalid={!!err("age")} /></Field>}
      {number("height_cm", t("athletes.height"))}
      {number("weight_kg", t("athletes.weight"))}
      {pick("sport", "sports", t("athletes.sport"))}
      {pick("level", "levels", t("athletes.level"))}
      {text("group_name", t("athletes.group"), 120, false, t("athletes.groupHint"))}
      {pick("weekly_training", "training", t("athletes.training"))}
    </Screen>
  );
}
