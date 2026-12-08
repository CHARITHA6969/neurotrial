# Neurotrial evaluation harness

Neurotrial's job is to answer research questions **only from the sources it retrieved, with citations a reader can check**. This harness measures that in three layers, from free and deterministic to paid and model-graded.

| Layer | What it measures | Cost | Runs in CI |
|---|---|---|---|
| Retrieval | Does the retriever surface the passage that holds the answer? | Free, deterministic | Yes, with regression floors |
| Citation integrity | Does every `[S#]` label map to a retrieved source, and does a cited source actually hold the evidence? | Paid (Claude API generation) | No |
| Answer quality | Is every claim supported by a cited excerpt? Does the app abstain when the sources don't answer the question? | Paid (generation + Claude Opus judge) | No |

## Dataset

- **Corpus:** 8 short synthetic documents in [`corpus/`](corpus/): seven invented neurology trial reports and one safety-monitoring SOP. Every drug, trial ID and number is fictional, and each file says so.
- **Cases:** 27 questions in [`cases.jsonl`](cases.jsonl), listed for review in [`CASES.md`](CASES.md):
  - 12 `lookup`: direct factual questions using the source's own wording
  - 5 `paraphrase`: the same kind of fact asked in lay language ("brain swelling" for ARIA-E), to expose lexical-retrieval limits
  - 4 `multi_doc`: answers that need evidence from two documents
  - 2 `distractor`: questions where a near-identical trial (velorastat phase 2 vs phase 3) is the wrong source
  - 4 `unanswerable`: the corpus doesn't contain the answer, or the question asks for clinical advice

Gold labels are **evidence snippets** (exact text from the source), not chunk IDs, so the eval keeps working if chunk size or overlap changes. A test checks that every snippet appears exactly once in the corpus.

## Metrics

Retrieval, at k = 5 (the `/api/v1/ask` default). A retrieved chunk is relevant if it contains an evidence snippet.

- **evidence_recall**: share of a case's evidence snippets found anywhere in the top 5
- **hit_at_1**: the top-ranked chunk is relevant
- **mrr**: 1 / rank of the first relevant chunk
- **context_precision**: RAGAS-style; mean precision@i over the ranks that hold relevant chunks, so it rewards putting relevant passages first

Generation (paid, deterministic grading):

- **citation_valid**: no `[S#]` label points outside the retrieved set (the API itself rejects these answers with a 502)
- **cites_any**: an answerable question got at least one citation
- **cites_evidence**: at least one cited chunk holds the evidence

Judge (paid, Claude Opus 5.5, structured output; the model under test is Claude Sonnet 5.5, so the judge is a different model):

- **faithfulness**: supported claims / total claims, where "supported" means a cited excerpt states it
- **answers_question**: the answer addresses the question rather than dodging it
- **correct_abstention**: on unanswerable cases, the answer says the sources don't establish it and invents nothing

Means are reported with a seeded 95% bootstrap interval. With 23 answerable cases the interval is wide (roughly ±0.1 to ±0.15), so treat differences smaller than that as noise.

## Retrieval results

Top 5, 23 answerable cases. Per-case output: [`results/bm25/retrieval_report.md`](results/bm25/retrieval_report.md) and [`results/hybrid/retrieval_report.md`](results/hybrid/retrieval_report.md).

| Metric | BM25 (95% CI) | Hybrid (95% CI) |
|---|---|---|
| evidence_recall | 0.91 (0.78-1.00) | **1.00** (1.00-1.00) |
| hit_at_1 | 0.83 (0.65-0.96) | 0.83 (0.65-0.96) |
| mrr | 0.86 (0.71-0.97) | **0.90** (0.80-0.98) |
| context_precision | 0.84 (0.71-0.96) | **0.87** (0.77-0.95) |

| Question type | BM25 recall / MRR | Hybrid recall / MRR |
|---|---|---|
| lookup (12) | 1.00 / 1.00 | 1.00 / 1.00 |
| distractor (2) | 1.00 / 1.00 | 1.00 / 1.00 |
| multi_doc (4) | 1.00 / 0.83 | 1.00 / 0.88 |
| paraphrase (5) | 0.60 / 0.47 | **1.00 / 0.65** |

**How we got here.** The first run measured BM25 alone. It was perfect when a question used the document's own words, but two paraphrased questions ("brain swelling on scans" for ARIA-E, "motor neuron disease" for ALS) retrieved nothing relevant. The hybrid retriever fuses BM25 with a local embedding model (BAAI/bge-small-en-v1.5) using reciprocal rank fusion at the standard k = 60, with no tuning against this eval.

**Per case, hybrid versus BM25:**
- `para-01` and `para-05`: recall 0 → 1 (answer now found at rank 2)
- `multi-02`: MRR 0.33 → 0.50
- `para-03`: MRR 0.33 → 0.25 (still found, one rank lower). This is the one regression.

**How much to trust it.** The recall gain comes from two cases moving from "not found" to "found". With 23 questions the intervals still overlap, so this is good evidence that hybrid fixes the paraphrase failure mode, not a precise estimate of the size of the improvement. Hit@1 is unchanged. The corpus is small and synthetic, and hybrid retrieval is expected to matter more as it grows.

CI checks the hybrid retriever against the floors in [`thresholds.json`](thresholds.json).

The generation and judge layers have not been run yet; their results will be added here after the first paid run.

## Running it

From `backend/`:

```bash
python -m evals.run_eval --retriever hybrid           # retrieval only: free (downloads a 65 MB model on first run)
python -m evals.run_eval --retriever bm25             # the lexical baseline, for comparison
python -m evals.run_eval --retriever hybrid --check   # exit 1 if a metric falls below thresholds.json (CI uses this)
```

Paid stages call the Claude API through the app's own `answer_question` code path, so they exercise the real prompt, retrieval and citation validation:

```bash
pip install -r evals/requirements-judge.txt
ant auth login                      # or set ANTHROPIC_API_KEY
python -m evals.run_eval --generate --judge
```

The command asks for confirmation before making any paid call. Results go to `results/<variant>/`:

- `generation.jsonl`: one row per case, with the answer, grades, served model and token usage
- `traces/<id>_rep0.json`: the full prompt and answer for each case
- `errors.jsonl`: harness failures, kept separate so a timeout or API error is never scored as a wrong answer

Reruns resume where they stopped. Results are written to `results/<retriever>/` by default; use `--variant <name>` to keep a change's results separate.

## Design choices

- **The eval runs the real code.** Documents go through the upload endpoint (extraction, chunking, SHA-256), and questions go through the same retrieval and citation checks as `/api/v1/ask`.
- **Failures are classified, not zeroed.** An invented citation is a graded model failure. A rejected API call, a timeout or a different served model is a harness error recorded in `errors.jsonl`.
- **The judge is strict and sandboxed.** Its prompt treats the question, excerpts and answer as untrusted data, it returns a JSON-schema verdict rather than free text, and a refusal, truncation or different served model is recorded as an error, never as a score.
- **The grader is itself tested.** [`tests/test_eval_harness.py`](../tests/test_eval_harness.py) feeds oracle and null inputs through the metrics, checks citation and error classification against a fake provider, and checks how judge verdicts map to scores.

## Limitations

- The corpus is small and synthetic, written by the project author, so these numbers say nothing about performance on real trial literature.
- Lexical overlap between questions and sources is higher than in real use for the `lookup` cases, which is why they score perfectly.
- Judge scores depend on the judge model and should be spot-checked by hand against `traces/` before anyone relies on them.
