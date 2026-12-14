from app.tools.knowledge_tools import search_company_documents


def test_document_tool_searches_healthcare_project(monkeypatch):
    question = (
        "Explain Enhanced Fall and Tremor Detection in Healthcare "
        "Using Deep Learning and Threshold-Based Anomaly Alerts."
    )

    calls = {}

    class FakeRetriever:
        def retrieve(self, query, top_k, max_distance):
            calls["query"] = query
            calls["top_k"] = top_k
            calls["max_distance"] = max_distance

            return [
                {
                    "text": (
                        "The project uses deep learning for fall "
                        "and tremor detection in healthcare. "
                        "Threshold-based anomaly alerts notify "
                        "caregivers when abnormal activity is detected."
                    ),
                    "metadata": {
                        "source": "healthcare_project.pdf",
                        "page": 3,
                    },
                }
            ]

    monkeypatch.setattr(
        "app.tools.knowledge_tools.Retriever",
        FakeRetriever,
    )

    result = search_company_documents.invoke({
        "query": question
    })

    assert calls["query"] == question
    assert calls["top_k"] == 20
    assert calls["max_distance"] == 0.40
    assert "deep learning" in result.lower()
    assert "fall and tremor detection" in result.lower()
    assert "threshold-based anomaly alerts" in result.lower()
    assert "healthcare_project.pdf" in result
    assert "Page: 3" in result
