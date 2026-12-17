"""Children's questions (Ask): the topics a child asks about, only with the family's agreement.

Hand-written DDL, like 0001-0014. app/models.py mirrors it. Additive.

- ``question_topic_consents``: one row per child while noting question topics is switched on
  (who switched it on and when). No row means off. Switching off deletes the row and every
  ``question_topics`` row of the child.
- ``question_topics``: one row per (child, curated answer, day): the topic key (an ``interests``
  key), the curated answer key and the day. Never the question text. Asking the same question
  again on the same day adds nothing (unique), so a repeated question is not counted as interest.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-17
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE question_topic_consents (
  child_id uuid PRIMARY KEY REFERENCES children(id) ON DELETE CASCADE,
  enabled_by uuid REFERENCES users(id),
  enabled_by_role text NOT NULL CHECK (enabled_by_role IN ('admin','teacher','parent')),
  enabled_at timestamptz NOT NULL DEFAULT now()
)
""")
    op.execute("""
CREATE TABLE question_topics (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  child_id uuid NOT NULL REFERENCES children(id) ON DELETE CASCADE,
  topic text NOT NULL,
  answer_key text NOT NULL,
  asked_on date NOT NULL,
  created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (child_id, answer_key, asked_on)
)
""")
    op.execute("CREATE INDEX question_topics_child_idx ON question_topics (child_id, topic)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS question_topics")
    op.execute("DROP TABLE IF EXISTS question_topic_consents")
