import pytest

from app.tools import web_tools


def test_web_search_formats_and_deduplicates_results(monkeypatch):
    calls = {}

    def fake_perform_search(query, max_results):
        calls["query"] = query
        calls["max_results"] = max_results
        return [
            {
                "title": "Agentic AI Developments",
                "href": "https://example.com/article",
                "body": "Recent developments in Agentic AI.",
            },
            {
                "title": "Duplicate Article",
                "href": "https://example.com/article",
                "body": "Duplicate result.",
            },
            {
                "title": "Advertisement",
                "href": "https://www.bing.com/aclick?test=1",
                "body": "Advertisement redirect.",
            },
            {
                "title": "Second Article",
                "href": "https://example.com/second",
                "body": "Another useful article.",
            },
        ]

    monkeypatch.setattr(
        web_tools,
        "perform_search",
        fake_perform_search,
    )

    result = web_tools.web_search.invoke({
        "query": "  Latest developments in Agentic AI  "
    })

    assert calls["query"] == "Latest developments in Agentic AI"
    assert calls["max_results"] == 5
    assert "Agentic AI Developments" in result
    assert "https://example.com/article" in result
    assert "Second Article" in result
    assert "Duplicate Article" not in result
    assert "bing.com/aclick" not in result


def test_web_search_handles_empty_query():
    result = web_tools.web_search.invoke({"query": "   "})
    assert result == "Please provide a search query."


def test_web_search_handles_provider_failure(monkeypatch):
    def fake_perform_search(query, max_results):
        raise RuntimeError("All search backends failed.")

    monkeypatch.setattr(
        web_tools,
        "perform_search",
        fake_perform_search,
    )

    result = web_tools.web_search.invoke({
        "query": "Latest AI developments"
    })

    assert result == (
        "Internet search is temporarily unavailable. "
        "Please try again shortly."
    )


def test_perform_search_retries_next_backend(monkeypatch):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout):
            assert timeout == 20

        def text(self, query, max_results, backend):
            calls.append(backend)
            if backend == "auto":
                raise RuntimeError("Temporary search failure")
            return [{
                "title": "Search result",
                "href": "https://example.com",
                "body": "Search summary",
            }]

    monkeypatch.setattr(web_tools, "DDGS", FakeDDGS)
    monkeypatch.setattr(web_tools.time, "sleep", lambda seconds: None)

    results = web_tools.perform_search(
        "Latest developments in Agentic AI",
        max_results=5,
    )

    assert len(results) == 1
    assert calls == ["auto", "auto", "bing"]
