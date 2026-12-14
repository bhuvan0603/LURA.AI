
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
        original_name: str,
    ) -> List[Dict[str, Any]]:

        print(f"Loading document: {original_name}")

        # Step 1: Extract text and split into chunks.
        chunks = self.document_loader.load_and_split(file_path)

        if not chunks:
            raise ValueError(
                "No readable text was extracted from the uploaded document."
            )

        print(f"Generated {len(chunks)} chunks")

        # Step 2: Generate embeddings.
        texts = [chunk["text"] for chunk in chunks]

        embeddings = self.embedding_service.embed_documents(texts)

        if not embeddings or len(embeddings) != len(chunks):
            raise ValueError(
                "Embedding generation failed or returned an incomplete result."
            )

        # Step 3: Prepare vector records.
        records = []

        for chunk, embedding in zip(chunks, embeddings):
            metadata = chunk["metadata"].copy()

            metadata["source"] = original_name
            metadata["document_id"] = document_id

            records.append(
                {
                    "text": chunk["text"],
                    "metadata": metadata,
                    "embedding": embedding,
                }
            )

        print(
            f"Document ingestion completed: "
            f"{len(records)} records created."
        )

        return records
