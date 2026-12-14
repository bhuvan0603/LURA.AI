import ast
import math
import operator
import re
import ast
import math
import operator

from langchain_core.tools import tool

from app.rag.retriever import Retriever


@tool
def search_company_documents(query: str) -> str:
    """
    Search uploaded PDFs, text files, recommendation letters,
    project documents, and company information.
    """

    if not query or not query.strip():
        return "Please provide a search query."

    retriever = Retriever()
    query_lower = query.lower()

    # Detect recommendation-letter queries, including queries
    # that identify a recommender without saying "LOR".
    is_lor_query = (
        "lor" in query_lower
        or "letter of recommendation" in query_lower
        or "recommendation letter" in query_lower
        or "recommendation letters" in query_lower
        or any(
            author in query_lower
            for author in ("sireesha", "kishan", "pallavi")
        )
    )

    # Detect explicit requests to summarize every letter.
    requests_all_letters = any(
        phrase in query_lower
        for phrase in (
            "all three",
            "all the letters",
            "all letters",
            "every letter",
            "each letter",
            "all recommendation letters",
        )
    )

    # Perform semantic document retrieval.
    documents = retriever.retrieve(
        query=query.strip(),
        top_k=20,
        max_distance=0.40
    )

    # Fallback for broad recommendation-letter requests.
    if not documents and is_lor_query:
        print(
            "[Document Search] "
            "Trying recommendation-letter fallback."
        )

        documents = retriever.retrieve(
            query=(
                "Letter of Recommendation student academic "
                "and personal qualities"
            ),
            top_k=20,
            max_distance=0.40
        )

    if not documents:
        return "No relevant uploaded document passages were found."

    # ---------------------------------------------------------
    # PRIORITIZE AN EXPLICITLY NAMED DOCUMENT
    # ---------------------------------------------------------

    matching_file_documents = []

    for document in documents:
        source_name = str(
            document["metadata"].get("source", "")
        ).strip()

        if source_name and source_name.lower() in query_lower:
            matching_file_documents.append(document)

    if matching_file_documents:
        print(
            "[Document Search] Explicitly named file detected. "
            "Prioritizing matching document passages."
        )

        documents = matching_file_documents

    # ---------------------------------------------------------
    # RECOMMENDATION LETTER RETRIEVAL
    # ---------------------------------------------------------

    if is_lor_query:

        # Identify source documents from semantic search results.
        source_names = list(dict.fromkeys(
            document["metadata"].get("source", "")
            for document in documents
            if document["metadata"].get("source")
        ))

        letter_groups = []

        # Retrieve every chunk from each identified source.
        for source in source_names:

            records = retriever.vector_store.get_by_source(source)

            source_chunks = []

            for chunk_id, content, metadata in zip(
                records.get("ids", []),
                records.get("documents", []),
                records.get("metadatas", [])
            ):
                source_chunks.append({
                    "id": chunk_id,
                    "text": content,
                    "metadata": metadata
                })

            # Preserve page and original chunk order.
            source_chunks.sort(
                key=lambda item: (
                    int(item["metadata"].get("page") or 0),
                    (
                        int(item["id"].rsplit("_", 1)[-1])
                        if item["id"].rsplit("_", 1)[-1].isdigit()
                        else 0
                    )
                )
            )

            # Split the PDF into separate recommendation letters.
            current_letter = []

            for chunk in source_chunks:

                is_new_letter = (
                    "LETTER OF RECOMMENDATION"
                    in chunk["text"].upper()
                )

                if is_new_letter and current_letter:
                    letter_groups.append(current_letter)
                    current_letter = []

                current_letter.append(chunk)

            if current_letter:
                letter_groups.append(current_letter)

        if not letter_groups:
            return (
                "I found the document, but couldn't identify "
                "the individual recommendation letters."
            )

        # Identify the recommender explicitly named by the user.
        author_aliases = (
            "sireesha",
            "kishan",
            "pallavi"
        )

        requested_authors = [
            author
            for author in author_aliases
            if author in query_lower
        ]

        # Case 1: The user names a particular recommender.
        if requested_authors:

            matching_letters = []

            for letter in letter_groups:

                letter_text = " ".join(
                    chunk["text"] for chunk in letter
                ).lower()

                if any(
                    author in letter_text
                    for author in requested_authors
                ):
                    matching_letters.append(letter)

            if not matching_letters:
                return (
                    "I couldn't identify a recommendation letter "
                    "from the named recommender in the retrieved "
                    "documents."
                )

            if len(matching_letters) > 1:
                return (
                    "I found more than one matching letter for "
                    "that recommender. Could you clarify which "
                    "one you mean?"
                )

            selected_letters = matching_letters

        # Case 2: The user explicitly requests every letter.
        elif requests_all_letters:

            selected_letters = letter_groups

        # Case 3: Multiple letters match an ambiguous request.
        elif len(letter_groups) > 1:

            return (
                "I found multiple separate recommendation letters "
                "in your uploaded document. I don't want to combine "
                "their contents or attribute one recommender's "
                "statements to another. Which letter would you like "
                "me to summarize? You can specify Dr. K. L. S. "
                "Sireesha, Prof. Dr. Kishan, Pallavi, or ask me to "
                "summarize all the letters separately."
            )

        # Case 4: Only one letter was found.
        else:

            selected_letters = letter_groups



        # Format selected letters and remove overlapping text.
        # Preserve original paragraph and line-break formatting.
        results = []

        for letter_number, letter in enumerate(
            selected_letters,
            start=1
        ):

            results.append(
                f"RECOMMENDATION LETTER {letter_number}"
            )

            previous_text = ""

            for chunk in letter:

                metadata = chunk["metadata"]
                current_text = chunk["text"].strip()

                # Identify words while retaining their original positions.
                previous_words = list(
                    re.finditer(r"\S+", previous_text)
                )

                current_words = list(
                    re.finditer(r"\S+", current_text)
                )

                max_overlap = min(
                    len(previous_words),
                    len(current_words)
                )

                overlap = 0

                # Find the largest matching word overlap.
                for size in range(max_overlap, 0, -1):

                    previous_suffix = [
                        word.group()
                        for word in previous_words[-size:]
                    ]

                    current_prefix = [
                        word.group()
                        for word in current_words[:size]
                    ]

                    if previous_suffix == current_prefix:
                        overlap = size
                        break

                # Remove overlap without flattening paragraph formatting.
                if overlap:
                    cleaned_text = current_text[
                        current_words[overlap - 1].end():
                    ].lstrip()
                else:
                    cleaned_text = current_text

                if cleaned_text.strip():
                    results.append(
                        f"Source: {metadata.get('source', 'Unknown')}\n"
                        f"Page: {metadata.get('page', 'Unknown')}\n"
                        f"Content: {cleaned_text}"
                    )

                previous_text = current_text

        return "\n\n".join(results)

    # ---------------------------------------------------------
    # NORMAL DOCUMENT SEARCH
    # ---------------------------------------------------------

    results = []
    seen_passages = set()

    for document in documents:

        metadata = document["metadata"]
        content = document["text"].strip()

        if not content:
            continue

        normalized_content = " ".join(content.lower().split())

        if normalized_content in seen_passages:
            continue

        seen_passages.add(normalized_content)

        results.append(
            f"Source: {metadata.get('source', 'Unknown')}\n"
            f"Page: {metadata.get('page', 'Unknown')}\n"
            f"Content: {content}"
        )

    if not results:
        return "No relevant uploaded document passages were found."

    return "\n\n".join(results)


# -------------------------------------------------------------
# SAFE CALCULATOR
# -------------------------------------------------------------

def safe_calculate(expression: str):
    """Evaluate basic arithmetic without executing arbitrary Python code."""

    if not expression.strip():
        raise ValueError("Expression cannot be empty.")

    if len(expression) > 100:
        raise ValueError("Expression is too long.")

    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }

    unary_operators = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    def evaluate(node):

        if isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):
                raise ValueError("Only numbers are allowed.")
            return node.value

        if isinstance(node, ast.BinOp):
            operator_type = type(node.op)

            if operator_type not in operators:
                raise ValueError(
                    "Unsupported mathematical operator."
                )

            left = evaluate(node.left)
            right = evaluate(node.right)

            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("Exponent is too large.")

            return operators[operator_type](left, right)

        if isinstance(node, ast.UnaryOp):
            operator_type = type(node.op)

            if operator_type not in unary_operators:
                raise ValueError(
                    "Unsupported unary operator."
                )

            return unary_operators[operator_type](
                evaluate(node.operand)
            )

        raise ValueError("Invalid mathematical expression.")

    try:
        tree = ast.parse(expression, mode="eval")
        result = evaluate(tree.body)

        if isinstance(result, complex):
            raise ValueError(
                "Complex results are not supported."
            )

        if not math.isfinite(float(result)):
            raise ValueError(
                "Result is outside the supported range."
            )

        if abs(result) > 1e100:
            raise ValueError("Result is too large.")

        return result

    except ZeroDivisionError:
        raise ValueError(
            "Division by zero is not allowed."
        )

    except (SyntaxError, OverflowError):
        raise ValueError(
            "Invalid or unsupported expression."
        )


@tool
def calculator(expression: str) -> str:
    """Calculate arithmetic expressions safely."""

    try:
        result = safe_calculate(expression)
        return f"Calculation result: {result}"

    except ValueError as error:
        return f"Calculation error: {error}"
