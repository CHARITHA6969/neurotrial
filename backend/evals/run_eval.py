"""Neurotrial evaluation harness.

Stages
------
retrieval (default, free, deterministic)
    Ingests the synthetic corpus through the real upload endpoint into an
    in-memory database, runs the BM25 retriever for every case, and scores
    evidence recall@k, hit@1, MRR and context precision.

--generate (paid: calls the Claude API through the app's own code path)
    Runs ``answer_question`` for every case and scores citation integrity
    deterministically: unknown citation labels, uncited answers, and whether a
    cited source actually holds the evidence.

--judge (paid: adds a Claude Opus judge; implies --generate)
    Grades faithfulness to the cited sources, whether the answer addresses the
    question, and correct abstention on unanswerable questions.

Run from ``backend/``:
    python -m evals.run_eval                     # retrieval only
    python -m evals.run_eval --check             # also fail on regression (CI)
    python -m evals.run_eval --generate --judge  # paid run, asks for confirmation
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Keep the app's startup hook away from a database file on disk.
os.environ.setdefault("NEUROTRIAL_DATABASE_URL", "sqlite://")

from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import main  # noqa: E402
from app import documents as main_documents  # noqa: E402
from app.documents import Base, get_db, retrieve_chunks  # noqa: E402
from evals import metrics  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
CORPUS_DIR = EVAL_DIR / "corpus"
CASES_PATH = EVAL_DIR / "cases.jsonl"
THRESHOLDS_PATH = EVAL_DIR / "thresholds.json"
RETRIEVAL_METRICS = ["evidence_recall", "hit_at_1", "mrr", "context_precision"]
TOP_K = 5  # matches the /api/v1/ask default


def load_cases() -> list[dict]:
    with CASES_PATH.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def build_corpus_session():
    """Upload every corpus file through the real API into a private in-memory DB."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app) as client:
            for path in sorted(CORPUS_DIR.glob("*.md")):
                response = client.post(
                    "/api/v1/documents",
                    files={"file": (path.name, path.read_bytes(), "text/markdown")},
                )
                response.raise_for_status()
    finally:
        main.app.dependency_overrides.pop(get_db, None)
    return Session()


def summarize(rows: list[dict], metric_ids: list[str]) -> dict:
    summary = {"cases": len(rows), "metrics": {}, "by_type": {}}
    for metric in metric_ids:
        values = [r["grade"][metric] for r in rows if r.get("status") == "ok" and metric in r["grade"]]
        if values:
            low, high = metrics.bootstrap_ci(values)
            summary["metrics"][metric] = {"mean": round(sum(values) / len(values), 4), "ci95": [round(low, 4), round(high, 4)], "n": len(values)}
    for case_type in sorted({r["tags"][0] for r in rows}):
        group = [r for r in rows if r["tags"][0] == case_type and r.get("status") == "ok"]
        summary["by_type"][case_type] = {
            metric: round(sum(r["grade"][metric] for r in group if metric in r["grade"]) / n, 4)
            for metric in metric_ids
            if (n := sum(1 for r in group if metric in r["grade"]))
        }
    return summary


def run_retrieval(db, cases: list[dict], mode: str = "bm25") -> list[dict]:
    rows = []
    for case in cases:
        if not case["answerable"]:
            continue  # nothing to retrieve; these cases are scored by the judge stage
        matches = retrieve_chunks(db, case["question"], limit=TOP_K, mode=mode)
        chunks = [m["text"] for m in matches]
        flags = metrics.relevance_flags(chunks, case["evidence"])
        rows.append(
            {
                "prompt_id": case["id"],
                "prompt": case["question"],
                "tags": [case["type"]],
                "status": "ok",
                "grade": {
                    "evidence_recall": metrics.evidence_recall(chunks, case["evidence"]),
                    "hit_at_1": metrics.hit_at_1(flags),
                    "mrr": metrics.reciprocal_rank(flags),
                    "context_precision": metrics.context_precision(flags),
                },
                "retrieved": [
                    {"rank": i + 1, "filename": m["filename"], "chunk_id": m["chunk_id"], "score": round(m["score"], 4), "relevant": flag}
                    for i, (m, flag) in enumerate(zip(matches, flags))
                ],
            }
        )
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_retrieval_report(path: Path, rows: list[dict], summary: dict, mode: str = "bm25") -> None:
    lines = [
        f"# Retrieval eval: {mode} retriever",
        "",
        f"{summary['cases']} answerable cases, top-{TOP_K} retrieval over {len(list(CORPUS_DIR.glob('*.md')))} synthetic documents.",
        "",
        "| Metric | Mean | 95% CI |",
        "|---|---|---|",
    ]
    for metric in RETRIEVAL_METRICS:
        m = summary["metrics"][metric]
        lines.append(f"| {metric} | {m['mean']:.2f} | {m['ci95'][0]:.2f}-{m['ci95'][1]:.2f} |")
    lines += ["", "## By question type", "", "| Type | " + " | ".join(RETRIEVAL_METRICS) + " |", "|---|" + "---|" * len(RETRIEVAL_METRICS)]
    for case_type, values in summary["by_type"].items():
        lines.append(f"| {case_type} | " + " | ".join(f"{values[m]:.2f}" for m in RETRIEVAL_METRICS) + " |")
    lines += ["", "## Per case", "", "| Case | Type | Recall | MRR | Top-ranked source |", "|---|---|---|---|---|"]
    for row in rows:
        top = row["retrieved"][0]["filename"] if row["retrieved"] else "(none)"
        lines.append(f"| {row['prompt_id']} | {row['tags'][0]} | {row['grade']['evidence_recall']:.2f} | {row['grade']['mrr']:.2f} | {top} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def check_thresholds(summary: dict) -> list[str]:
    floors = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))["retrieval"]
    failures = []
    for metric, floor in floors.items():
        actual = summary["metrics"][metric]["mean"]
        if actual + 1e-9 < floor:
            failures.append(f"{metric} {actual:.4f} fell below the floor {floor:.4f}")
    return failures


def run_generation(db, cases: list[dict], out_dir: Path, judge: bool, limit: int | None = None) -> None:
    requested_model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    results_path = out_dir / "generation.jsonl"
    errors_path = out_dir / "errors.jsonl"
    traces_dir = out_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    if results_path.exists():
        done = {json.loads(line)["prompt_id"] for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    grader = None
    if judge:
        from evals.judge import Judge

        grader = Judge()

    pending = [case for case in cases if case["id"] not in done]
    if limit is not None:
        pending = pending[:limit]
    for case in pending:
        started = time.monotonic()
        row = {"prompt_id": case["id"], "prompt": case["question"], "tags": [case["type"]], "grade": {}}
        try:
            result = main.answer_question(db, case["question"], generate=main._provider_call)
        except HTTPException as exc:
            if exc.status_code == 404:
                # The app declined because nothing was retrieved: correct for an
                # unanswerable question, a retrieval miss for an answerable one.
                grade = {"correct_abstention": 1.0} if not case["answerable"] else {"cites_any": 0.0, "cites_evidence": 0.0}
                row.update(status="ok", answer=None, grade=grade, meta={"failure": "no_sources_retrieved"})
                _append(results_path, row)
                continue
            if exc.status_code == 502 and "citation" in str(exc.detail):
                # A genuine model failure: it cited a source that was never retrieved.
                row.update(status="ok", answer=None, grade={"citation_valid": 0.0}, meta={"failure": "unknown_citation"})
                _append(results_path, row)
                continue
            _append(errors_path, {"prompt_id": case["id"], "failure": "harness", "status_code": exc.status_code, "detail": str(exc.detail)})
            if exc.status_code == 503:
                sys.exit("ANTHROPIC_API_KEY is not set; the generation stage needs it.")
            continue

        provider = result["provider"]
        served = provider.get("model") or ""
        if not served.startswith(requested_model):
            _append(errors_path, {"prompt_id": case["id"], "failure": "model_mismatch", "requested": requested_model, "served": served, "usage": provider.get("usage")})
            continue

        answer = result["answer"]
        matches = result["matches"]
        cited = metrics.citation_labels(answer)
        cited_chunks = [m["text"] for m in matches if m["citation_id"] in cited]
        grade = {"citation_valid": 1.0}
        if case["answerable"]:
            grade["cites_any"] = 1.0 if cited else 0.0
            grade["cites_evidence"] = 1.0 if any(metrics.relevance_flags(cited_chunks, case["evidence"])) else 0.0
        row.update(
            status="truncated" if provider.get("stop_reason") == "max_tokens" else "ok",
            answer=answer,
            stop_reason=provider.get("stop_reason"),
            model=served,
            usage=provider.get("usage"),
            latency_s=round(time.monotonic() - started, 2),
            grade=grade,
        )
        if grader is not None and row["status"] == "ok":
            try:
                verdict = grader.grade(case, answer, matches)
            except Exception as exc:  # recorded, never scored as a zero
                _append(errors_path, {"prompt_id": case["id"], "failure": "judge", "detail": repr(exc)})
            else:
                grade.update(verdict["scores"])
                row["explanation"] = verdict["explanation"]
                row["judge_model"] = verdict["model"]
                row["judge_usage"] = verdict["usage"]
        trace = [
            {"role": "system", "content": main.SYSTEM_PROMPT},
            {"role": "user", "content": main.build_source_prompt(case["question"], matches)},
            {"role": "assistant", "content": answer},
        ]
        (traces_dir / f"{case['id']}_rep0.json").write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")
        _append(results_path, row)

    if not results_path.exists():
        print(f"No cases were scored; see {errors_path}.")
        return
    rows = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    metric_ids = ["citation_valid", "cites_any", "cites_evidence", "faithfulness", "answers_question", "correct_abstention"]
    summary = summarize(rows, metric_ids)
    (out_dir / "generation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary["metrics"], indent=2))
    print(cost_report(rows))


# First-party prices in USD per million tokens (input, output); cache writes 1.25x input, reads 0.1x input.
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.10, 0.50)}


def _usage_cost(model: str | None, usage: dict | None) -> float:
    if not model or not usage:
        return 0.0
    price = next((v for k, v in PRICES.items() if model.startswith(k)), None)
    if price is None:
        return 0.0
    cin, cout = price
    return (
        usage.get("input_tokens", 0) * cin
        + usage.get("output_tokens", 0) * cout
        + usage.get("cache_creation_input_tokens", 0) * cin * 1.25
        + usage.get("cache_read_input_tokens", 0) * cin * 0.1
    ) / 1_000_000


def cost_report(rows: list[dict]) -> str:
    costs = [_usage_cost(r.get("model"), r.get("usage")) + _usage_cost(r.get("judge_model"), r.get("judge_usage")) for r in rows if r.get("usage")]
    if not costs:
        return "Measured cost: no billed calls recorded yet."
    return (
        f"Measured cost: ${sum(costs):.4f} for {len(costs)} cases "
        f"(${sum(costs) / len(costs):.4f} per case; min ${min(costs):.4f}, max ${max(costs):.4f})."
    )


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variant", default=None, help="results sub-directory name (default: the retriever mode)")
    parser.add_argument("--retriever", choices=["bm25", "hybrid"], default=None, help="retrieval mode (default: NEUROTRIAL_RETRIEVER, else bm25)")
    parser.add_argument("--check", action="store_true", help="exit non-zero if retrieval falls below thresholds.json")
    parser.add_argument("--generate", action="store_true", help="paid: answer every case with the Claude API")
    parser.add_argument("--judge", action="store_true", help="paid: also grade answers with a Claude Opus judge")
    parser.add_argument("--limit", type=int, default=None, help="paid stages: only run the first N unfinished cases (pilot runs)")
    parser.add_argument("--yes", action="store_true", help="skip the paid-run confirmation prompt")
    args = parser.parse_args(argv)

    mode = args.retriever or main_documents.RETRIEVER_MODE
    out_dir = EVAL_DIR / "results" / (args.variant or mode)
    cases = load_cases()
    db = build_corpus_session()
    try:
        rows = run_retrieval(db, cases, mode)
        summary = summarize(rows, RETRIEVAL_METRICS)
        summary["retriever"] = mode
        summary["top_k"] = TOP_K
        write_jsonl(out_dir / "retrieval.jsonl", rows)
        (out_dir / "retrieval_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        write_retrieval_report(out_dir / "retrieval_report.md", rows, summary, mode)
        for metric in RETRIEVAL_METRICS:
            m = summary["metrics"][metric]
            print(f"{metric:18s} {m['mean']:.3f}  (95% CI {m['ci95'][0]:.2f}-{m['ci95'][1]:.2f}, n={m['n']})")

        if args.check:
            failures = check_thresholds(summary)
            if failures:
                print("Retrieval regression:\n  " + "\n  ".join(failures))
                return 1
            print("Retrieval metrics are at or above thresholds.json.")

        if args.generate or args.judge:
            if not args.yes:
                count = min(len(cases), args.limit) if args.limit else len(cases)
                reply = input(f"This calls the Claude API for up to {count} cases{' plus an Opus judge' if args.judge else ''} and is billed. Continue? [y/N] ")
                if reply.strip().lower() != "y":
                    print("Paid stage skipped.")
                    return 0
            run_generation(db, cases, out_dir, judge=args.judge, limit=args.limit)
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
