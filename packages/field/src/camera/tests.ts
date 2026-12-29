/**
 * Kamerayla ölçülebilen testler ve değişkenler. Her satır tek başına geçerli JSON'dur: API testi (`tests/test_camera.py`)
 * adları katalogla karşılaştırır. Türkçe adlar kimliktir.
 *
 * jump   : uçuş süresinden dikey sıçrama yüksekliği (sıçrama matı / temas süresi yöntemiyle aynı ilke).
 *          Uzanma farkı (Sargent), su içi ve düşerek sıçrama (DJ) yöntem farkı nedeniyle listede YOKTUR.
 * pushup, situp, pullup : tekrar sayımı. Son alan süreli testte saniye, süresiz testte null.
 */
export type CameraMode = "jump" | "pushup" | "situp" | "pullup";
type Row = readonly [test: string, variable: string, mode: CameraMode, seconds: number | null];

const ROWS: readonly Row[] = [
  ["Dikey Sıçrama (TSYT, kollar serbest)", "Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama (TSYT, kollar serbest)", "Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama (CMJ)", "Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama (CMJ)", "Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama (CMJ)", "Deneme 3 (cm)", "jump", null],
  ["CMJ (Badminton)", "CMJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama ve CMJ (Halter)", "CMJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama ve CMJ (Halter)", "SJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama (Hentbol)", "CMJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama (Hentbol)", "SJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "CMJ Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "CMJ Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "CMJ Deneme 3 (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "SJ Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "SJ Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama - Basketbol (CMJ + SJ)", "SJ Deneme 3 (cm)", "jump", null],
  ["Dikey Sıçrama - Voleybol (CMJ + SJ + DJ)", "CMJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama - Voleybol (CMJ + SJ + DJ)", "SJ En İyi (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "CMJ Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "CMJ Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "CMJ Deneme 3 (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "SJ Deneme 1 (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "SJ Deneme 2 (cm)", "jump", null],
  ["Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "SJ Deneme 3 (cm)", "jump", null],
  ["Push-Up (Şınav) Testi", "Tekrar Sayısı", "pushup", null],
  ["Push-Up Testi", "Tekrar Sayısı", "pushup", null],
  ["Şınav (Push-Up) — Maksimum Tekrar (Genel)", "Şınav (tekrar)", "pushup", null],
  ["Diz Üstü Şınav — 30 sn (BOT-2)", "Diz Üstü Şınav Tekrarı (30 sn)", "pushup", 30],
  ["Mekik (Sit-Up) Testi - 30sn", "Tekrar Sayısı (30sn)", "situp", 30],
  ["Mekik (Sit-Up) 1 Dakika (CNPFM)", "Tekrar Sayısı (1 dk)", "situp", 60],
  ["Mekik (Sit-Up) — 1 Dakika (Genel)", "Mekik (tekrar)", "situp", 60],
  ["Barfiks (Pull-Up) — Maksimum Tekrar (Genel)", "Barfiks (tekrar)", "pullup", null],
];

/** Ölçüm mantığının sürümü; kayda yazılır. Eşik ya da hesap değişince artırılır. */
export const CAMERA_VERSION = "1";

export type CameraSpec = { mode: CameraMode; seconds: number | null };

export function cameraSpec(test: string, variable: string): CameraSpec | null {
  const r = ROWS.find((x) => x[0] === test && x[1] === variable);
  return r ? { mode: r[2], seconds: r[3] } : null;
}

/** Bu testte kamerayla ölçülebilen değişkenler (verilen sırayla). */
export const cameraVariables = (test: string, variables: string[]) => variables.filter((v) => cameraSpec(test, v));

/** Ölçüm sayfasının verdiği sonuç; `method` değerle birlikte taslağa yazılır. */
export type CameraMethod = { by: "camera"; version: string; fps: number | null; error: number | null; adjusted: boolean };
export type CameraResult = { value: number; method: CameraMethod };

/** Uygulama içi sayfadan (WebView) gelen iletiyi denetler; beklenmeyen biçimde null. */
export function parseCameraResult(raw: string, mode: CameraMode): CameraResult | null {
  let d: { type?: unknown; value?: unknown; method?: Record<string, unknown> };
  try {
    d = JSON.parse(raw);
  } catch {
    return null;
  }
  const m = d?.method;
  const num = (v: unknown, max: number) => typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= max;
  if (d?.type !== "camera-result" || !num(d.value, mode === "jump" ? 150 : 999) || (mode !== "jump" && !Number.isInteger(d.value))) return null;
  if (!m || m.by !== "camera" || typeof m.version !== "string" || m.version.length > 12) return null;
  return {
    value: d.value as number,
    method: { by: "camera", version: m.version, fps: num(m.fps, 2000) ? (m.fps as number) : null, error: num(m.error, 100) ? (m.error as number) : null, adjusted: m.adjusted === true },
  };
}
