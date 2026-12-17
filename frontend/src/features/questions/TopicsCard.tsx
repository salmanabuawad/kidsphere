/**
 * The topics a child asks about on the Ask page (backend/app/services/questions.py). Off until a
 * parent or staff member switches it on with the family's agreement. Shows the topic, on how many
 * days it came up and whether it is "growing" (3 notes on at least 2 days); never the questions,
 * never a measure. Parents and staff can remove a topic or switch it off, which deletes every topic.
 */
import { useState } from "react";
import { Link } from "react-router";
import { MessageCircleQuestion, X } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, IconButton } from "@/components/ui";
import { useI18n } from "@/i18n/I18nProvider";
import { api } from "@/lib/api";
import { useFormat } from "@/lib/format";
import { useOptions } from "@/lib/options";
import { paths } from "@/lib/paths";
import { useAction } from "@/lib/useAction";
import { useFetch } from "@/lib/useFetch";
import { topicsUrl, type TopicsResponse } from "./api";

export function TopicsCard({ childId, childName }: { childId: string; childName: string }) {
  const { t } = useI18n();
  const { formatDate } = useFormat();
  const { optionLabel } = useOptions();
  const { pending, run } = useAction();
  const { data, setData } = useFetch<TopicsResponse>(topicsUrl(childId));
  const [confirmOff, setConfirmOff] = useState(false);

  async function send(method: "PUT" | "DELETE", url: string, body?: unknown) {
    const r = await run(() => api<TopicsResponse>(url, { method, body }));
    if (r.ok) setData(r.data);
    setConfirmOff(false);
  }

  if (!data) return null;
  return (
    <Card data-testid="question-topics">
      <CardHeader icon={<MessageCircleQuestion />} title={t("questions.topics.title", { name: childName })} description={t("questions.topics.about")} />
      <CardBody className="space-y-3">
        {!data.enabled ? (
          <>
            <p className="text-sm text-ink-muted">{t("questions.topics.off")}</p>
            <Button variant="outline" onClick={() => void send("PUT", `${topicsUrl(childId)}/consent`, { enabled: true })} loading={pending}>
              {t("questions.topics.switchOn")}
            </Button>
          </>
        ) : (
          <>
            {data.topics.length === 0 ? (
              <p className="text-sm text-ink-muted">
                {t("questions.topics.none")} <Link to={paths.ask()} className="font-medium text-ink underline underline-offset-2">{t("questions.topics.goAsk")}</Link>
              </p>
            ) : (
              <ul className="space-y-2">
                {data.topics.map((tp) => (
                  <li key={tp.topic} className="flex items-center gap-3 rounded-md border border-line p-2">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium text-ink">
                        {optionLabel("interests", tp.topic)}{" "}
                        {tp.status === "emerging" && <Badge tone="interest">{t("questions.topics.emerging")}</Badge>}{" "}
                        {tp.in_profile && <Badge tone="neutral">{t("questions.topics.inProfile")}</Badge>}
                      </p>
                      <p className="text-sm text-ink-muted">
                        {t("questions.topics.days", { count: tp.days })} · {t("questions.topics.last", { date: formatDate(tp.last_asked_on) })}
                      </p>
                    </div>
                    <IconButton
                      label={t("questions.topics.remove", { topic: optionLabel("interests", tp.topic) })}
                      onClick={() => void send("DELETE", `${topicsUrl(childId)}/${encodeURIComponent(tp.topic)}`)}
                      disabled={pending}
                    >
                      <X aria-hidden />
                    </IconButton>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-caption text-ink-muted">{t("questions.topics.rule")}</p>
            {confirmOff ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm text-ink">{t("questions.topics.confirmOff")}</span>
                <Button variant="danger" size="sm" onClick={() => void send("PUT", `${topicsUrl(childId)}/consent`, { enabled: false })} loading={pending}>
                  {t("questions.topics.switchOff")}
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setConfirmOff(false)}>
                  {t("questions.topics.keep")}
                </Button>
              </div>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => setConfirmOff(true)}>
                {t("questions.topics.switchOff")}
              </Button>
            )}
          </>
        )}
      </CardBody>
    </Card>
  );
}
