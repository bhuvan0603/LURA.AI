



from app.agents.research_agent import ResearchAgent


def main():

    print("=" * 60)
    print("AGENTIC ENTERPRISE KNOWLEDGE ASSISTANT")
    print("=" * 60)

    agent = ResearchAgent()

    question = "How many paid leaves do employees receive each year?"

    print("\nQUESTION:")
    print(question)

    result = agent.run(question)

    print("\n" + "=" * 60)
    print("FINAL ANSWER:")
    print(result["answer"])

    print("\nVERIFICATION RESULT:")
    print(result["verification"])

    print("\nRETRY COUNT:")
    print(result["retry_count"])

    print("\nRETRIEVED SOURCES:")

    for index, document in enumerate(
        result["documents"], start=1
    ):
        print(f"\nSource {index}")
        print("Document:", document["metadata"]["source"])
        print("Content:", document["text"])
        print("Distance:", document["distance"])

    print("\n" + "=" * 60)
    print("RESEARCH AGENT TEST COMPLETED!")
    print("=" * 60)


if __name__ == "__main__":
    main()
