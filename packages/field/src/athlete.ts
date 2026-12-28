/** Bugünkü tam yaş: doğum tarihinden; yoksa profildeki yaş. */
export function ageOf(a: { birth_date?: string | null; profile_age?: number | null }): number | null {
  if (a.birth_date) {
    const b = new Date(a.birth_date);
    const now = new Date();
    let y = now.getFullYear() - b.getFullYear();
    if (now.getMonth() < b.getMonth() || (now.getMonth() === b.getMonth() && now.getDate() < b.getDate())) y -= 1;
    return y;
  }
  return a.profile_age ?? null;
}

export function fullName(a: { first_name: string; last_name: string }): string {
  return `${a.first_name} ${a.last_name}`.trim();
}

/** Aramada büyük/küçük harf, aksan ve Türkçe ı/i farkı yok sayılır. */
export function fold(s: string): string {
  return s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
}

/** "32,5" ve "32.5" ikisi de sayı (eski formda olduğu gibi); boş → null; sayı değilse NaN. */
export function parseNumber(s: string): number | null {
  const v = s.trim().replace(/\s/g, "").replace(",", ".");
  if (!v) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : Number.NaN;
}
