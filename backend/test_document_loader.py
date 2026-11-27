from pathlib import Path

from app.rag.document_loader import DocumentLoader


def test_document_loader_splits_company_policy():
    file_path = Path("data/sample_documents/company_policy.txt")

    assert file_path.is_file(), f"Sample document not found: {file_path}"

    loader = DocumentLoader(
        chunk_size=800,
        chunk_overlap=120,
    )

    chunks = loader.load_and_split(str(file_path))

    assert chunks, "Document loader returned no chunks"

    for chunk in chunks:
        assert chunk["text"].strip(), "Chunk contains empty text"
        assert chunk["metadata"].get("source"), "Chunk is missing source metadata"
