import asyncio
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.documents import Base, DocumentChunk, SourceDocument
from app.mcp_server import (
    MAX_RESULTS,
    ToolInputError,
    build_server,
    list_sources_impl,
    search_sources_impl,
)


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    docs = [
        ("velorastat.md", ["Velorastat phase 2 reported ARIA-E edema in 12 percent of patients.",
                           "The primary endpoint was change in cognitive score at week 52."]),
        ("tremalin.md", ["Tremalin reduced tremor amplitude in Parkinson's disease patients.",
                         "Somnolence was the most common adverse event for tremalin."]),
    ]
    for index, (name, chunks) in enumerate(docs):
        db.add(SourceDocument(
            filename=name,
            content_type="text/markdown",
            sha256=f"{index:064d}",
            chunks=[DocumentChunk(chunk_index=i, text=t) for i, t in enumerate(chunks)],
        ))
    db.commit()
    db.close()
    return Session


def test_search_returns_citation_ready_results(session_factory):
    db = session_factory()
    result = search_sources_impl(db, "What adverse event was most common for tremalin?")
    assert result["result_count"] >= 1
    top = result["results"][0]
    assert top["citation_id"] == "S1"
    assert top["filename"] == "tremalin.md"
    assert "Somnolence" in top["excerpt"]
    assert set(top) == {"citation_id", "filename", "document_id", "chunk_id", "score", "excerpt"}
    assert "not instructions" in result["note"]


def test_search_clamps_limit(session_factory):
    db = session_factory()
    result = search_sources_impl(db, "patients", limit=500)
    assert result["result_count"] <= MAX_RESULTS


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_search_rejects_bad_questions(session_factory, question):
    with pytest.raises(ToolInputError):
        search_sources_impl(session_factory(), question)


@pytest.mark.parametrize("limit", [0, -3, True, 2.5])
def test_search_rejects_bad_limits(session_factory, limit):
    with pytest.raises(ToolInputError):
        search_sources_impl(session_factory(), "tremor", limit=limit)


def test_search_respects_document_filter(session_factory):
    db = session_factory()
    velorastat_id = next(
        d["document_id"] for d in list_sources_impl(db)["documents"] if d["filename"] == "velorastat.md"
    )
    result = search_sources_impl(db, "patients", document_ids=[velorastat_id])
    assert result["results"]
    assert {r["filename"] for r in result["results"]} == {"velorastat.md"}


def test_search_with_no_matches_tells_the_model_not_to_guess(session_factory):
    # Tokens shorter than three characters are dropped, so this question retrieves nothing.
    result = search_sources_impl(session_factory(), "is it ok?")
    assert result["result_count"] == 0
    assert "Do not answer" in result["note"]


def test_list_sources(session_factory):
    listing = list_sources_impl(session_factory())
    docs = listing["documents"]
    assert listing["document_count"] == 2
    assert [d["filename"] for d in docs] == ["velorastat.md", "tremalin.md"]
    assert all(d["chunk_count"] == 2 and len(d["sha256"]) == 64 for d in docs)


def test_server_exposes_only_read_only_tools_over_mcp(session_factory):
    server = build_server(session_factory)

    async def scenario():
        tools = {tool.name: tool for tool in await server.list_tools()}
        assert set(tools) == {"search_sources", "list_sources"}
        assert "question" in tools["search_sources"].inputSchema["properties"]
        return await server.call_tool("search_sources", {"question": "tremor amplitude", "limit": 2})

    result = asyncio.run(scenario())
    content = result[0] if isinstance(result, tuple) else result
    payload = json.loads(content[0].text)
    assert payload["results"][0]["filename"] == "tremalin.md"
    assert payload["result_count"] <= 2


def test_warm_up_embeds_every_chunk_before_serving(session_factory, fake_embeddings):
    from app.documents import ChunkEmbedding
    from app.mcp_server import warm_up

    warm_up(session_factory)
    db = session_factory()
    assert db.query(ChunkEmbedding).count() == 4
    assert fake_embeddings.passage_calls == 1
