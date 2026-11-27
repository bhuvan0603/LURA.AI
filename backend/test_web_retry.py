from app.tools.web_tools import perform_search

for attempt in range(1, 4):
    print(f"\nTest {attempt}")
    try:
        results = perform_search(
            "Latest developments in Agentic AI",
            max_results=5
        )
        print("Results:", len(results))
        for item in results[:2]:
            print("Title:", item.get("title"))
            print("URL:", item.get("href"))
    except Exception as error:
        print("FAILED:", error)
