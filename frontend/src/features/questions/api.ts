import type { AppLocale } from "@/i18n/config";

/** POST /api/questions/ask (backend/app/services/questions.py). */
export type QuestionRoute = "answer" | "safety" | "help_now" | "own_health" | "worry" | "not_sure";

export type CuratedAnswer = {
  key: string;
  version: number;
  topic: string;
  title: string;
  text: string;
  follow_up: string;
  try_together: string;
};

export type AskResult = {
  route: QuestionRoute;
  language: AppLocale;
  review_status: string;
  answer: CuratedAnswer | null;
  script: { text: string; for_adult: string } | null;
  topics_enabled: boolean;
  topic_noted: boolean;
};

export type QuestionTopic = {
  topic: string;
  notes: number;
  days: number;
  last_asked_on: string;
  status: "tentative" | "emerging";
  in_profile: boolean;
};

export type TopicsResponse = {
  enabled: boolean;
  enabled_at: string | null;
  enabled_by_role: string | null;
  topics: QuestionTopic[];
};

export const topicsUrl = (childId: string) => `/api/children/${encodeURIComponent(childId)}/question-topics`;
