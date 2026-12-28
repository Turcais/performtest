import type { Athlete, CatalogTest } from "@performetre/api-client";
import type { Payload } from "@performetre/field";

export type Update = (fn: (p: Payload) => Payload) => void;
export type FieldCtx = {
  payload: Payload; update: Update; tests: Record<string, CatalogTest>; athletes: Record<string, Athlete>; measuredOn: string;
};
