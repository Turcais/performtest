import { ApiError, type LoginResult, type Me } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, hasToken, onSessionExpired, setToken } from "./api";
import { clearDrafts, setDraftOwner, syncDrafts } from "./drafts";
import { CACHE_KEY, queryClient } from "./query";
import { kv } from "./storage";

export type WorkClub = { id: string; name: string; role: "club_admin" | "coach" | "superadmin" };

type Ctx = {
  user: Me | null;
  /** Oturum var ama kullanıcı bilgisi henüz okunamadı (ilk açılış, bağlantı yok). */
  unreachable: boolean;
  loading: boolean;
  expired: boolean;
  signIn: (r: LoginResult) => void;
  signOut: () => Promise<void>;
  reload: () => Promise<unknown>;
  clubs: WorkClub[];
  club: WorkClub | null;
  setClubId: (id: string) => void;
};

const SessionContext = createContext<Ctx | null>(null);
const CLUB_KEY = "pf.activeClub";
const OWNER_KEY = "pf.lastUser";

/** Önbellek kişiye aittir: başka kullanıcı girerse öncekinin sporcu listesi görünmez. */
function claimCache(userId: string) {
  if (kv.get(OWNER_KEY) !== userId) {
    queryClient.clear();
    kv.remove(CACHE_KEY);
    kv.remove(CLUB_KEY);
    kv.set(OWNER_KEY, userId);
  }
  setDraftOwner(userId);
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [signedIn, setSignedIn] = useState(hasToken);
  const [expired, setExpired] = useState(false);
  const [chosen, setChosen] = useState<string | null>(() => kv.get(CLUB_KEY));

  const me = useQuery({ queryKey: ["me"], queryFn: api.auth.me, enabled: signedIn, staleTime: 5 * 60_000, networkMode: "always", retry: 1 });
  const user = signedIn ? (me.data ?? null) : null;
  // Taslak deposu, ekranlar çizilmeden önce doğru kullanıcıya bağlanmalı.
  if (user) setDraftOwner(user.id);

  useEffect(() => {
    onSessionExpired(() => {
      // Süre doldu: gönderilmemiş taslaklar DURUR, aynı kullanıcı girince gönderilir.
      setToken(null);
      setSignedIn(false);
      setExpired(true);
    });
    return () => onSessionExpired(null);
  }, []);

  const signIn = useCallback((r: LoginResult) => {
    if (!r.token) throw new ApiError(500, "common.internal", "token yok");
    claimCache(r.user.id);
    setToken(r.token);
    queryClient.setQueryData(["me"], r.user);
    setExpired(false);
    setChosen(kv.get(CLUB_KEY));
    setSignedIn(true);
    void syncDrafts();
  }, []);

  const signOut = useCallback(async () => {
    // Önce sunucudaki oturum kapanır; bağlantı yoksa telefondaki veri yine de silinir.
    await Promise.race([api.auth.logout().catch(() => undefined), new Promise((r) => setTimeout(r, 4_000))]);
    clearDrafts();
    setToken(null);
    setDraftOwner(null);
    setSignedIn(false);
    setExpired(false);
    queryClient.clear();
    for (const k of [CACHE_KEY, CLUB_KEY, OWNER_KEY]) kv.remove(k);
  }, []);

  const staff = useMemo<WorkClub[]>(
    () => (user?.memberships ?? []).filter((m) => m.role !== "parent").map((m) => ({ id: m.club.id, name: m.club.name, role: m.role as WorkClub["role"] })),
    [user],
  );
  const superadmin = !!user?.is_superadmin && !user.mfa_setup_required;
  const all = useQuery({ queryKey: ["admin-clubs"], queryFn: () => api.admin.clubs(false), enabled: superadmin });
  const clubs = useMemo<WorkClub[]>(() => {
    if (!superadmin) return staff;
    const own = new Set(staff.map((c) => c.id));
    return [...staff, ...(all.data ?? []).filter((c) => !own.has(c.id)).map((c) => ({ id: c.id, name: c.name, role: "superadmin" as const }))];
  }, [all.data, staff, superadmin]);
  const setClubId = useCallback((id: string) => {
    kv.set(CLUB_KEY, id);
    setChosen(id);
  }, []);
  const club = clubs.find((c) => c.id === chosen) ?? clubs[0] ?? null;

  const value: Ctx = {
    user, expired, signIn, signOut, clubs, club, setClubId,
    loading: signedIn && !me.data && !me.isError,
    unreachable: signedIn && !me.data && me.isError,
    reload: me.refetch,
  };
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Ctx {
  const c = useContext(SessionContext);
  if (!c) throw new Error("SessionProvider yok");
  return c;
}
/** Oturum açılmış ekranlarda: kullanıcı kesin vardır. */
export function useUser(): Me {
  const { user } = useSession();
  if (!user) throw new Error("oturum yok");
  return user;
}
