from pathlib import Path

from app.rag.embedding_service import EmbeddingService
from app.rag.ingestion import IngestionPipeline


def test_ingestion_pipeline_creates_records(monkeypatch, tmp_path):
    document = tmp_path / "sample_policy.txt"
    document.write_text(
        "Employees receive 20 days of paid leave every year.\n"
        "Leave requests must be submitted to the manager in advance.",
        encoding="utf-8",
    )

    calls = {"texts": None}

    def fake_embed_documents(self, texts):
        calls["texts"] = texts
        return [[0.1] * 768 for _ in texts]

    monkeypatch.setattr(
        EmbeddingService,
        "embed_documents",
        fake_embed_documents,
    )

    pipeline = IngestionPipeline()
    document_id = "test-document-123"
    original_name = "sample_policy.txt"

    records = pipeline.ingest_file(
        str(document),
        document_id=document_id,
        original_name=original_name,
    )

    assert records
    assert calls["texts"] is not None
    assert len(records) == len(calls["texts"])

    for record in records:
        assert record["text"].strip()
        assert record["metadata"]["source"]
        assert record["metadata"]["document_id"] == document_id
        assert record["metadata"]["source"] == original_name
        assert len(record["embedding"]) == 768

    assert records[0]["text"] == calls["texts"][0]
