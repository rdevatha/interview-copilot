from app.evaluations.pipeline import _parse_evaluation_payload


def test_parse_evaluation_payload_handles_fenced_json():
    raw = """```json
{
  "overall_score": 80,
  "recommendation": "strong hire",
  "competency_scores": [
    {
      "name": "Technical Depth",
      "score": 4,
      "strengths": ["Strong systems thinking"],
      "concerns": [],
      "evidence": ["Designed resilient APIs"]
    }
  ],
  "summary": "Strong candidate.",
  "evidence_citations": []
}
```"""

    parsed = _parse_evaluation_payload(raw)

    assert parsed["overall_score"] == 4
    assert parsed["recommendation"] == "strong_hire"
    assert len(parsed["competency_scores"]) == 1
    assert parsed["competency_scores"][0]["score"] == 4


def test_parse_evaluation_payload_falls_back_for_plain_text():
    raw = "Candidate did well in communication but lacked depth in architecture."
    parsed = _parse_evaluation_payload(raw)

    assert parsed["overall_score"] == 3
    assert parsed["recommendation"] == "no_hire"
    assert parsed["summary"] == raw
