import pytest

from app.rag.embedding_service import EmbeddingService


def test_gemini_embedding_service(monkeypatch):
    service = EmbeddingService()

    assert service.provider == "gemini"
    assert service.dimensions == 768

    expected_vector = [0.1] * service.dimensions
    calls = {"query": 0, "documents": 0}

    def fake_embed_query(self, text):
        calls["query"] += 1
        return expected_vector

    def fake_embed_documents(self, texts):
        calls["documents"] += 1
        return [expected_vector for _ in texts]

    monkeypatch.setattr(
        type(service.embeddings), "embed_query", fake_embed_query
    )
    monkeypatch.setattr(
        type(service.embeddings), "embed_documents", fake_embed_documents
    )

    text_embedding = service.embed_text("Company leave policy")
    query_embedding = service.embed_query("How many leave days?")
    document_embeddings = service.embed_documents(
        ["Company leave policy", "Employee benefits"]
    )

    assert len(text_embedding) == 768
    assert len(query_embedding) == 768
    assert len(document_embeddings) == 2
    assert all(len(vector) == 768 for vector in document_embeddings)

    assert calls["query"] == 2
    assert calls["documents"] == 1


def test_embedding_service_rejects_empty_text():
    service = EmbeddingService()

    with pytest.raises(ValueError):
        service.embed_text("   ")
