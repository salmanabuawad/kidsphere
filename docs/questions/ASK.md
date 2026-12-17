# Ask: children's questions (from the NAVE Questions Engine directive v0.8)

Status: 2026-12-17. Source: the "NAVE | Kidsphere — Master Implementation Prompt, Ask NAVE / Questions Engine v0.8" (KortexDigital seed v0.8). It was applied to this repository under its binding rules (AGENTS.md, PLAN-ADJUSTMENTS.md, docs/terminology.md). The directive itself says to respect the current architecture and to keep stricter safeguards when they conflict. Where KidSphere's rules are stricter, KidSphere's rules win.

## What was built

| Part | Where | State |
|---|---|---|
| Entry point "Ask a question" for parents and teachers | `frontend/src/features/questions/AskPage.tsx`, route `/ask` | Built |
| Typed question, answer language en/ar/he, read aloud and stop (browser speech synthesis) | AskPage | Built |
| Routing before answering, every question: `safety` → `help_now` → `own_health` → `worry` → curated answer → `not_sure` | `backend/app/services/questions.py` `route_of()` | Built (fixed keyword lists, deterministic) |
| Curated, versioned answers with a follow-up question and a "try together" activity | `backend/app/data/questions/answers.json` (11 answers) | Built; **texts are samples that educators must review** (`review_status: "sample"`) |
| Fixed scripts: a sentence for the child and a note for the adult | same file, `scripts` | Built; **needs educator review** |
| Honest fallback when there is no answer | `not_sure` script | Built |
| No AI call, question not stored, audit holds route/answer key/version/language only | service + test | Built and tested |
| Session-only use (no child chosen) | `child_id` optional | Built |
| Topic noting with the family's agreement, separate switch, revocation deletes everything | `question_topic_consents`, `question_topics` (migration 0015) | Built |
| "Tentative" vs "growing" (3 notes on ≥ 2 days), same answer same day counts once, 180-day expiry, remove a topic | service + `TopicsCard` on the child page and the parent home | Built |
| Topics kept apart from the profile, observations, mastery and the AI context | no link from `question_topics` to any of them | Built |

## Directive items not built, and why

| Directive item | Why not | What would be needed |
|---|---|---|
| Voice input, local speech recognition, recording indicator | PLAN-ADJUSTMENTS A9 and DECISIONS 27: no dictation or recording; the microphone is disabled by `Permissions-Policy` | A product decision to allow recording, plus a local speech model on the server |
| Care / pediatric hospital module, staff question queue, clinician answer loop, verified delivery | KidSphere is a kindergarten product with no health data and no clinical scope (SPEC §2, DECISIONS 17). The ages are 3 to 6 and there are no hospital staff roles. Own-health questions get a fixed "ask a grown-up" script instead | A separate product decision, data model, roles and governance; not a change to this app |
| AI-written or RAG answers, local model registry, GPU scheduling | Answers for young children must be checked first; curated text is the simplest safe source. No queues or workers are allowed | Reviewed corpus, validator and a decision on the local AI; it can reuse `app/ai/local_provider.py` like the Parent Copilot |
| Flutter child and family apps, Godot, Redis/Celery, Keycloak, RLS, multi-tenant | Stack rules (SPEC §1, AGENTS.md): React SPA + FastAPI + PostgreSQL on one server | Not planned |
| Linking topics to approved goals and generating new content proposals | Kept small: each answer carries its own "try together" activity. Library items have `goals` and `suits` but no topic field yet | Add topic keys to library items, then suggest items for a growing topic (the teacher decides) |
| Educator review workflow and admin editing of answers | Answers live in a JSON file in the repo, like the Parent Copilot guidance | An admin editor like `/admin/library`, if the set grows |
| Child accounts or a child-only mode | No child login in KidSphere (DECISIONS 28); the adult is always present and types | Not planned |

## Open decisions for the product owner

1. Who reviews and signs off the 11 answers and 5 scripts in Arabic, Hebrew and English (and the emergency numbers in the scripts, which follow the Parent Copilot).
2. Whether the safety and help-now routes should also notify anyone (today they only show the note to the adult who is present).
3. Whether a "growing" topic should offer "Add to interests" (a teacher action on the profile) or matching library items.
4. Whether voice input should ever be allowed, given the current no-recording rule.

## Tests

- `backend/tests/test_questions.py`: migration up/down; library completeness, en/ar/he parity and the wording check; routing in three languages, including mixed questions taking the more careful route; no AI call; the question never reaches the audit log; access; consent, the tick, same-day dedup, "growing", expiry, removal and switching off.
- `frontend/src/features/questions/questions.test.tsx`: curated answer with the topic tick, the script with the adult note without a child, and the topics card on/off with confirmation.
