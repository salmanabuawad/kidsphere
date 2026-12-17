"""Ask (migration 0015): request bodies. See app/services/questions.py."""
import uuid as _uuid
from typing import Annotated

from pydantic import Field

from app.schemas.common import Language, StrictModel


class QuestionAsk(StrictModel):
    question: Annotated[str, Field(min_length=1, max_length=300)]
    language: Language | None = None
    child_id: _uuid.UUID | None = None
    note_topic: bool = False


class QuestionTopicConsentIn(StrictModel):
    enabled: bool
