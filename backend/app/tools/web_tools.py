
import time
from ddgs import DDGS
from langchain_core.tools import tool


def perform_search(query: str, max_results: int = 5):
    """Search using multiple DDGS backends with retries."""

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    backends = ["auto", "bing", "yahoo", "duckduckgo"]
    last_error = "No results found."

    for backend in backends:

        for attempt in range(2):

            try:
                print(
                    f"[Web Search] Backend: {backend}, "
                    f"Attempt: {attempt + 1}"
                )

                results = DDGS(timeout=20).text(
                    query.strip(),
                    max_results=max_results,
                    backend=backend,
                )

                if results:
                    print(
                        f"[Web Search] Retrieved "
                        f"{len(results)} results."
                    )
                    return results

                last_error = (
                    f"No results from {backend} backend."
                )

            except Exception as error:

                last_error = (
                    f"{backend} backend error: {str(error)}"
                )

                print(f"[Web Search] {last_error}")

            if attempt == 0:
                time.sleep(1)

    raise RuntimeError(
        "All search backends failed. " + last_error
    )


@tool
def web_search(query: str) -> str:
    """
    Search the public internet for current information,
    recent developments, news, and external research.
    Returns titles, URLs, and summaries.
    """

    if not query or not query.strip():
        return "Please provide a search query."

    try:

        results = perform_search(
            query.strip(),
            max_results=5,
        )

        formatted_results = []
        seen_urls = set()

        for result in results:

            title = result.get("title") or "Untitled"
            url = result.get("href") or ""
            body = result.get("body") or "No summary available."

            if not url or url in seen_urls:
                continue

            # Ignore known advertising redirect URLs.
            lowered_url = url.lower()

            if (
                "bing.com/aclick" in lowered_url
                or "clickserve.dartsearch.net" in lowered_url
            ):
                continue

            seen_urls.add(url)

            formatted_results.append(
                f"Result {len(formatted_results) + 1}\n"
                f"Title: {title}\n"
                f"URL: {url}\n"
                f"Summary: {body}"
            )

        if not formatted_results:
            return "No useful web search results were found."

        return "\n\n".join(formatted_results)

    except Exception as error:

        print(f"[Web Search Error] {error}")

        return (
            "Internet search is temporarily unavailable. "
            "Please try again shortly."
        )
