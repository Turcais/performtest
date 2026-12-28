import { accents, chart, colors, normBands, testVisual, type AccentName, type SemanticColors } from "@performetre/tokens";
import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { useColorScheme } from "react-native";
import { api } from "./api";
import { kv } from "./storage";

export type ThemeChoice = "light" | "dark" | "system";
type Theme = {
  c: SemanticColors;
  scheme: "light" | "dark";
  chart: readonly string[];
  norm: { below: string; within: string; above: string };
  visual: Record<string, string>;
  brandName: string;
  choice: ThemeChoice;
  setChoice: (t: ThemeChoice) => void;
};
const ThemeContext = createContext<Theme | null>(null);
const KEY = "pf.theme";

export function ThemeProvider({ children }: { children: ReactNode }) {
  const system = useColorScheme();
  // Varsayılan açık tema: güneş altında okunurluk (çalışma kuralı).
  const [choice, set] = useState<ThemeChoice>(() => {
    const v = kv.get(KEY);
    return v === "dark" || v === "system" ? v : "light";
  });
  const setChoice = useCallback((t: ThemeChoice) => {
    kv.set(KEY, t);
    set(t);
  }, []);
  const brand = useQuery({ queryKey: ["brand"], queryFn: api.brand, staleTime: 60 * 60_000 }).data;
  const scheme = choice === "system" ? (system === "dark" ? "dark" : "light") : choice;
  const accent = (brand?.accent ?? "petrol") as AccentName;
  const value = useMemo<Theme>(() => ({
    c: { ...colors[scheme], ...(accents[accent] ?? accents.petrol)[scheme] },
    scheme, chart: chart[scheme], norm: normBands[scheme], visual: testVisual[scheme],
    brandName: brand?.org_name || "Performetre", choice, setChoice,
  }), [accent, brand?.org_name, choice, scheme, setChoice]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): Theme {
  const t = useContext(ThemeContext);
  if (!t) throw new Error("ThemeProvider yok");
  return t;
}
