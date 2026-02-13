import csv
import io
import json

from app.questions.schemas import QuestionCreate

VALID_CATEGORIES = {"technical", "behavioral", "situational", "culture_fit", "leadership", "custom"}
VALID_DIFFICULTIES = {"easy", "medium", "hard"}


def parse_questions_csv(text: str) -> tuple[list[QuestionCreate], list[dict]]:
    """Parse a CSV string into QuestionCreate objects.

    Returns (questions, errors) where errors is a list of
    {"row": int, "field": str, "message": str} dicts.
    """
    reader = csv.DictReader(io.StringIO(text))
    questions: list[QuestionCreate] = []
    errors: list[dict] = []

    for row_num, row in enumerate(reader, start=2):  # row 1 is header
        row_errors = _validate_row(row, row_num)
        if row_errors:
            errors.extend(row_errors)
            continue

        q = QuestionCreate(
            question=row["question"].strip(),
            category=row["category"].strip().lower(),
            difficulty=row.get("difficulty", "medium").strip().lower() or "medium",
            expected_answer=row.get("expected_answer", "").strip(),
            eval_criteria=_parse_pipe_list(row.get("eval_criteria", "")),
            scoring_rubric=_parse_rubric(row.get("scoring_rubric", "")),
            time_estimate_min=int(row.get("time_estimate", "5") or "5"),
            follow_up_probes=_parse_pipe_list(row.get("follow_ups", "")),
            tags=_parse_pipe_list(row.get("tags", "")),
        )
        questions.append(q)

    return questions, errors


def _validate_row(row: dict, row_num: int) -> list[dict]:
    errors = []
    if not row.get("question", "").strip():
        errors.append({"row": row_num, "field": "question", "message": "Question is required"})
    if not row.get("category", "").strip():
        errors.append({"row": row_num, "field": "category", "message": "Category is required"})
    elif row["category"].strip().lower() not in VALID_CATEGORIES:
        errors.append({
            "row": row_num,
            "field": "category",
            "message": f"Invalid category. Must be one of: {', '.join(sorted(VALID_CATEGORIES))}",
        })
    difficulty = row.get("difficulty", "").strip().lower()
    if difficulty and difficulty not in VALID_DIFFICULTIES:
        errors.append({
            "row": row_num,
            "field": "difficulty",
            "message": f"Invalid difficulty. Must be one of: {', '.join(sorted(VALID_DIFFICULTIES))}",
        })
    return errors


def _parse_pipe_list(value: str) -> list[str]:
    if not value or not value.strip():
        return []
    return [item.strip() for item in value.split("|") if item.strip()]


def _parse_rubric(value: str) -> dict[str, str]:
    if not value or not value.strip():
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}
