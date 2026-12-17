"""Ask: a child's own question ("Why do leaves fall?") answered from a curated set of short,
age-appropriate answers (``app/data/questions/answers.json``), typed by the adult who is with the
child. Never an open chat, and no AI call at all.

    POST /api/questions/ask {question, language?, child_id?, note_topic?}

Flow (every question, in this order):
1. **Routing before anything else.** Fixed keyword lists in en/ar/he (``routes``) send a question
   about someone hurting the child (``safety``), a need for help right now (``help_now``), the
   child's own body or health (``own_health``) or a worry or big feeling (``worry``) to a fixed
   script: a short sentence for the child and a note for the adult. Nothing is answered about
   health, and the child is pointed to a trusted adult. The checks run in that order, so when
   several match, the more careful route wins.
2. **Curated answer.** Otherwise the question is matched to one curated answer by its keywords
   (same matcher as the Parent Copilot). The answer, a follow-up question and a small "try
   together" activity are returned exactly as written, in the requested language.
3. **No answer.** If nothing matches, the honest ``not_sure`` script ("let's find out with a
   grown-up") is returned. Nothing is invented.

**Topics, only with the family's agreement.** When ``child_id`` is given, noting topics is switched
on for that child (``question_topic_consents``) and the adult ticks ``note_topic``, a curated
answer adds one ``question_topics`` row: the answer's topic (an ``interests`` key), the answer key
and the day, never the question. The same answer on the same day counts once. A topic shows as
``emerging`` after 3 notes on at least 2 different days within ``KEEP_DAYS``; before that it is
``tentative``. Older rows are deleted. Topics are never sent to the AI, never change the profile
and never count as observations. Switching off deletes every topic of the child.

Nothing else is stored: the audit row ``question.ask`` has the route, the answer key and version,
the language and whether a topic was noted, never the question text.
"""
import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import access
from app.audit import audit
from app.errors import AppError
from app.models import ChildProfile, QuestionTopic, QuestionTopicConsent, User
from app.services.copilot import _hits, _norm  # the Parent Copilot's keyword matcher (en/ar/he)

ANSWERS_FILE = Path(__file__).resolve().parents[1] / "data" / "questions" / "answers.json"
LANGS = ("en", "ar", "he")
MAX_QUESTION = 300
# Checked in this order: the first route that matches wins.
SCRIPT_ROUTES = ("safety", "help_now", "own_health", "worry")
KEEP_DAYS = 180
EMERGING_NOTES = 3
EMERGING_DAYS = 2


@lru_cache(maxsize=1)
def library() -> dict:
    return json.loads(ANSWERS_FILE.read_text(encoding="utf-8"))


def _t(entry: dict, lang: str) -> str:
    return entry.get(lang) or entry["en"]


def route_of(question: str) -> tuple[str, dict | None]:
    """(route, answer entry or None) for a question. Pure: no database, no AI."""
    text = _norm(question)
    data = library()
    for route in SCRIPT_ROUTES:
        if _hits(text, data["routes"][route]) > 0:
            return route, None
    best, best_score = None, 0
    for entry in data["answers"]:
        score = _hits(text, entry["keywords"])
        if score > best_score:
            best, best_score = entry, score
    return ("answer", best) if best else ("not_sure", None)


def _lang(user: User, language: str | None) -> str:
    if language in LANGS:
        return language
    return user.language if user.language in LANGS else "en"


def _consent(db: Session, child_id) -> QuestionTopicConsent | None:
    return db.get(QuestionTopicConsent, child_id)


def _note(db: Session, user: User, child_id, entry: dict) -> bool:
    """Insert one topic row for today; False when this answer was already noted today."""
    stmt = insert(QuestionTopic).values(child_id=child_id, topic=entry["topic"], answer_key=entry["key"],
                                        asked_on=date.today(), created_by=user.id)
    result = db.execute(stmt.on_conflict_do_nothing(index_elements=["child_id", "answer_key", "asked_on"]))
    return bool(result.rowcount)


def ask(db: Session, user: User, question: str, language: str | None = None, child_id=None,
        note_topic: bool = False) -> dict:
    question = (question or "").strip()
    if not question:
        raise AppError("VALIDATION", details=[{"path": "question", "message": "Write the child's question."}])
    if len(question) > MAX_QUESTION:
        raise AppError("VALIDATION", details=[{"path": "question", "message": f"At most {MAX_QUESTION} characters."}])
    child = access.get_child_or_404(db, user, child_id) if child_id else None
    lang = _lang(user, language)
    route, entry = route_of(question)
    data = library()

    answer = script = None
    if entry is not None:
        answer = {"key": entry["key"], "version": entry["version"], "topic": entry["topic"],
                  "title": _t(entry["title"], lang), "text": _t(entry["answer"], lang),
                  "follow_up": _t(entry["follow_up"], lang), "try_together": _t(entry["try_together"], lang)}
    else:
        s = data["scripts"][route]
        script = {"text": _t(s["text"], lang), "for_adult": _t(s["for_adult"], lang)}

    enabled = bool(child and _consent(db, child.id))
    noted = bool(child and enabled and note_topic and entry is not None and _note(db, user, child.id, entry))
    audit(db, user, "question.ask", "child" if child else None, child.id if child else None,
          child_id=child.id if child else None, route=route, answer=entry["key"] if entry else None,
          answer_version=entry["version"] if entry else None, language=lang, noted=noted)
    db.commit()
    return {"route": route, "language": lang, "review_status": data["review_status"], "answer": answer,
            "script": script, "topics_enabled": enabled, "topic_noted": noted}


# --------------------------------------------------------------------------- topics


def _topics_out(db: Session, child_id) -> dict:
    db.execute(delete(QuestionTopic).where(QuestionTopic.child_id == child_id,
                                           QuestionTopic.asked_on < date.today() - timedelta(days=KEEP_DAYS)))
    consent = _consent(db, child_id)
    rows = db.execute(
        select(QuestionTopic.topic, func.count(), func.count(func.distinct(QuestionTopic.asked_on)),
               func.max(QuestionTopic.asked_on))
        .where(QuestionTopic.child_id == child_id).group_by(QuestionTopic.topic)
    ).all()
    profile = db.scalar(select(ChildProfile).where(ChildProfile.child_id == child_id))
    in_profile = {i.get("key") for i in (profile.interests if profile else []) if isinstance(i, dict)}
    topics = [{"topic": topic, "notes": notes, "days": days, "last_asked_on": last.isoformat(),
               "status": "emerging" if notes >= EMERGING_NOTES and days >= EMERGING_DAYS else "tentative",
               "in_profile": topic in in_profile}
              for topic, notes, days, last in rows]
    topics.sort(key=lambda t: (t["status"] != "emerging", -t["notes"], t["topic"]))
    return {"enabled": consent is not None,
            "enabled_at": consent.enabled_at.isoformat() if consent else None,
            "enabled_by_role": consent.enabled_by_role if consent else None,
            "topics": topics}


def get_topics(db: Session, user: User, child_id) -> dict:
    child = access.get_child_or_404(db, user, child_id)
    out = _topics_out(db, child.id)
    db.commit()
    return out


def set_consent(db: Session, user: User, child_id, enabled: bool) -> dict:
    """Parents and staff of the child may switch it on or off. Off deletes every topic of the child."""
    child = access.get_child_or_404(db, user, child_id)
    consent = _consent(db, child.id)
    if enabled and consent is None:
        db.add(QuestionTopicConsent(child_id=child.id, enabled_by=user.id, enabled_by_role=user.role))
        audit(db, user, "question.topics_on", "child", child.id, child_id=child.id, role=user.role)
    elif not enabled and consent is not None:
        removed = db.execute(delete(QuestionTopic).where(QuestionTopic.child_id == child.id)).rowcount
        db.delete(consent)
        audit(db, user, "question.topics_off", "child", child.id, child_id=child.id, role=user.role,
              removed=removed)
    db.flush()
    out = _topics_out(db, child.id)
    db.commit()
    return out


def remove_topic(db: Session, user: User, child_id, topic: str) -> dict:
    child = access.get_child_or_404(db, user, child_id)
    removed = db.execute(delete(QuestionTopic).where(QuestionTopic.child_id == child.id,
                                                     QuestionTopic.topic == topic)).rowcount
    if not removed:
        raise AppError("NOT_FOUND")
    audit(db, user, "question.topic_remove", "child", child.id, child_id=child.id, topic=topic, removed=removed)
    out = _topics_out(db, child.id)
    db.commit()
    return out
