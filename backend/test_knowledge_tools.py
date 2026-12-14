import pytest

from app.tools.knowledge_tools import (
    calculator,
    safe_calculate,
    search_company_documents,
)


def test_calculator_evaluates_arithmetic():
    result = calculator.invoke({
        "expression": "250 * 4 + 100"
    })
    assert result == "Calculation result: 1100"


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("10 + 5", 15),
        ("20 - 8", 12),
        ("6 * 7", 42),
        ("100 / 4", 25),
        ("17 // 5", 3),
        ("17 % 5", 2),
        ("2 ** 3", 8),
        ("-(10 + 5)", -15),
    ],
)
def test_safe_calculate_supports_arithmetic(expression, expected):
    assert safe_calculate(expression) == expected


def test_calculator_rejects_unsafe_expression():
    result = calculator.invoke({
        "expression": "__import__('os').system('dir')"
    })
    assert result.startswith("Calculation error:")


def test_calculator_handles_division_by_zero():
    result = calculator.invoke({
        "expression": "10 / 0"
    })
    assert result == (
        "Calculation error: Division by zero is not allowed."
    )


def test_calculator_rejects_empty_expression():
    result = calculator.invoke({"expression": "   "})
    assert result == "Calculation error: Expression cannot be empty."


def test_document_search_returns_relevant_passages(monkeypatch):
    calls = {}

    class FakeRetriever:
        def __init__(self):
            calls["initialized"] = True

        def retrieve(self, query, top_k, max_distance):
            calls["query"] = query
            calls["top_k"] = top_k
            calls["max_distance"] = max_distance

            return [
                {
                    "text": "Employees receive 20 days of paid leave every year.",
                    "metadata": {
                        "source": "company_policy.txt",
                        "page": 1,
                    },
                },
                {
                    "text": "Leave requests must be submitted in advance.",
                    "metadata": {
                        "source": "company_policy.txt",
                        "page": 2,
                    },
                },
            ]

    monkeypatch.setattr(
        "app.tools.knowledge_tools.Retriever",
        FakeRetriever,
    )

    result = search_company_documents.invoke({
        "query": "How many paid leaves do employees receive each year?"
    })

    assert calls["initialized"] is True
    assert calls["query"] == (
        "How many paid leaves do employees receive each year?"
    )
    assert calls["top_k"] == 20
    assert calls["max_distance"] == 0.40
    assert "20 days of paid leave" in result
    assert "company_policy.txt" in result
    assert "Page: 1" in result
    assert "Leave requests must be submitted in advance." in result
