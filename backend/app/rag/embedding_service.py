import os
from typing import List

import ollama
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings


class EmbeddingService:
    def __init__(self, model: str = "nomic-embed-text"):
        load_dotenv(override=False)

        self.provider = os.getenv("EMBEDDING_PROVIDER", "ollama").strip().lower()

        if self.provider == "gemini":
            if not os.getenv("GOOGLE_API_KEY"):
                raise RuntimeError(
                    "GOOGLE_API_KEY is required when EMBEDDING_PROVIDER=gemini."
                )

            self.model = os.getenv(
                "GEMINI_EMBEDDING_MODEL",
                "models/gemini-embedding-2"
            )

            self.dimensions = int(
                os.getenv("GEMINI_EMBEDDING_DIMENSIONS", "768")
            )

            self.embeddings = GoogleGenerativeAIEmbeddings(
                model=self.model,
                output_dimensionality=self.dimensions,
            )

        elif self.provider == "ollama":
            self.model = model
            self.embeddings = None
            self.dimensions = None

        else:
            raise ValueError(
                f"Unsupported embedding provider: {self.provider}"
            )

        print(
            f"[Embedding Service] Provider: {self.provider}, "
            f"Model: {self.model}"
        )

    def embed_text(self, text: str) -> List[float]:
        if not text.strip():
            raise ValueError("Cannot embed empty text.")

        if self.provider == "gemini":
            return self.embeddings.embed_query(text)

        response = ollama.embeddings(
            model=self.model,
            prompt=text
        )

        return response["embedding"]

    def embed_documents(
        self,
        texts: List[str]
    ) -> List[List[float]]:
        if any(not text.strip() for text in texts):
            raise ValueError("Cannot embed empty documents.")

        if not texts:
            return []

        if self.provider == "gemini":
            return self.embeddings.embed_documents(texts)

        return [
            self.embed_text(text)
            for text in texts
        ]

    def embed_query(self, query: str) -> List[float]:
        return self.embed_text(query)
