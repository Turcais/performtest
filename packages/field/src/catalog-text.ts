type Labels = { labels: Record<string, string>; units: Record<string, string> };

/**
 * Katalog adlarının kullanıcının dilindeki karşılığı. Test, değişken ve raf adları Türkçe KİMLİKTİR: isteklerde,
 * anahtarlarda ve seçici değerlerinde hep Türkçe ad kalır; yalnız ekrana yazarken `name()` kullanılır.
 * Çevirisi olmayan ad (ör. yeni eklenen test) Türkçe gösterilir.
 */
export function catalogText<L extends string>(data: Labels | undefined, locale: L) {
  const name = (s: string | null | undefined) => (s == null ? "" : (data?.labels[s] ?? s));
  const unit = (s: string) => data?.units[s] ?? s;
  return {
    locale,
    name,
    unit,
    /** " s" — değerin ardına; birim yoksa boş. */
    suffix: (s: string | null | undefined) => (s ? ` ${unit(s)}` : ""),
    /** "Deneme 1 (cm)" zaten birimi taşıyorsa birim yeniden eklenmez. */
    withUnit: (variable: string, u: string) => (u && !variable.includes(`(${u})`) ? `${name(variable)} (${unit(u)})` : name(variable)),
    /** Seçenekli değişken ("Test Ekstremitesi (Sağ/Sol)"): seçeneğin adı, çevrilmiş parantezden aynı sırayla. */
    option: (variable: string, options: string[], option: string) => {
      const shown = /\(([^()]*\/[^()]*)\)/.exec(name(variable))?.[1]?.split("/");
      return shown?.length === options.length ? (shown[options.indexOf(option)] ?? option) : option;
    },
  };
}
