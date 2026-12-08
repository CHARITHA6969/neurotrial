from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.documents import (
    RRF_K,
    Base,
    ChunkEmbedding,
    DocumentChunk,
    SourceDocument,
    _fuse,
    retrieve_chunks,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    yield session
    session.close()
    engine.dispose()


def add_document(db, filename, *texts):
    document = SourceDocument(
        filename=filename,
        content_type="text/plain",
        sha256=filename[0] * 64,
        chunks=[DocumentChunk(chunk_index=i, text=t) for i, t in enumerate(texts)],
    )
    db.add(document)
    db.commit()
    return document


def test_hybrid_finds_a_passage_that_shares_no_words_with_the_question(db):
    add_document(db, "edema.txt", "Edema was seen on scans in carriers.")
    add_document(db, "other.txt", "Participants reported brain fog and fatigue.")

    question = "Which group had swelling?"
    assert all(r["filename"] != "edema.txt" for r in retrieve_chunks(db, question, mode="bm25"))

    hybrid = retrieve_chunks(db, question, mode="hybrid")
    assert hybrid[0]["filename"] == "edema.txt"


def test_hybrid_keeps_exact_lexical_matches_on_top(db):
    add_document(db, "a.txt", "Somnolence was reported by 24% of participants on 50 mg.")
    add_document(db, "b.txt", "Injection site reactions occurred in 13% of participants.")

    results = retrieve_chunks(db, "How common was somnolence on 50 mg?", mode="hybrid")
    assert results[0]["filename"] == "a.txt"
    assert [r["citation_id"] for r in results] == ["S1", "S2"]


def test_embeddings_are_stored_once_and_reused(db, fake_embeddings):
    add_document(db, "a.txt", "Edema was seen on scans.", "Somnolence was common.")

    retrieve_chunks(db, "edema on scans", mode="hybrid")
    retrieve_chunks(db, "somnolence", mode="hybrid")

    assert fake_embeddings.passage_calls == 1
    assert len(db.scalars(select(ChunkEmbedding)).all()) == 2


def test_hybrid_respects_document_filters(db):
    kept = add_document(db, "kept.txt", "Edema was seen on scans.")
    add_document(db, "excluded.txt", "Edema was seen on scans in every participant.")

    results = retrieve_chunks(db, "edema scans", document_ids=[kept.id], mode="hybrid")
    assert [r["filename"] for r in results] == ["kept.txt"]


def test_reciprocal_rank_fusion_scores():
    def item(chunk_id):
        return (0.0, SimpleNamespace(id=chunk_id, document_id=1, chunk_index=chunk_id), SimpleNamespace(id=1))

    fused = _fuse([[item(1), item(2)], [item(2), item(3)]])
    scores = {chunk.id: score for score, chunk, _doc in fused}

    assert [chunk.id for _score, chunk, _doc in fused] == [2, 1, 3]
    assert scores[2] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert scores[1] == pytest.approx(1 / (RRF_K + 1))


def test_unknown_retriever_mode_is_rejected(db):
    with pytest.raises(ValueError):
        retrieve_chunks(db, "edema", mode="semantic-magic")
