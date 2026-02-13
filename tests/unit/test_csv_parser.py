from app.common.csv_parser import parse_questions_csv


def test_parse_valid_csv():
    csv_text = """question,category,difficulty,expected_answer,eval_criteria,time_estimate,follow_ups,tags
"Tell me about a project","behavioral","medium","Should describe impact","depth|examples",5,"What was the outcome?|What did you learn?","leadership|impact"
"Design a URL shortener","technical","hard","System design discussion","scalability|tradeoffs",10,"How would you handle millions of requests?","system-design|backend"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(errors) == 0
    assert len(questions) == 2
    assert questions[0].question == "Tell me about a project"
    assert questions[0].category == "behavioral"
    assert questions[0].eval_criteria == ["depth", "examples"]
    assert questions[0].follow_up_probes == ["What was the outcome?", "What did you learn?"]
    assert questions[0].tags == ["leadership", "impact"]
    assert questions[1].difficulty == "hard"
    assert questions[1].time_estimate_min == 10


def test_parse_missing_required():
    csv_text = """question,category,difficulty
"","technical","easy"
"A good question","","medium"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(questions) == 0
    assert len(errors) == 2
    assert errors[0]["field"] == "question"
    assert errors[1]["field"] == "category"


def test_parse_invalid_category():
    csv_text = """question,category
"Some question","invalid_cat"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(questions) == 0
    assert len(errors) == 1
    assert "Invalid category" in errors[0]["message"]


def test_parse_invalid_difficulty():
    csv_text = """question,category,difficulty
"Some question","technical","extreme"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(questions) == 0
    assert len(errors) == 1
    assert "Invalid difficulty" in errors[0]["message"]


def test_parse_scoring_rubric_json():
    csv_text = """question,category,scoring_rubric
"Question","technical","{""1"": ""Bad"", ""5"": ""Great""}"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(errors) == 0
    assert questions[0].scoring_rubric == {"1": "Bad", "5": "Great"}


def test_parse_defaults():
    csv_text = """question,category
"Simple question","behavioral"
"""
    questions, errors = parse_questions_csv(csv_text)
    assert len(errors) == 0
    assert questions[0].difficulty == "medium"
    assert questions[0].time_estimate_min == 5
