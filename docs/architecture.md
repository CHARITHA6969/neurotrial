# Neurotrial architecture

Neurotrial is a single-user research prototype for source-document ingestion and source-aware LLM-assisted analysis.

## System context

```mermaid
flowchart TD
    User[Researcher] --> UI[React workspace]
    UI --> API[FastAPI]
    API --> INGEST[Document ingestion]
    INGEST --> EXTRACT[PDF / TXT / Markdown extraction]
    EXTRACT --> CHUNK[Chunking + SHA-256 fingerprint]
    CHUNK --> DB[(SQLAlchemy database)]
    UI --> ASK[Question endpoint]
    ASK --> RETRIEVE[Hybrid retrieval: BM25 + embeddings, RRF]
    DB --> RETRIEVE
    RETRIEVE --> PROMPT[Source-limited prompt]
    PROMPT --> LLM[Server-side Anthropic API]
    LLM --> VALIDATE[Source-label validation]
    VALIDATE --> UI
```

## Ingestion flow

1. The API accepts PDF, TXT, and Markdown uploads with an 8 MB size ceiling.
2. The filename is reduced to its basename before persistence.
3. PDF text is extracted with pypdf; text documents must be UTF-8.
4. Text is normalized and divided into overlapping chunks.
5. The source document and its chunks are persisted with a SHA-256 fingerprint.

## Question-answering flow

1. The researcher submits a question and optional document IDs.
2. The hybrid retriever ranks candidate chunks twice: with a BM25-style lexical score (stop words filtered, inverse document frequency, passage-length normalization) and by cosine similarity to a local embedding of the question. Chunk embeddings are computed once and stored in `chunk_embeddings`. The two rankings are merged with reciprocal rank fusion.
3. The API constructs a prompt containing retrieved excerpts and explicit source labels.
4. The server calls the configured Anthropic API; provider credentials remain server-side.
5. The API checks that any generated `[S#]` label maps to one of the retrieved excerpts.
6. The response includes the answer and source metadata with excerpts.

## Retrieval and citation boundaries

Lexical BM25 alone missed paraphrased questions in the eval (0.60 recall on that category). Fusing it with dense embeddings raised paraphrase recall to 1.00 while keeping exact-term matches on top. Similarity search is brute force, which is fine for a prototype but not for a large corpus.

Checking citation labels prevents fabricated source IDs. It does not prove that a cited passage entails a claim or that every claim is properly cited. Those require a curated evaluation set and human review.

## Security and research boundaries

- The API key must be configured only in the backend environment.
- The current document service has no user authentication or per-user document ownership.
- Do not upload patient-identifiable or confidential data.
- Rate limits, malware scanning, private object storage, access isolation, audit logging, a vector index, and human-reviewed citation-entailment evaluation remain future work.
- This is a research prototype, not clinical decision support.
