
from app.agents.research_agent import ResearchAgent


def main():

    agent = ResearchAgent()

    try:
        print("\n========== RESTART PERSISTENCE TEST ==========")

        # Reuse the conversation ID from the previous test
        result = agent.run(
            question="How many working days in advance must employees request regular leave?",
            thread_id="memory-demo-001"
        )

        print("\nANSWER:")
        print(result["answer"])

        history = result.get("chat_history", [])

        print("\nSAVED CONVERSATION HISTORY:")
        print("Total conversation turns:", len(history))

        for index, turn in enumerate(history, start=1):
            print(f"\nTurn {index}")
            print("Question:", turn["question"])
            print("Answer:", turn["answer"])

        if len(history) >= 3:
            print("\nPERSISTENT MEMORY TEST PASSED!")
        else:
            print("\nPERSISTENT MEMORY TEST FAILED!")

    finally:
        agent.close()


if __name__ == "__main__":
    main()
