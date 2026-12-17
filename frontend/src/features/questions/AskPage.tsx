/**
 * /ask: a child's own question ("Why do leaves fall?"), typed by the adult who is with the child,
 * answered from KidSphere's curated short answers (backend/app/services/questions.py). Questions
 * about the child's own health, a worry, a need for help now or someone hurting the child get a
 * fixed sentence for the child and a note for the adult instead of an answer. No AI, no recording:
 * the adult types. The question is not saved; with the family's agreement and the tick, the topic
 * of a curated answer is noted for the chosen child.
 */
import { useState } from "react";
import { MessageCircleQuestion, Square, Volume2 } from "lucide-react";
import { Alert, Button, Card, CardBody, Checkbox, Field, PageHeader, Select, Textarea } from "@/components/ui";
import { useNarration } from "@/features/player/useNarration";
import { contentDir } from "@/features/player/content-locale";
import { LOCALES, type AppLocale } from "@/i18n/config";
import { useI18n } from "@/i18n/I18nProvider";
import { api } from "@/lib/api";
import { useOptions } from "@/lib/options";
import { useAction } from "@/lib/useAction";
import { useFetch } from "@/lib/useFetch";
import { topicsUrl, type AskResult, type TopicsResponse } from "./api";

type ChildRow = { id: string; name: string; preferred_name?: string | null };

function childrenOf(data: unknown): ChildRow[] {
  const raw = data && typeof data === "object" ? (data as { children?: unknown }).children : null;
  return Array.isArray(raw) ? (raw as ChildRow[]).filter((c) => c && typeof c.id === "string") : [];
}

export function AskPage() {
  const { t, locale } = useI18n();
  const { pending, run } = useAction();
  const kids = childrenOf(useFetch<unknown>("/api/children").data);
  const [childId, setChildId] = useState("");
  const [lang, setLang] = useState<AppLocale>(locale);
  const [question, setQuestion] = useState("");
  const [note, setNote] = useState(false);
  const [result, setResult] = useState<AskResult | null>(null);
  const topics = useFetch<TopicsResponse>(childId ? topicsUrl(childId) : null);
  const kid = kids.find((k) => k.id === childId);
  const name = kid ? kid.preferred_name || kid.name : "";
  const enabled = Boolean(childId && topics.data?.enabled);

  async function ask() {
    const body = { question: question.trim(), language: lang, ...(childId ? { child_id: childId, note_topic: enabled && note } : {}) };
    const r = await run(() => api<AskResult>("/api/questions/ask", { method: "POST", body }));
    if (r.ok) setResult(r.data);
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <PageHeader icon={<MessageCircleQuestion />} title={t("questions.title")} description={t("questions.subtitle")} />
      <Card>
        <CardBody className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("questions.child")}>
              {(p) => (
                <Select {...p} value={childId} onChange={(e) => setChildId(e.target.value)}>
                  <option value="">{t("questions.noChild")}</option>
                  {kids.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.preferred_name || k.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("questions.language")}>
              {(p) => (
                <Select {...p} value={lang} onChange={(e) => setLang(e.target.value as AppLocale)}>
                  {LOCALES.map((l) => (
                    <option key={l} value={l}>
                      {t(`questions.languages.${l}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <Field label={t("questions.question")} hint={t("questions.privacy")}>
            {(p) => (
              <Textarea {...p} dir="auto" rows={2} maxLength={300} value={question} placeholder={t("questions.placeholder")} onChange={(e) => setQuestion(e.target.value)} />
            )}
          </Field>
          {childId && enabled && <Checkbox label={t("questions.noteTopic", { name })} checked={note} onChange={(e) => setNote(e.target.checked)} />}
          {childId && topics.data && !enabled && <p className="text-sm text-ink-muted">{t("questions.topicsOff", { name })}</p>}
          <Button icon={<MessageCircleQuestion aria-hidden />} onClick={() => void ask()} disabled={!question.trim()} loading={pending}>
            {t("questions.ask")}
          </Button>
        </CardBody>
      </Card>
      {result && <ResultView key={JSON.stringify(result)} result={result} />}
      <p className="text-caption text-ink-muted">{t("questions.disclaimer")}</p>
    </div>
  );
}

function ResultView({ result }: { result: AskResult }) {
  const { t } = useI18n();
  const { optionLabel } = useOptions();
  const lang = result.language;
  const dir = contentDir(lang);
  const voice = useNarration(lang);
  const a = result.answer;
  const spoken = a ? `${a.text} ${a.follow_up}` : (result.script?.text ?? "");
  const urgent = result.route === "safety" || result.route === "help_now";

  return (
    <div className="space-y-4">
      <Card data-testid="ask-answer">
        <CardBody className="space-y-4" >
          <div lang={lang} dir={dir} className="space-y-4">
            {a && <h2 className="text-2xl font-bold text-ink">{a.title}</h2>}
            <p className="text-xl leading-relaxed text-ink">{a ? a.text : result.script?.text}</p>
            {a && (
              <>
                <p className="rounded-lg bg-interest-soft p-3 text-lg text-ink">{a.follow_up}</p>
                <div className="rounded-lg bg-helps-soft p-3">
                  <p className="text-sm font-semibold text-ink">{t("questions.tryTogether")}</p>
                  <p className="mt-1 text-ink">{a.try_together}</p>
                </div>
              </>
            )}
          </div>
          {voice.supported && (
            <Button
              variant="soft"
              icon={voice.speaking ? <Square aria-hidden /> : <Volume2 aria-hidden />}
              onClick={() => (voice.speaking ? voice.stop() : voice.speak(spoken))}
            >
              {voice.speaking ? t("questions.stop") : t("questions.readAloud")}
            </Button>
          )}
          {a && result.review_status === "sample" && <p className="text-caption text-ink-muted">{t("questions.sample")}</p>}
          {a && result.topic_noted && (
            <p className="text-sm text-ink-muted" data-testid="topic-noted">
              {t("questions.topicNoted", { topic: optionLabel("interests", a.topic) })}
            </p>
          )}
        </CardBody>
      </Card>
      {result.script && (
        <Alert tone={urgent ? "warning" : "info"} title={t("questions.forAdult")}>
          <p dir="auto" data-testid="for-adult">
            {result.script.for_adult}
          </p>
        </Alert>
      )}
    </div>
  );
}
