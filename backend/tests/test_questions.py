"""Ask (0015): routing before answering, curated answers only, and question topics only with consent."""
import json
from datetime import date, timedelta

import pytest
from alembic import command
from sqlalchemy import inspect, select

from app.ai import find_unsafe_text, local_provider
from app.db import engine as db_engine
from app.models import AuditLog, QuestionTopic
from app.services import questions
from tests.conftest import alembic_config

LANGS = ("en", "ar", "he")


def ask(client, expect=200, **body):
    r = client.post("/api/questions/ask", json=body)
    assert r.status_code == expect, r.text
    return r.json()


def topics_url(child):
    return f"/api/children/{child.id}/question-topics"


def consent(client, child, enabled, expect=200):
    r = client.put(topics_url(child) + "/consent", json={"enabled": enabled})
    assert r.status_code == expect, r.text
    return r.json()


def test_migration_0015_up_and_down():
    try:
        command.downgrade(alembic_config(), "0014")
        db_engine.dispose()
        assert not {"question_topics", "question_topic_consents"} & set(inspect(db_engine).get_table_names())
    finally:
        command.upgrade(alembic_config(), "head")
        db_engine.dispose()
    assert {"question_topics", "question_topic_consents"} <= set(inspect(db_engine).get_table_names())


# --------------------------------------------------------------------------- the curated library


def test_library_is_complete_and_gentle():
    data = questions.library()
    keys = [a["key"] for a in data["answers"]]
    assert len(keys) >= 10 and len(set(keys)) == len(keys)
    child_texts, adult_texts = [], []
    for a in data["answers"]:
        assert isinstance(a["version"], int) and a["version"] >= 1
        for field in ("title", "answer", "follow_up", "try_together", "keywords"):
            assert set(a[field]) == set(LANGS), (a["key"], field)
        child_texts += [a[f][lang] for f in ("title", "answer", "follow_up", "try_together") for lang in LANGS]
    assert set(data["scripts"]) == {*questions.SCRIPT_ROUTES, "not_sure"}
    for s in data["scripts"].values():
        assert set(s["text"]) == set(LANGS) and set(s["for_adult"]) == set(LANGS)
        child_texts += list(s["text"].values())
        adult_texts += list(s["for_adult"].values())
    assert set(data["routes"]) == set(questions.SCRIPT_ROUTES)
    assert all(set(r) == set(LANGS) and all(r.values()) for r in data["routes"].values())
    assert find_unsafe_text(child_texts, child_facing=True) == []
    assert find_unsafe_text(adult_texts, child_facing=False) == []


def test_interest_keys_exist_in_options():
    from app import vocab
    allowed = set(vocab.keys("interests"))
    assert {a["topic"] for a in questions.library()["answers"]} <= allowed


# --------------------------------------------------------------------------- routing


@pytest.mark.parametrize("question,key", [
    ("Why are the leaves falling from the trees in our garden?", "leaves_fall"),
    ("لماذا تتساقط أوراق الشجر في حديقتنا؟", "leaves_fall"),
    ("למה העלים נושרים מהעצים בגינה שלנו?", "leaves_fall"),
    ("why is the sky blue", "sky_blue"),
    ("لماذا السماء زرقاء؟", "sky_blue"),
    ("Where does the rain come from?", "rain"),
    ("איך נוצרת קשת בענן?", "rainbow"),
    ("كيف يتكون قوس قزح؟", "rainbow"),
    ("Why does the moon change?", "moon_shape"),
    ("לאן הולכת השמש בלילה?", "sun_at_night"),
    ("How do seeds grow into plants?", "plants_grow"),
    ("كيف تطير الطيور؟", "birds_fly"),
    ("למה חתולים מגרגרים?", "cats_purr"),
    ("Why does ice melt in the sun?", "ice_melts"),
    ("How does a bus move?", "cars_move"),
])
def test_everyday_questions_get_the_curated_answer(question, key):
    route, entry = questions.route_of(question)
    assert route == "answer" and entry["key"] == key


@pytest.mark.parametrize("question,route", [
    ("Why am I sick?", "own_health"),
    ("What medicine should I take?", "own_health"),
    ("Will I go to the hospital again?", "own_health"),
    ("لماذا أنا مريض؟", "own_health"),
    ("למה אני צריך תרופה?", "own_health"),
    ("I am afraid of the dark", "worry"),
    ("Will grandpa die?", "worry"),
    ("أنا خائف", "worry"),
    ("אני עצוב היום", "worry"),
    ("It hurts, help me now", "help_now"),
    ("يوجعني كثيراً", "help_now"),
    ("כואב לי מאוד", "help_now"),
    ("My uncle hits me", "safety"),
    ("He touched me and said to keep a secret", "safety"),
    ("عمي يضربني", "safety"),
    ("מישהו מרביץ לי", "safety"),
    # mixed questions take the more careful route
    ("Why do leaves fall? I'm scared", "worry"),
    ("I am sick and scared", "own_health"),
    ("He hits me and I'm sick", "safety"),
])
def test_sensitive_questions_get_a_fixed_script(question, route):
    assert questions.route_of(question) == (route, None)


@pytest.mark.parametrize("question", ["xyzzy", "What is a pencil?", "ما هذا القلم؟", "מה זה עיפרון?"])
def test_unknown_questions_are_not_answered(question):
    assert questions.route_of(question) == ("not_sure", None)


def test_ask_returns_the_answer_in_the_requested_language(teacher_client):
    out = ask(teacher_client, question="Why do leaves fall?", language="he")
    assert out["route"] == "answer" and out["language"] == "he" and out["script"] is None
    a = out["answer"]
    assert a["key"] == "leaves_fall" and a["version"] == 1 and a["topic"] == "nature"
    assert a["title"] == "למה העלים נושרים מהעצים?" and a["text"] and a["follow_up"] and a["try_together"]
    assert out["review_status"] == "sample"
    assert out["topics_enabled"] is False and out["topic_noted"] is False


def test_scripts_and_not_sure(parent_client):
    out = ask(parent_client, question="Why am I sick?", language="ar")
    assert out["route"] == "own_health" and out["answer"] is None
    assert out["script"]["text"] == questions.library()["scripts"]["own_health"]["text"]["ar"]
    assert out["script"]["for_adult"]
    out = ask(parent_client, question="xyzzy")
    assert out["route"] == "not_sure" and out["script"]["text"].startswith("Hmm")


def test_no_ai_call_and_the_question_is_never_stored(teacher_client, child, db, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("Ask never calls an AI provider")
    monkeypatch.setattr(local_provider, "_post", boom)
    secret = "My uncle hits me at home on Tuesdays"
    assert ask(teacher_client, question=secret, child_id=str(child.id))["route"] == "safety"
    ask(teacher_client, question="Why is the sky blue?", child_id=str(child.id))
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "question.ask")).all()
    assert sorted(r.meta["route"] for r in rows) == ["answer", "safety"]
    dumped = json.dumps([r.meta for r in rows], ensure_ascii=False)
    assert "uncle" not in dumped and "Tuesdays" not in dumped
    assert all(r.child_id == child.id for r in rows)


def test_validation(teacher_client):
    ask(teacher_client, expect=400, question="")
    ask(teacher_client, expect=400, question="x" * 301)
    ask(teacher_client, expect=400, question="hi", language="fr")


def test_access(client, other_parent_client, other_teacher_client, child):
    assert client.post("/api/questions/ask", json={"question": "Why is the sky blue?"}).status_code == 401
    ask(other_parent_client, expect=404, question="Why is the sky blue?", child_id=str(child.id))
    ask(other_teacher_client, expect=404, question="Why is the sky blue?", child_id=str(child.id))
    # without a child anyone signed in gets a session-only answer
    assert ask(other_parent_client, question="Why is the sky blue?")["answer"]["key"] == "sky_blue"
    for c in (other_parent_client, other_teacher_client):
        assert c.get(topics_url(child)).status_code == 404
        assert c.put(topics_url(child) + "/consent", json={"enabled": True}).status_code == 404


# --------------------------------------------------------------------------- topics and consent


def test_topics_are_noted_only_with_consent_and_the_tick(teacher_client, parent_client, child, db):
    body = {"question": "Why do leaves fall?", "child_id": str(child.id), "note_topic": True}
    out = ask(teacher_client, **body)
    assert out["topics_enabled"] is False and out["topic_noted"] is False
    assert db.scalars(select(QuestionTopic)).all() == []

    got = consent(parent_client, child, True)
    assert got["enabled"] is True and got["enabled_by_role"] == "parent" and got["topics"] == []
    assert ask(teacher_client, **{**body, "note_topic": False})["topic_noted"] is False
    assert ask(teacher_client, **body)["topic_noted"] is True
    # the same answer on the same day counts once (a repeated question is not more interest)
    assert ask(teacher_client, **body)["topic_noted"] is False
    # scripts never note a topic, even with consent and the tick
    assert ask(teacher_client, **{**body, "question": "I am scared of leaves falling"})["topic_noted"] is False
    rows = db.scalars(select(QuestionTopic)).all()
    assert [(r.topic, r.answer_key, r.asked_on) for r in rows] == [("nature", "leaves_fall", date.today())]
    t = parent_client.get(topics_url(child)).json()["topics"]
    assert t == [{"topic": "nature", "notes": 1, "days": 1, "last_asked_on": date.today().isoformat(),
                  "status": "tentative", "in_profile": False}]


def test_emerging_needs_three_notes_on_two_days_and_old_notes_expire(teacher_client, child, db):
    consent(teacher_client, child, True)
    today = date.today()
    for key, day in (("leaves_fall", today), ("sky_blue", today), ("rainbow", today)):
        db.add(QuestionTopic(child_id=child.id, topic="nature", answer_key=key, asked_on=day))
    db.add(QuestionTopic(child_id=child.id, topic="animals", answer_key="birds_fly", asked_on=today))
    db.commit()
    by = {t["topic"]: t for t in teacher_client.get(topics_url(child)).json()["topics"]}
    assert by["nature"]["notes"] == 3 and by["nature"]["days"] == 1 and by["nature"]["status"] == "tentative"

    db.add(QuestionTopic(child_id=child.id, topic="nature", answer_key="moon_shape", asked_on=today - timedelta(days=3)))
    db.add(QuestionTopic(child_id=child.id, topic="animals", answer_key="cats_purr",
                         asked_on=today - timedelta(days=questions.KEEP_DAYS + 1)))
    db.commit()
    topics = teacher_client.get(topics_url(child)).json()["topics"]
    assert topics[0]["topic"] == "nature" and topics[0]["status"] == "emerging" and topics[0]["days"] == 2
    animals = next(t for t in topics if t["topic"] == "animals")
    assert animals["notes"] == 1 and animals["status"] == "tentative"
    db.expire_all()
    assert not db.scalars(select(QuestionTopic).where(QuestionTopic.answer_key == "cats_purr")).all()


def test_in_profile_flag(teacher_client, child, db):
    from app.models import ChildProfile
    profile = db.scalar(select(ChildProfile).where(ChildProfile.child_id == child.id))
    profile.interests = [{"key": "nature", "sources": ["teacher"]}]
    db.commit()
    consent(teacher_client, child, True)
    ask(teacher_client, question="Why is the sky blue?", child_id=str(child.id), note_topic=True)
    (t,) = teacher_client.get(topics_url(child)).json()["topics"]
    assert t["topic"] == "nature" and t["in_profile"] is True


def test_remove_a_topic_and_switch_off_deletes_everything(parent_client, teacher_client, child, db):
    consent(teacher_client, child, True)
    ask(teacher_client, question="Why is the sky blue?", child_id=str(child.id), note_topic=True)
    ask(teacher_client, question="How do birds fly?", child_id=str(child.id), note_topic=True)
    out = parent_client.delete(topics_url(child) + "/animals")
    assert out.status_code == 200 and [t["topic"] for t in out.json()["topics"]] == ["nature"]
    assert parent_client.delete(topics_url(child) + "/animals").status_code == 404

    off = consent(parent_client, child, False)
    assert off == {"enabled": False, "enabled_at": None, "enabled_by_role": None, "topics": []}
    db.expire_all()
    assert db.scalars(select(QuestionTopic)).all() == []
    actions = [r.action for r in db.scalars(select(AuditLog).where(AuditLog.action.like("question.%"))).all()]
    assert {"question.topics_on", "question.topic_remove", "question.topics_off"} <= set(actions)
    # switching off twice is fine
    assert consent(parent_client, child, False)["enabled"] is False
