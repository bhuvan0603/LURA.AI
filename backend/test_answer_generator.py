from app.rag.answer_generator import AnswerGenerator


def test_answer_generator_handles_no_documents():
    generator = AnswerGenerator.__new__(AnswerGenerator)

    result = generator.generate_from_documents(
        "How many leave days?",
        [],
    )

    assert "could not find relevant information" in result


def test_answer_generator_uses_document_context(monkeypatch):
    generator = AnswerGenerator.__new__(AnswerGenerator)
    generator.model = "test-model"

    calls = {}

    def fake_chat(model, messages):
        calls["model"] = model
        calls["prompt"] = messages[0]["content"]
        return {
            "message": {
                "content": "Employees receive 20 days of paid leave."
            }
        }

    monkeypatch.setattr(
        "app.rag.answer_generator.ollama.chat",
        fake_chat,
    )

    documents = [
        {"text": "Employees receive 20 days of paid leave."}
    ]

    answer = generator.generate_from_documents(
        "How many leave days?",
        documents,
    )

    assert answer == "Employees receive 20 days of paid leave."
    assert calls["model"] == "test-model"
    assert "20 days of paid leave" in calls["prompt"]
    assert "How many leave days?" in calls["prompt"]
    assert "ONLY the provided context" in calls["prompt"]


def test_generate_answer_returns_source_citations(monkeypatch):
    generator = AnswerGenerator.__new__(AnswerGenerator)

    documents = [
        {
            "text": "Employees receive 20 days of paid leave.",
            "metadata": {"source": "company_policy.txt"},
            "distance": 0.21,
        }
    ]

    class FakeRetriever:
        def retrieve(self, query, top_k):
            assert query == "How many leave days?"
            assert top_k == 3
            return documents

    generator.retriever = FakeRetriever()

    monkeypatch.setattr(
        generator,
        "generate_from_documents",
        lambda question, docs: "Employees receive 20 days of paid leave.",
    )

    result = generator.generate_answer("How many leave days?")

    assert result["answer"] == "Employees receive 20 days of paid leave."
    assert len(result["sources"]) == 1
    assert result["sources"][0]["source"] == "company_policy.txt"
    assert result["sources"][0]["distance"] == 0.21
    assert result["sources"][0]["content"] == documents[0]["text"]
