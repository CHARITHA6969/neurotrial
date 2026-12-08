import math
import os
import re
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, LargeBinary, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.getenv("NEUROTRIAL_DATABASE_URL", "sqlite:///./neurotrial.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentChunk.chunk_index"
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    document: Mapped[SourceDocument] = relationship(back_populates="chunks")


class ChunkEmbedding(Base):
    """Dense vector for a chunk, kept in its own table so existing databases need no migration."""

    __tablename__ = "chunk_embeddings"

    chunk_id: Mapped[int] = mapped_column(ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    vector: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


RETRIEVER_MODE = os.getenv("NEUROTRIAL_RETRIEVER", "hybrid")
RRF_K = 60  # reciprocal-rank-fusion constant from Cormack et al. (2009)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def split_into_chunks(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + size, len(normalized))
        if end < len(normalized):
            boundary = normalized.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return chunks


# A compact stop-word list keeps frequent grammatical words from dominating retrieval.
_STOP_WORDS = {
    "about", "after", "again", "against", "also", "and", "are", "because", "been", "before",
    "being", "between", "both", "but", "can", "could", "did", "does", "doing", "down",
    "during", "each", "few", "for", "from", "further", "had", "has", "have", "having",
    "her", "here", "hers", "him", "his", "how", "into", "its", "itself", "just", "more",
    "most", "must", "not", "now", "off", "once", "only", "other", "our", "out", "over",
    "same", "she", "should", "some", "such", "than", "that", "the", "their", "theirs", "them",
    "then", "there", "these", "they", "this", "those", "through", "too", "under", "until",
    "very", "was", "were", "what", "when", "where", "which", "while", "who", "whom",
    "why", "will", "with", "would", "you", "your",
}
_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]{3,}")


def _tokenize(text: str) -> list[str]:
    return [
        token.lower()
        for token in _TOKEN_PATTERN.findall(text)
        if token.lower() not in _STOP_WORDS
    ]


def _bm25_rank(tokenized_rows, query_terms):
    """Return (score, chunk, document) for every chunk with a positive BM25 score, best first."""
    document_frequency: Counter[str] = Counter()
    total_length = 0
    for _chunk, _document, frequencies, length in tokenized_rows:
        document_frequency.update(set(frequencies))
        total_length += length

    corpus_size = len(tokenized_rows)
    average_length = total_length / corpus_size if corpus_size else 0
    if average_length <= 0:
        return []

    # Standard BM25 tuning defaults; kept fixed for reproducible baseline behaviour.
    k1 = 1.5
    b = 0.75
    scored = []
    for chunk, document, frequencies, document_length in tokenized_rows:
        score = 0.0
        for term in query_terms:
            term_frequency = frequencies.get(term, 0)
            if not term_frequency:
                continue
            doc_frequency = document_frequency[term]
            inverse_document_frequency = math.log(
                1 + (corpus_size - doc_frequency + 0.5) / (doc_frequency + 0.5)
            )
            denominator = term_frequency + k1 * (
                1 - b + b * document_length / average_length
            )
            score += inverse_document_frequency * (
                term_frequency * (k1 + 1) / denominator
            )
        if score > 0:
            scored.append((score, chunk, document))

    scored.sort(key=lambda item: (-item[0], item[1].document_id, item[1].chunk_index))
    return scored


def _dense_rank(db, rows, question):
    """Return (cosine, chunk, document) for every chunk, best first, embedding any chunk not yet stored."""
    from app import embeddings

    model_name = embeddings.EMBEDDING_MODEL
    chunk_ids = [chunk.id for chunk, _document in rows]
    stored = {
        item.chunk_id: embeddings.from_bytes(item.vector)
        for item in db.scalars(
            select(ChunkEmbedding).where(
                ChunkEmbedding.chunk_id.in_(chunk_ids), ChunkEmbedding.model == model_name
            )
        )
    }
    missing = [(chunk, document) for chunk, document in rows if chunk.id not in stored]
    if missing:
        vectors = embeddings.embed_passages([chunk.text for chunk, _document in missing])
        for (chunk, _document), vector in zip(missing, vectors):
            stored[chunk.id] = vector
            db.merge(ChunkEmbedding(chunk_id=chunk.id, model=model_name, vector=embeddings.to_bytes(vector)))
        db.commit()

    query_vector = embeddings.embed_query(question)
    scored = [(float(stored[chunk.id] @ query_vector), chunk, document) for chunk, document in rows]
    scored.sort(key=lambda item: (-item[0], item[1].document_id, item[1].chunk_index))
    return scored


def _fuse(rankings):
    """Reciprocal rank fusion: sum 1 / (RRF_K + rank) across rankings."""
    fused = {}
    for ranking in rankings:
        for rank, (_score, chunk, document) in enumerate(ranking, start=1):
            entry = fused.setdefault(chunk.id, [0.0, chunk, document])
            entry[0] += 1.0 / (RRF_K + rank)
    ordered = sorted(fused.values(), key=lambda item: (-item[0], item[1].document_id, item[1].chunk_index))
    return [(score, chunk, document) for score, chunk, document in ordered]


def retrieve_chunks(
    db,
    question: str,
    document_ids: list[int] | None = None,
    limit: int = 5,
    mode: str | None = None,
):
    """Rank chunks for a question.

    ``bm25`` is a transparent lexical baseline. ``hybrid`` fuses the BM25 ranking with a
    dense-embedding ranking using reciprocal rank fusion, so paraphrased questions can
    still find passages that share few words with them. The mode defaults to the
    NEUROTRIAL_RETRIEVER environment variable.
    """
    mode = mode or RETRIEVER_MODE
    if mode not in {"bm25", "hybrid"}:
        raise ValueError(f"Unknown retriever mode: {mode}")
    if limit <= 0:
        return []

    query_terms = set(_tokenize(question))
    if not query_terms:
        return []

    statement = select(DocumentChunk, SourceDocument).join(SourceDocument)
    if document_ids is not None:
        if not document_ids:
            return []
        statement = statement.where(SourceDocument.id.in_(document_ids))

    rows = db.execute(statement).all()
    if not rows:
        return []

    tokenized_rows = []
    for chunk, document in rows:
        frequencies = Counter(_tokenize(chunk.text))
        tokenized_rows.append((chunk, document, frequencies, sum(frequencies.values())))

    ranking = _bm25_rank(tokenized_rows, query_terms)
    if mode == "hybrid":
        ranking = _fuse([ranking, _dense_rank(db, rows, question)])

    return [
        {
            "citation_id": f"S{index + 1}",
            "document_id": document.id,
            "filename": document.filename,
            "chunk_id": chunk.id,
            "text": chunk.text,
            "score": score,
        }
        for index, (score, chunk, document) in enumerate(ranking[:limit])
    ]
