// Değişken adları kimliktir (Türkçe kalır); ekrana katalog çevirisiyle yazılır.
export const SWFT_PERIODS = [1, 2, 3].map((n) => `Periyot ${n} Atış Sayısı`);
export const SWFT_HR0 = "HR0 (bpm)";
export const SWFT_HR1 = "HR1-dk (bpm)";
export const SWFT_DUMMY = "Manken Ağırlığı (kg)";

/** Marković protokolü (katalogdaki protokol tablosu): < 75 kg → 22, 75–89,99 → 27, ≥ 90 → 32 kg. */
export function dummyWeight(kg: number): number {
  return kg < 75 ? 22 : kg < 90 ? 27 : 32;
}

export type SwftPhase = { kind: "work" | "rest" | "recovery"; n: number; seconds: number };
const PHASES: SwftPhase[] = [
  { kind: "work", n: 1, seconds: 30 }, { kind: "rest", n: 1, seconds: 20 },
  { kind: "work", n: 2, seconds: 30 }, { kind: "rest", n: 2, seconds: 20 },
  { kind: "work", n: 3, seconds: 30 }, { kind: "recovery", n: 3, seconds: 60 },
];

/** Geçen süreye göre evre ve kalan saniye; bittiyse null. */
export function phaseAt(elapsed: number): { phase: SwftPhase; left: number } | null {
  let t = elapsed;
  for (const phase of PHASES) {
    if (t < phase.seconds) return { phase, left: Math.ceil(phase.seconds - t) };
    t -= phase.seconds;
  }
  return null;
}
