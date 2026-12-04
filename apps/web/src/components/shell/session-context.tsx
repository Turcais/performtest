"use client";

import type { Me } from "@performetre/api-client";
import { createContext, useContext, type ReactNode } from "react";

const SessionContext = createContext<Me | null>(null);

export function SessionProvider({ user, children }: { user: Me; children: ReactNode }) {
  return <SessionContext.Provider value={user}>{children}</SessionContext.Provider>;
}

export function useSessionUser(): Me {
  const user = useContext(SessionContext);
  if (!user) throw new Error("useSessionUser must be used inside SessionProvider");
  return user;
}
