import pytest

from app.rag.retriever import Retriever


@pytest.mark.parametrize(
    "question, expected_source, expected_content",
    [
        (
            "What does the Letter of Recommendation say about Bhuvanendra?",
            "recommendation.pdf",
            "The recommender describes Bhuvanendra as a dedicated student.",
        ),
        (
            "Explain Enhanced Fall and Tremor Detection in Healthcare Using Deep Learning and Threshold-Based Anomaly Alerts.",
            "healthcare_project.pdf",
            "The project uses deep learning for fall and tremor detection.",
        ),
    ],
)
def test_uploaded_document_search(
    monkeypatch,
    question,
    expected_source,
    expected_content,
):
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
                "documents": [[expected_content]],
                "metadatas": [[{
                    "source": expected_source,
                    "page": 1,
                }]],
                "distances": [[0.25]],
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
        query=question,
        top_k=10,
        max_distance=0.40,
    )

    assert calls["query"] == question
    assert calls["n_results"] == 10
    assert len(calls["query_embedding"]) == 768

    assert len(results) == 1
    assert results[0]["text"] == expected_content
    assert results[0]["metadata"]["source"] == expected_source
    assert results[0]["metadata"]["page"] == 1
    assert results[0]["distance"] == 0.25
