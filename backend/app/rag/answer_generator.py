


import ollama

from app.rag.retriever import Retriever


class AnswerGenerator:
    def __init__(self, model: str = "qwen2.5:3b"):
        self.model = model
        self.retriever = Retriever()

    def generate_from_documents(self, question: str, documents: list) -> str:

        if not documents:
            return "I could not find relevant information in the company documents."

        context = "\n\n".join(
            document["text"] for document in documents
        )

        prompt = f"""
You are an enterprise knowledge assistant.

Answer the question using ONLY the provided context.

If the answer is unavailable, clearly say you do not have enough information.
Do not invent facts.

Context:
{context}

Question:
{question}

Answer:
"""

        response = ollama.chat(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        return response["message"]["content"]

    def generate_answer(self, question: str) -> dict:

        documents = self.retriever.retrieve(
            query=question,
            top_k=3
        )

        answer = self.generate_from_documents(
            question,
            documents
        )

        sources = [
            {
                "source": document["metadata"]["source"],
                "content": document["text"],
                "distance": document["distance"]
            }
            for document in documents
        ]

        return {
            "answer": answer,
            "sources": sources
        }
