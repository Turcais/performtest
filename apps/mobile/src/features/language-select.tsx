import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { Select } from "@/ui/layout";

export function LanguageSelect({ label, value, onChange }: { label: string; value: Locale; onChange: (l: Locale) => void }) {
  return <Select label={label} value={value} onChange={(v) => onChange(v as Locale)} options={locales.map((l) => ({ value: l, label: localeInfo[l].nativeName }))} />;
}
