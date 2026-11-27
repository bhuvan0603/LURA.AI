from app.tools.knowledge_tools import search_company_documents


def test_lor_search_asks_for_clarification_when_multiple_letters_exist(
    monkeypatch,
):
    class FakeCollection:
        def get(self, where, include):
            assert where == {"source": "recommendations.pdf"}
            return {
                "ids": ["letter_0", "letter_1", "letter_2"],
                "documents": [
                    "LETTER OF RECOMMENDATION\nDr. K. L. S. Sireesha recommends the student.",
                    "LETTER OF RECOMMENDATION\nProf. Dr. Kishan recommends the student.",
                    "LETTER OF RECOMMENDATION\nPallavi recommends the student.",
                ],
                "metadatas": [
                    {"source": "recommendations.pdf", "page": 1},
                    {"source": "recommendations.pdf", "page": 2},
                    {"source": "recommendations.pdf", "page": 3},
                ],
            }

    class FakeVectorStore:
        def __init__(self):
            self.collection = FakeCollection()

        def get_by_source(self, source):
            return self.collection.get(
                where={"source": source},
                include=["documents", "metadatas"],
            )

    class FakeRetriever:
        def __init__(self):
            self.vector_store = FakeVectorStore()

        def retrieve(self, query, top_k, max_distance):
            return [
                {
                    "text": "Recommendation letters",
                    "metadata": {"source": "recommendations.pdf"},
                }
            ]

    monkeypatch.setattr(
        "app.tools.knowledge_tools.Retriever",
        FakeRetriever,
    )

    result = search_company_documents.invoke({
        "query": "Summarize my uploaded LOR and explain its important points."
    })

    assert "multiple separate recommendation letters" in result
    assert "Which letter would you like me to summarize?" in result
    assert "Dr. K. L. S. Sireesha" in result
    assert "Prof. Dr. Kishan" in result
    assert "Pallavi" in result
