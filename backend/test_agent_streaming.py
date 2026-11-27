
from app.agents.tool_agent import ToolCallingAgent


def main():

    agent = ToolCallingAgent()

    try:

        question = "Explain what Agentic AI is in simple terms."

        thread_id = "streaming-test-001"

        print("\nQUESTION:\n")
        print(question)

        print("\nSTREAMING RESPONSE:\n")

        for token in agent.stream(
            question=question,
            thread_id=thread_id
        ):
            print(token, end="", flush=True)

        print("\n\nSTREAMING TEST COMPLETED!")

    finally:
        agent.close()


if __name__ == "__main__":
    main()
from threading import Event

from langchain_core.messages import AIMessage, AIMessageChunk

from app.agents.tool_agent import ToolCallingAgent


def test_stream_falls_back_to_final_graph_response():
    agent = ToolCallingAgent.__new__(ToolCallingAgent)

    class FakeGraph:
        def stream(self, state, config, stream_mode):
            assert stream_mode == "messages"
            yield (
                AIMessage(content=""),
                {"langgraph_node": "assistant"},
            )

        def get_state(self, config):
            return type(
                "FakeState",
                (),
                {
                    "values": {
                        "messages": [
                            AIMessage(
                                content="Agentic AI uses autonomous agents."
                            )
                        ]
                    }
                },
            )()

    agent.graph = FakeGraph()

    result = list(
        agent.stream(
            question="Explain Agentic AI.",
            thread_id="fallback-test",
        )
    )

    assert result == [
        "Agentic AI uses autonomous agents."
    ]


def test_stream_stops_when_cancelled():
    agent = ToolCallingAgent.__new__(ToolCallingAgent)
    cancel_event = Event()

    class FakeGraph:
        def stream(self, state, config, stream_mode):
            yield (
                AIMessageChunk(content="First chunk"),
                {"langgraph_node": "assistant"},
            )

            cancel_event.set()

            yield (
                AIMessageChunk(content="Second chunk"),
                {"langgraph_node": "assistant"},
            )

        def get_state(self, config):
            raise AssertionError(
                "Final-state fallback should not run after cancellation."
            )

    agent.graph = FakeGraph()

    result = list(
        agent.stream(
            question="Explain Agentic AI.",
            thread_id="cancel-test",
            cancel_event=cancel_event,
        )
    )

    assert result == ["First chunk"]
