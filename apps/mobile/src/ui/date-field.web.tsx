import { Input } from "./base";

/** Yalnız geliştirme önizlemesi. */
export function DateField({ label, value, onChange, invalid }: { label: string; value: string; onChange: (iso: string) => void; invalid?: boolean }) {
  return <Input value={value} onChangeText={onChange} placeholder="2026-01-31" invalid={invalid} accessibilityLabel={label} ltr />;
}
