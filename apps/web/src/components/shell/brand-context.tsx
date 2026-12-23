"use client";

import type { Brand } from "@performetre/api-client";
import { createContext, useContext, type ReactNode } from "react";

const BrandContext = createContext<Brand>({ org_name: "", accent: "petrol", logo_version: null });

export function BrandProvider({ brand, children }: { brand: Brand; children: ReactNode }) {
  return <BrandContext.Provider value={brand}>{children}</BrandContext.Provider>;
}

export const useBrand = () => useContext(BrandContext);
