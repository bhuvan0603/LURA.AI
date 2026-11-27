import pytest

from app.agents.query_router import classify_query


@pytest.mark.parametrize(
    "question, expected",
    [
        ("How many paid leaves do employees receive each year?", "document"),
        ("Summarize my uploaded LOR.", "document"),
        ("What did I develop in my final year project?", "document"),
        ("Calculate 250 multiplied by 4 plus 100.", "calculator"),
        ("What is 25% of 800?", "calculator"),
        ("Who is the CEO of Anthropic?", "web"),
        ("What are the latest developments in Agentic AI?", "web"),
        ("Who founded Google?", "web"),
        ("What happened recently at OpenAI?", "web"),
        ("Explain Agentic AI in simple terms.", "general"),
        ("Write a Python function to reverse a string.", "general"),
        ("What is the difference between AI and ML?", "general"),
    ],
)
def test_classify_query(question, expected):
    actual = classify_query(question).value
    assert actual == expected
