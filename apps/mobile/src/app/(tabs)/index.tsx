import Building2 from "lucide-react-native/icons/building-2";
import { useTranslations } from "use-intl";
import { MeasureHome } from "@/features/measure-home";
import { ParentHome } from "@/features/parent-home";
import { useSession, useUser } from "@/lib/session";
import { Empty } from "@/ui/base";
import { Screen } from "@/ui/layout";

export default function Home() {
  const t = useTranslations("workspace");
  const { club } = useSession();
  const user = useUser();
  if (club) return <MeasureHome key={club.id} club={club} />;
  if (user.memberships.some((m) => m.role === "parent")) return <ParentHome />;
  return <Screen top><Empty icon={Building2} title={t("noClubTitle")} body={t("noClubBody")} /></Screen>;
}
