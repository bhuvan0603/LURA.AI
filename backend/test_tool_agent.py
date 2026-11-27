import pytest

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from app.agents.tool_agent import ToolCallingAgent


def test_tool_agent_run_returns_final_answer():
    agent = ToolCallingAgent.__new__(ToolCallingAgent)

    class FakeGraph:
        def invoke(self, state, config):
            assert state["messages"][0].content == "Calculate 10 + 20."
            assert config["configurable"]["thread_id"] == "test-calculator"

            return {
                "messages": [
                    HumanMessage(content="Calculate 10 + 20."),
                    AIMessage(content="30"),
                ]
            }

    agent.graph = FakeGraph()

    result = agent.run(
        "Calculate 10 + 20.",
        thread_id="test-calculator",
    )

    assert result == "30"


def test_tool_agent_stream_returns_assistant_chunks():
    agent = ToolCallingAgent.__new__(ToolCallingAgent)

    class FakeGraph:
        def stream(self, state, config, stream_mode):
            assert state["messages"][0].content == "Explain AI."
            assert config["configurable"]["thread_id"] == "test-stream"
            assert stream_mode == "messages"

            yield (
                AIMessageChunk(content="Artificial intelligence "),
                {"langgraph_node": "assistant"},
            )
            yield (
                AIMessageChunk(content="is a field of computing."),
                {"langgraph_node": "assistant"},
            )
            yield (
                AIMessageChunk(content="Ignored tool output"),
                {"langgraph_node": "tools"},
            )

    agent.graph = FakeGraph()

    result = list(
        agent.stream(
            "Explain AI.",
            thread_id="test-stream",
        )
    )

    assert result == [
        "Artificial intelligence ",
        "is a field of computing.",
    ]


@pytest.mark.parametrize(
    "question, thread_id",
    [
        ("", "test-thread"),
        ("Valid question", ""),
    ],
)
def test_tool_agent_rejects_empty_question_or_thread(
    question,
    thread_id,
):
    agent = ToolCallingAgent.__new__(ToolCallingAgent)

    with pytest.raises(ValueError):
        agent.run(question, thread_id)


@pytest.mark.parametrize(
    "question, thread_id",
    [
        ("", "test-thread"),
        ("Valid question", ""),
    ],
)
def test_tool_agent_stream_rejects_empty_question_or_thread(
    question,
    thread_id,
):
    agent = ToolCallingAgent.__new__(ToolCallingAgent)

    with pytest.raises(ValueError):
        list(agent.stream(question, thread_id))
