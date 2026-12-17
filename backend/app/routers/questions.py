"""Ask: a child's own question, answered from curated answers (app/services/questions.py, 0015).

- POST   /questions/ask  QuestionAsk {question, language?, child_id?, note_topic?}  any signed-in user
         (with child_id: parents and staff of the child) → {route, language, review_status, answer, script,
         topics_enabled, topic_noted}
- GET    /children/{id}/question-topics          parents and staff of the child → {enabled, enabled_at,
         enabled_by_role, topics: [{topic, notes, days, last_asked_on, status, in_profile}]}
- PUT    /children/{id}/question-topics/consent  QuestionTopicConsentIn {enabled} → the same
- DELETE /children/{id}/question-topics/{topic}  → the same (404 when the topic has no notes)
"""
from fastapi import APIRouter

from app.deps import DB, CurrentUser
from app.schemas.questions import QuestionAsk, QuestionTopicConsentIn
from app.services import questions as svc

router = APIRouter(tags=["questions"])


@router.post("/questions/ask")
def ask_question(body: QuestionAsk, db: DB, user: CurrentUser) -> dict:
    return svc.ask(db, user, body.question, body.language, body.child_id, body.note_topic)


@router.get("/children/{child_id}/question-topics")
def question_topics(child_id: str, db: DB, user: CurrentUser) -> dict:
    return svc.get_topics(db, user, child_id)


@router.put("/children/{child_id}/question-topics/consent")
def question_topics_consent(child_id: str, body: QuestionTopicConsentIn, db: DB, user: CurrentUser) -> dict:
    return svc.set_consent(db, user, child_id, body.enabled)


@router.delete("/children/{child_id}/question-topics/{topic}")
def remove_question_topic(child_id: str, topic: str, db: DB, user: CurrentUser) -> dict:
    return svc.remove_topic(db, user, child_id, topic)
