
import re
from enum import Enum


class QueryRoute(str, Enum):
    DOCUMENT = "document"
    CALCULATOR = "calculator"
    WEB = "web"
    GENERAL = "general"


def classify_query(question: str) -> QueryRoute:
    """
    Deterministically classify a user query into one of four routes.
    """

    if not question or not question.strip():
        return QueryRoute.GENERAL

    text = question.lower().strip()
    # Detect explicitly named uploaded files.
    supported_file_pattern = (
        r"\b[\w-]+\."
        r"(pdf|txt|md|csv|doc|docx|xls|xlsx|ppt|pptx|jpg|jpeg|png)\b"
    )

    if re.search(supported_file_pattern, text):
        return QueryRoute.DOCUMENT

    # ROUTE 1: Internal documents and company information

    document_patterns = [
        r"\b(uploaded|attached)\s+(document|file|pdf|resume|cv|lor)\b",
        r"\b(my|our)\s+(document|documents|resume|cv|lor|project|projects)\b",
        r"\b(letter of recommendation|recommendation letter)\b",
        r"\b(company|employee|hr|human resources)\s+"
        r"(policy|policies|handbook|benefits|leave|salary)\b",
        r"\b(paid leaves?|annual leaves?|sick leaves?|casual leaves?)\b",
        r"\b(employee benefits|leave policy|salary policy|hr policy)\b",
        r"\baccording to (my|the) (document|file|pdf)\b",
        r"\b(in|from) (my|the) (uploaded )?"
        r"(document|file|pdf|resume|cv)\b",
        r"\bwhat did i (build|develop|create|implement)\b",
        r"\b(my project|my final year project)\b",
    ]

    if any(re.search(pattern, text) for pattern in document_patterns):
        return QueryRoute.DOCUMENT

    # ROUTE 2: Calculator

    calculation_patterns = [
        r"\bcalculate\b",
        r"\bcompute\b",
        r"\bwhat is\s+[\d(]",
        r"\bhow much is\s+[\d(]",
        r"\b\d+\s*[%*/+\-]\s*\d+",
        r"\b(square root|sqrt|percentage of)\b",
    ]

    if any(re.search(pattern, text) for pattern in calculation_patterns):
        return QueryRoute.CALCULATOR

    # ROUTE 3: Internet research

    web_patterns = [
        r"\b(latest|recent|current|today|yesterday|"
        r"this week|this month|this year)\b",
        r"\b(news|updates|developments|trends|releases)\b",
        r"\b(who is|who are|who founded|who owns)\b",
        r"\b(current|present)\s+(ceo|cto|founder|president|"
        r"chairman|leader|director)\b",
        r"\b(ceo|cto|founder|co-founder)\s+of\b",
        r"\b(what happened|what is happening)\b",
        r"\b(search online|search the web|search the internet|"
        r"look up online)\b",
        r"\b(price|stock price|market value|exchange rate)\b",
        r"\b(currently|as of today)\b",
    ]

    if any(re.search(pattern, text) for pattern in web_patterns):
        return QueryRoute.WEB

    # ROUTE 4: General AI

    return QueryRoute.GENERAL
