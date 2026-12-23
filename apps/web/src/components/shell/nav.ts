import {
  BookCopy,
  BarChart3,
  Building2,
  FilePen,
  FileText,
  GitCompareArrows,
  Languages,
  LayoutDashboard,
  Library,
  ScrollText,
  ServerCog,
  ShieldCheck,
  Timer,
  UserCog,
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
  /** Yalnız antrenör, kulüp yöneticisi ve sistem yöneticisi (veli bu ekranları görmez). */
  staff?: boolean;
  /** Yalnız kulüp yöneticisi ve sistem yöneticisi. */
  clubAdmin?: boolean;
};

export const workNav: NavItem[] = [
  { href: "/", key: "dashboard", icon: LayoutDashboard },
  { href: "/athletes", key: "athletes", icon: UsersRound, staff: true },
  { href: "/sessions", key: "sessions", icon: Timer, staff: true },
  { href: "/catalog", key: "catalog", icon: Library },
  { href: "/corrections", key: "corrections", icon: FilePen, staff: true },
  { href: "/results", key: "results", icon: BarChart3, staff: true },
  { href: "/comparison", key: "comparison", icon: GitCompareArrows, staff: true },
  { href: "/reports", key: "reports", icon: FileText },
  { href: "/team", key: "team", icon: UserCog, clubAdmin: true },
  { href: "/privacy", key: "privacy", icon: ShieldCheck, clubAdmin: true },
];

export const adminNav: NavItem[] = [
  { href: "/admin/users", key: "users", icon: Users },
  { href: "/admin/clubs", key: "clubs", icon: Building2 },
  { href: "/admin/catalog", key: "catalogAdmin", icon: BookCopy },
  { href: "/admin/texts", key: "textsAdmin", icon: Languages },
  { href: "/admin/system", key: "system", icon: ServerCog },
  { href: "/admin/audit", key: "audit", icon: ScrollText },
];

export const comingSoonModules: Record<string, NavItem> = Object.fromEntries(
  workNav.filter((n) => n.phase).map((n) => [n.href.slice(1), n]),
);

