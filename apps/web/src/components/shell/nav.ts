import {
  BarChart3,
  Building2,
  FileText,
  LayoutDashboard,
  Library,
  ScrollText,
  Timer,
  Users,
  UsersRound,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  href: string;
  key: string; // nav.* çeviri anahtarı
  icon: LucideIcon;
  /** Henüz yeni platformda olmayan modül: hangi fazda geleceği. */
  phase?: number;
};

export const workNav: NavItem[] = [
  { href: "/", key: "dashboard", icon: LayoutDashboard },
  { href: "/athletes", key: "athletes", icon: UsersRound, phase: 1 },
  { href: "/sessions", key: "sessions", icon: Timer, phase: 2 },
  { href: "/catalog", key: "catalog", icon: Library, phase: 2 },
  { href: "/results", key: "results", icon: BarChart3, phase: 3 },
  { href: "/reports", key: "reports", icon: FileText, phase: 3 },
];

export const adminNav: NavItem[] = [
  { href: "/admin/users", key: "users", icon: Users },
  { href: "/admin/clubs", key: "clubs", icon: Building2 },
  { href: "/admin/audit", key: "audit", icon: ScrollText },
];

export const comingSoonModules: Record<string, NavItem> = Object.fromEntries(
  workNav.filter((n) => n.phase).map((n) => [n.href.slice(1), n]),
);

