"use client";

import { useQuery } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { Select } from "@/components/ui/input";
import { api } from "@/lib/api-browser";
import { useSessionUser } from "./session-context";

/**
 * Etkin kulüp (eski Ölçüt'teki "Çalışma alanı"). Sporcu, oturum ve kayıt düzelt ekranları yalnız bu kulübün
 * verisini gösterir. Seçenekler: kullanıcının antrenör / kulüp yöneticisi olduğu kulüpler; sistem yöneticisi
 * için bütün etkin kulüpler. Seçim tarayıcıda hatırlanır (yalnız kulüp kimliği; kişisel veri yok).
 */
export type WorkClub = { id: string; name: string; role: "club_admin" | "coach" | "superadmin" };

type Ctx = { club: WorkClub | null; clubs: WorkClub[]; loading: boolean; setClubId: (id: string) => void };

const ClubContext = createContext<Ctx | null>(null);
const STORAGE_KEY = "pf.activeClub";

export function ClubProvider({ children }: { children: ReactNode }) {
  const user = useSessionUser();
  const staff = useMemo<WorkClub[]>(
    () =>
      user.memberships
        .filter((m) => m.role === "club_admin" || m.role === "coach")
        .map((m) => ({ id: m.club.id, name: m.club.name, role: m.role as WorkClub["role"] })),
    [user.memberships],
  );
  const admin = useQuery({
    queryKey: ["admin", "clubs", false],
    queryFn: () => api.admin.clubs(false),
    enabled: user.is_superadmin,
    staleTime: 60_000,
  });
  const clubs = useMemo<WorkClub[]>(() => {
    if (!user.is_superadmin) return staff;
    const own = new Set(staff.map((c) => c.id));
    return [...staff, ...(admin.data ?? []).filter((c) => !own.has(c.id)).map((c) => ({ id: c.id, name: c.name, role: "superadmin" as const }))];
  }, [admin.data, staff, user.is_superadmin]);

  const [chosen, setChosen] = useState<string | null>(null);
  useEffect(() => {
    setChosen(window.localStorage.getItem(STORAGE_KEY));
  }, []);
  const setClubId = useCallback((id: string) => {
    window.localStorage.setItem(STORAGE_KEY, id);
    setChosen(id);
  }, []);

  const club = clubs.find((c) => c.id === chosen) ?? clubs[0] ?? null;
  const value = useMemo(
    () => ({ club, clubs, loading: user.is_superadmin && admin.isLoading, setClubId }),
    [admin.isLoading, club, clubs, setClubId, user.is_superadmin],
  );
  return <ClubContext.Provider value={value}>{children}</ClubContext.Provider>;
}

export function useActiveClub(): Ctx {
  const ctx = useContext(ClubContext);
  if (!ctx) throw new Error("useActiveClub must be used inside ClubProvider");
  return ctx;
}

/** Üst çubuktaki seçici: birden çok kulüp varsa görünür. */
export function ClubSwitcher() {
  const t = useTranslations("workspace");
  const { club, clubs, setClubId } = useActiveClub();
  if (clubs.length < 2 || !club) return null;
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm text-muted">
      <Building2 className="size-4 shrink-0" aria-hidden="true" />
      <span className="sr-only">{t("label")}</span>
      <Select dir="auto" value={club.id} onChange={(e) => setClubId(e.target.value)} className="w-44 sm:w-56" aria-label={t("label")}>
        {clubs.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </Select>
    </label>
  );
}
