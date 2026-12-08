"""Tests for the eval harness itself: an eval that scores wrongly is worse than none."""

import json

import pytest
from fastapi import HTTPException

from app import main
from evals import metrics, run_eval

EVIDENCE = ["annualized relapse rate of 0.14 compared with 0.31"]


def test_oracle_retrieval_scores_perfectly():
    chunks = ["Neuravex achieved an annualized relapse rate of 0.14 compared with 0.31 for interferon."]
    flags = metrics.relevance_flags(chunks, EVIDENCE)
    assert metrics.evidence_recall(chunks, EVIDENCE) == 1.0
    assert metrics.hit_at_1(flags) == 1.0
    assert metrics.reciprocal_rank(flags) == 1.0
    assert metrics.context_precision(flags) == 1.0


def test_null_retrieval_scores_zero():
    for chunks in ([], ["Unrelated text about migraine prevention."]):
        flags = metrics.relevance_flags(chunks, EVIDENCE)
        assert metrics.evidence_recall(chunks, EVIDENCE) == 0.0
        assert metrics.reciprocal_rank(flags) == 0.0
        assert metrics.context_precision(flags) == 0.0


def test_evidence_matching_ignores_whitespace_differences():
    chunks = ["annualized   relapse rate of 0.14\ncompared with 0.31"]
    assert metrics.evidence_recall(chunks, EVIDENCE) == 1.0


def test_context_precision_rewards_ranking_relevant_chunks_first():
    assert metrics.context_precision([True, False, False]) == 1.0
    assert metrics.context_precision([False, False, True]) == pytest.approx(1 / 3)
    assert metrics.context_precision([True, False, True]) == pytest.approx((1 + 2 / 3) / 2)


def test_partial_multi_document_recall():
    chunks = ["ARIA-E occurred in 9.3% of velorastat participants"]
    evidence = ["ARIA-E occurred in 9.3% of velorastat participants", "occurred in 7.6% of participants receiving 60 mg"]
    assert metrics.evidence_recall(chunks, evidence) == 0.5


def test_bootstrap_interval_is_reproducible_and_brackets_the_mean():
    values = [1.0, 0.0, 1.0, 1.0, 0.5]
    low, high = metrics.bootstrap_ci(values)
    assert (low, high) == metrics.bootstrap_ci(values)
    assert low <= sum(values) / len(values) <= high


def test_every_evidence_snippet_exists_in_the_corpus():
    corpus = [metrics.normalize(p.read_text(encoding="utf-8")) for p in run_eval.CORPUS_DIR.glob("*.md")]
    for case in run_eval.load_cases():
        assert case["answerable"] == bool(case["evidence"]), case["id"]
        for snippet in case["evidence"]:
            assert sum(snippet in doc for doc in corpus) == 1, (case["id"], snippet)


def test_unknown_citation_detection():
    matches = [{"citation_id": "S1"}, {"citation_id": "S2"}]
    assert main.find_unknown_citations("Supported [S1] and [s2].", matches) == set()
    assert main.find_unknown_citations("Invented [S7].", matches) == {"S7"}


def _generation_rows(tmp_path):
    rows = [json.loads(line) for line in (tmp_path / "generation.jsonl").read_text(encoding="utf-8").splitlines()]
    errors_path = tmp_path / "errors.jsonl"
    errors = [json.loads(line) for line in errors_path.read_text(encoding="utf-8").splitlines()] if errors_path.exists() else []
    return {r["prompt_id"]: r for r in rows}, errors


def test_generation_stage_grades_citations_and_separates_harness_errors(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    cases = [c for c in run_eval.load_cases() if c["id"] in {"lookup-05", "lookup-06", "lookup-07", "lookup-08"}]

    def fake_provider(prompt):
        question = prompt.splitlines()[0]  # "Question: ..." - the retrieved excerpts follow it
        if "annualized relapse rate" in question:
            return {"text": "Neuravex 0.14 vs 0.31 [S1].", "model": "claude-sonnet-5-5", "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}}
        if "responder rate" in question:
            return {"text": "It was 41% [S9].", "model": "claude-sonnet-5-5", "stop_reason": "end_turn", "usage": {}}
        if "monthly migraine days" in question:
            return {"text": "4.1 days.", "model": "claude-other-model", "stop_reason": "end_turn", "usage": {}}
        raise HTTPException(status_code=502, detail="The AI provider rejected the analysis request.")

    monkeypatch.setattr(main, "_provider_call", fake_provider)
    db = run_eval.build_corpus_session()
    try:
        run_eval.run_generation(db, cases, tmp_path, judge=False)
    finally:
        db.close()

    rows, errors = _generation_rows(tmp_path)
    assert rows["lookup-05"]["grade"] == {"citation_valid": 1.0, "cites_any": 1.0, "cites_evidence": 1.0}
    assert rows["lookup-05"]["model"] == "claude-sonnet-5-5"
    assert rows["lookup-06"]["grade"] == {"citation_valid": 0.0}  # cited a source that was never retrieved
    assert {e["prompt_id"]: e["failure"] for e in errors} == {"lookup-07": "model_mismatch", "lookup-08": "harness"}
    assert "lookup-07" not in rows and "lookup-08" not in rows  # never scored as zeros

    # Resume skips finished cases instead of duplicating them.
    db = run_eval.build_corpus_session()
    try:
        run_eval.run_generation(db, cases, tmp_path, judge=False)
    finally:
        db.close()
    lines = (tmp_path / "generation.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len({json.loads(line)["prompt_id"] for line in lines})


def test_judge_maps_verdicts_to_scores():
    pytest.importorskip("anthropic")
    from evals import judge

    class FakeResponse:
        def __init__(self, verdict):
            self.stop_reason = "end_turn"
            self.stop_details = None
            self.model = judge.JUDGE_MODEL
            self.content = [type("Block", (), {"type": "text", "text": json.dumps(verdict)})()]
            self.usage = type("Usage", (), {"to_dict": lambda self: {"input_tokens": 1, "output_tokens": 1}})()

    class FakeMessages:
        def __init__(self, verdict):
            self.verdict = verdict

        def create(self, **kwargs):
            assert kwargs["model"] == judge.JUDGE_MODEL
            assert kwargs["output_config"]["format"]["type"] == "json_schema"
            return FakeResponse(self.verdict)

    def make(verdict):
        grader = judge.Judge.__new__(judge.Judge)
        grader.client = type("Client", (), {"messages": FakeMessages(verdict)})()
        return grader

    base = {"unsupported_claims": [], "explanation": "ok"}
    answerable = {"question": "q", "answerable": True, "reference_answer": "r"}
    unanswerable = {"question": "q", "answerable": False, "reference_answer": "r"}

    faithful = make({**base, "total_claims": 2, "supported_claims": 2, "answers_question": True, "abstains": False})
    assert faithful.grade(answerable, "a", [])["scores"] == {"faithfulness": 1.0, "answers_question": 1.0}

    half = make({**base, "total_claims": 4, "supported_claims": 2, "answers_question": True, "abstains": False})
    assert half.grade(answerable, "a", [])["scores"]["faithfulness"] == 0.5

    empty = make({**base, "total_claims": 0, "supported_claims": 0, "answers_question": False, "abstains": False})
    assert empty.grade(answerable, "", [])["scores"] == {"faithfulness": 0.0, "answers_question": 0.0}

    abstained = make({**base, "total_claims": 0, "supported_claims": 0, "answers_question": True, "abstains": True})
    assert abstained.grade(unanswerable, "Sources do not establish this.", [])["scores"] == {"correct_abstention": 1.0}

    fabricated = make({**base, "total_claims": 1, "supported_claims": 0, "answers_question": True, "abstains": False})
    assert fabricated.grade(unanswerable, "It cost $500.", [])["scores"] == {"correct_abstention": 0.0}
