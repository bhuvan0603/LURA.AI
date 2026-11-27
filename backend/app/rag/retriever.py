

from typing import Any, Dict, List

from app.db.vector_store import VectorStore
from app.rag.embedding_service import EmbeddingService


class Retriever:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        max_distance: float = 0.40
    ) -> List[Dict[str, Any]]:

        if not query.strip():
            raise ValueError("Search query cannot be empty.")

        query_embedding = self.embedding_service.embed_query(query)

        results = self.vector_store.search(
            query_embedding=query_embedding,
            n_results=top_k
        )

        retrieved_documents = []

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for document, metadata, distance in zip(
            documents, metadatas, distances
        ):
            if distance <= max_distance:
                retrieved_documents.append({
                    "text": document,
                    "metadata": metadata,
                    "distance": distance
                })

        return retrieved_documents
