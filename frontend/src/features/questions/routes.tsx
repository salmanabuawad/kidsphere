import { MessageCircleQuestion } from "lucide-react";
import { routePatterns } from "@/lib/paths";
import type { AppRoute } from "@/lib/routing";
import { AskPage } from "./AskPage";

export const routes: AppRoute[] = [
  { path: routePatterns.ask, element: <AskPage />, roles: ["parent", "teacher", "admin"], nav: { labelKey: "nav.ask", icon: MessageCircleQuestion, order: 14, roles: ["parent", "teacher"] } },
];
