from decimal import Decimal

from app.config import Settings
from app.copilot.suggestion_engine import SuggestionEngine


class _RepoStub:
    def __init__(self):
        self.items = []

    def put(self, _table, item, condition=None):
        self.items.append(item)


def test_generate_suggestion_bootstraps_from_plan_without_transcript():
    repo = _RepoStub()
    settings = Settings(env="local")
    engine = SuggestionEngine(
        repo=repo,
        settings=settings,
        session_id="sess-1",
        org_id="org-1",
        user_id="user-1",
        plan={"role_title": "Backend Engineer"},
        questions=[{"id": "q-1", "question": "Tell me about your API design approach."}],
    )

    suggestion = engine.generate_suggestion()

    assert suggestion is not None
    assert suggestion.suggestion_type == "next_question"
    assert suggestion.content == "Tell me about your API design approach."
    assert suggestion.question_ref == "q-1"
    assert len(repo.items) == 1


def test_mark_asked_with_question_id_advances_to_next_plan_question():
    repo = _RepoStub()
    settings = Settings(env="local")
    engine = SuggestionEngine(
        repo=repo,
        settings=settings,
        session_id="sess-1",
        org_id="org-1",
        user_id="user-1",
        plan={"role_title": "Backend Engineer"},
        questions=[
            {"id": "q-1", "question": "Q1"},
            {"id": "q-2", "question": "Q2"},
        ],
    )

    engine.mark_question_asked("q-1")
    suggestion = engine.generate_suggestion()

    assert suggestion is not None
    assert suggestion.question_ref == "q-2"
    assert suggestion.content == "Q2"


def test_generate_suggestion_falls_back_when_model_call_fails():
    repo = _RepoStub()
    settings = Settings(env="dev")
    engine = SuggestionEngine(
        repo=repo,
        settings=settings,
        session_id="sess-1",
        org_id="org-1",
        user_id="user-1",
        plan={"role_title": "Backend Engineer"},
        questions=[{"id": "q-1", "question": "Tell me about your API design approach."}],
    )
    engine.add_segment("interviewer", "Can you describe your last project?", "0", "5")

    def _raise(*_args, **_kwargs):
        raise RuntimeError("simulated model failure")

    engine.bedrock.invoke_model = _raise  # type: ignore[method-assign]
    suggestion = engine.generate_suggestion()

    assert suggestion is not None
    assert suggestion.suggestion_type == "next_question"
    assert suggestion.question_ref == "q-1"


def test_generate_suggestion_handles_decimal_context_without_plan_fallback():
    repo = _RepoStub()
    settings = Settings(env="local")
    engine = SuggestionEngine(
        repo=repo,
        settings=settings,
        session_id="sess-1",
        org_id="org-1",
        user_id="user-1",
        plan={"role_title": "Backend Engineer"},
        questions=[
            {
                "id": "q-1",
                "question": "Tell me about your API design approach.",
                "time_estimate_min": Decimal("7.0"),
            },
        ],
    )
    engine.add_segment("interviewer", "Please describe your architecture.", "0", "5")

    suggestion = engine.generate_suggestion()

    assert suggestion is not None
    assert suggestion.suggestion_type == "follow_up_probe"
    # If this regresses, source becomes "plan_fallback".
    assert suggestion.metadata.get("source") != "plan_fallback"
