"use client";

import type { Club, ClubRole, MembershipInput } from "@performetre/api-client";
import { Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";

const ROLES: ClubRole[] = ["club_admin", "coach", "parent"];

export function MembershipsEditor({
  clubs,
  value,
  onChange,
}: {
  clubs: Club[];
  value: MembershipInput[];
  onChange: (v: MembershipInput[]) => void;
}) {
  const t = useTranslations();
  const used = new Set(value.map((m) => m.club_id));
  const free = clubs.filter((c) => !used.has(c.id));

  if (!clubs.length) return <p className="rounded-lg bg-sunken px-3.5 py-3 text-sm text-muted">{t("users.noClubs")}</p>;

  return (
    <div className="flex flex-col gap-2">
      {value.map((m, i) => (
        <div key={m.club_id} className="flex items-center gap-2">
          <Select
            aria-label={t("users.club")}
            value={m.club_id}
            onChange={(e) => onChange(value.map((x, j) => (j === i ? { ...x, club_id: e.target.value } : x)))}
            className="min-w-0 flex-[3]"
          >
            {clubs.filter((c) => c.id === m.club_id || !used.has(c.id)).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </Select>
          <Select
            aria-label={t("users.role")}
            value={m.role}
            onChange={(e) => onChange(value.map((x, j) => (j === i ? { ...x, role: e.target.value as ClubRole } : x)))}
            className="min-w-0 flex-[2]"
          >
            {ROLES.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
          </Select>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("users.removeMembership")}
            onClick={() => onChange(value.filter((_, j) => j !== i))}
          >
            <Trash2 aria-hidden="true" />
          </Button>
        </div>
      ))}
      {free.length ? (
        <Button
          variant="secondary"
          size="sm"
          className="self-start"
          onClick={() => onChange([...value, { club_id: free[0]!.id, role: "coach" }])}
        >
          <Plus aria-hidden="true" />
          {t("users.addMembership")}
        </Button>
      ) : null}
    </div>
  );
}
