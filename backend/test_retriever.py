import pytest

from app.rag.retriever import Retriever


def test_retriever_filters_results_by_distance(monkeypatch):
    calls = {}

    class FakeEmbeddingService:
        def embed_query(self, query):
            calls["query"] = query
            return [0.1] * 768

    class FakeVectorStore:
        def search(self, query_embedding, n_results):
            calls["query_embedding"] = query_embedding
            calls["n_results"] = n_results

            return {
                "documents": [[
                    "Relevant leave policy",
                    "Relevant work policy",
                    "Irrelevant document",
                ]],
                "metadatas": [[
                    {"source": "leave.txt"},
                    {"source": "work.txt"},
                    {"source": "other.txt"},
                ]],
                "distances": [[0.20, 0.40, 0.41]],
            }

    monkeypatch.setattr(
        "app.rag.retriever.EmbeddingService",
        FakeEmbeddingService,
    )
    monkeypatch.setattr(
        "app.rag.retriever.VectorStore",
        FakeVectorStore,
    )

    retriever = Retriever()
    results = retriever.retrieve(
        query="How many paid leave days?",
        top_k=3,
        max_distance=0.40,
    )

    assert len(results) == 2
    assert results[0]["text"] == "Relevant leave policy"
    assert results[1]["text"] == "Relevant work policy"
    assert results[1]["distance"] == 0.40
    assert calls["query"] == "How many paid leave days?"
    assert calls["n_results"] == 3
    assert len(calls["query_embedding"]) == 768


def test_retriever_rejects_empty_query():
    retriever = Retriever.__new__(Retriever)

    with pytest.raises(ValueError, match="Search query cannot be empty"):
        retriever.retrieve("   ")
