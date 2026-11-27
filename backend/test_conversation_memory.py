import pytest

from app.agents.research_agent import ResearchAgent


def test_get_history_context_uses_recent_four_turns():
    agent = ResearchAgent.__new__(ResearchAgent)

    history = [
        {"question": f"Question {i}", "answer": f"Answer {i}"}
        for i in range(1, 7)
    ]

    context = agent.get_history_context({"chat_history": history})

    assert "Question 1" not in context
    assert "Question 2" not in context
    assert "Question 3" in context
    assert "Question 6" in context
    assert context.count("User:") == 4


def test_save_turn_stores_verified_answer():
    agent = ResearchAgent.__new__(ResearchAgent)

    result = agent.save_turn({
        "question": "How many paid leave days?",
        "answer": "20 days",
        "verification": "SUPPORTED",
        "chat_history": [],
    })

    assert len(result["chat_history"]) == 1
    assert result["chat_history"][0] == {
        "question": "How many paid leave days?",
        "answer": "20 days",
    }


def test_save_turn_handles_unsupported_answer():
    agent = ResearchAgent.__new__(ResearchAgent)

    result = agent.save_turn({
        "question": "Unknown question",
        "answer": "Unverified answer",
        "verification": "NOT SUPPORTED",
        "chat_history": [],
    })

    assert result["chat_history"][0]["answer"] == (
        "I could not verify an answer using the available "
        "company documents."
    )


def test_run_uses_supplied_thread_id():
    agent = ResearchAgent.__new__(ResearchAgent)

    class FakeGraph:
        def invoke(self, state, config):
            assert state["question"] == "How many paid leave days?"
            assert state["retry_count"] == 0
            assert config["configurable"]["thread_id"] == "test-thread-001"

            return {
                "answer": "20 days",
                "verification": "SUPPORTED",
                "chat_history": [],
            }

    agent.graph = FakeGraph()

    result = agent.run(
        question="How many paid leave days?",
        thread_id="test-thread-001",
    )

    assert result["answer"] == "20 days"


@pytest.mark.parametrize(
    "question, thread_id",
    [
        ("", "test-thread"),
        ("Valid question", ""),
    ],
)
def test_run_rejects_empty_question_or_thread(question, thread_id):
    agent = ResearchAgent.__new__(ResearchAgent)

    with pytest.raises(ValueError):
        agent.run(question=question, thread_id=thread_id)
