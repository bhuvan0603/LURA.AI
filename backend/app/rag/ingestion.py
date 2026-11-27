
from pathlib import Path
from typing import Any, Dict, List

from app.rag.document_loader import DocumentLoader
from app.rag.embedding_service import EmbeddingService


class IngestionPipeline:
    def __init__(self):
        self.document_loader = DocumentLoader()
        self.embedding_service = EmbeddingService()

    def ingest_file(
        self,
        file_path: str,
        document_id: str,
        original_name: str
    ) -> List[Dict[str, Any]]:

        print(f"Loading document: {file_path}")

        chunks = self.document_loader.load_and_split(file_path)

        print(f"Generated {len(chunks)} chunks")

        texts = [chunk["text"] for chunk in chunks]

        embeddings = self.embedding_service.embed_documents(texts)

        records = []

        for chunk, embedding in zip(chunks, embeddings):

            metadata = chunk["metadata"].copy()

            metadata["source"] = original_name
            metadata["document_id"] = document_id

            records.append({
                "text": chunk["text"],
                "metadata": metadata,
                "embedding": embedding
            })

        print("Document embedding completed!")

        return records
