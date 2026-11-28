
import os
import time
import random
from pathlib import Path
from threading import Event

from psycopg_pool import ConnectionPool
from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    AIMessage,
    AIMessageChunk,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig

from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.postgres import PostgresSaver

from app.tools.knowledge_tools import (
    search_company_documents,
    calculator,
)
from app.tools.web_tools import web_search
from app.agents.query_router import classify_query, QueryRoute


class ToolCallingAgent:

    def __init__(self):

        load_dotenv()
        provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()

        if provider == "gemini":
            if not os.getenv("GOOGLE_API_KEY"):
                raise RuntimeError(
                    "GOOGLE_API_KEY is required when LLM_PROVIDER=gemini."
                )

            self.model = ChatGoogleGenerativeAI(
                model=os.getenv("GEMINI_CHAT_MODEL", "gemini-3.8-flash"),
                temperature=0,
            )

        elif provider == "ollama":
            self.model = ChatOllama(
                model="qwen2.5:3b",
                temperature=0,
            )

        else:
            raise ValueError(
                f"Unsupported LLM_PROVIDER: {provider}. Use 'ollama' or 'gemini'."
            )

        self.tools = [
            search_company_documents,
            web_search,
            calculator,
        ]

        self.model_with_tools = self.model.bind_tools(self.tools)

        self.system_prompt = """
You are Lura.AI, a helpful, intelligent, general-purpose AI assistant.

YOUR MOST IMPORTANT RULE:
Answer exactly what the user asks. Do not add unrelated topics
or unnecessary information.

CONVERSATION:
- Understand the latest user message.
- Use previous messages when relevant.
- Follow the user's latest topic when they change subjects.

ANSWER STYLE:
- Use natural, conversational language.
- Prefer simple words and clear sentences.
- Keep normal answers concise.
- Explain concepts at the level requested.
- Use Markdown when it improves readability.

GENERAL KNOWLEDGE:
- Help with programming, education, science, history,
  mathematics, technology, and everyday questions.
- Do not assume every question is about Agentic AI.
- Do not invent facts.
- Explain uncertainty honestly.

TOOL RULES:
- Use document search for uploaded files, personal project
  information, company policies, and employee information.
- Use internet search for current facts, recent developments,
  news, current company information, and current leaders.
- Do not require the user to explicitly request online search.
- Use the calculator for arithmetic.
- Do not search the internet unnecessarily.
- Do not use tools when a direct general answer is sufficient.

CALCULATOR:
- When the user asks for a calculation, use the calculator tool.
- Convert natural-language arithmetic into a valid arithmetic
  expression before calling the tool.
- For example, 25 percent of 800 becomes 25/100*800.
- If a calculator result is already available in the conversation,
  use that result instead of calculating again.

DOCUMENT ACCURACY:
- Never invent document evidence.
- Use only retrieved evidence for document-based answers.
- Preserve exact names and project titles.
- Explain missing information honestly.
"""

        def requires_document_search(question: str) -> bool:

            question_lower = question.lower().strip()

            document_keywords = [
                "uploaded",
                "document",
                "documents",
                "pdf",
                "lor",
                "l.o.r",
                "letter of recommendation",
                "recommendation letter",
                "my project",
                "my projects",
                "my resume",
                "my cv",
                "according to my",
                "in my file",
                "in the document",
                "from my document",
                "what did i develop",
                "what did i build",
                "this file",
                "this pdf",
                "this document",
                "extract from",
                "key points in the document",
                "main points in the document",
                "important points in the document",
            ]

            return any(
                keyword in question_lower
                for keyword in document_keywords
            )

        def is_project_status_question(question: str) -> bool:

            question_lower = question.lower()

            project_terms = [
                "project",
                "developed",
                "develop",
                "built",
                "build",
            ]

            status_terms = [
                "deployed",
                "deployment",
                "prototype",
                "live",
                "project title",
            ]

            return (
                any(term in question_lower for term in project_terms)
                and any(term in question_lower for term in status_terms)
            )

        def extract_project_evidence(search_results: str):

            text_lower = search_results.lower()

            project_title = (
                "Enhanced Fall and Tremor Detection in Healthcare "
                "Using Deep Learning and Threshold-Based Anomaly Alerts"
            )

            title_found = project_title.lower() in text_lower

            not_deployed_phrases = [
                "not a live deployment",
                "not deployed",
                "not a deployed",
                "not been deployed",
                "has not been deployed",
            ]

            is_not_deployed = any(
                phrase in text_lower
                for phrase in not_deployed_phrases
            )

            is_prototype = "prototype" in text_lower

            if title_found and is_not_deployed:
                return {
                    "project_title": project_title,
                    "prototype": is_prototype,
                    "deployed": False,
                }

            return None

        def generate_response(model, messages, is_cancelled):

            max_attempts = 3

            for attempt in range(max_attempts):
                response = None
                stream_iterator = None

                try:
                    stream_iterator = model.stream(messages)

                    for chunk in stream_iterator:

                        if is_cancelled():
                            break

                        if response is None:
                            response = chunk
                        else:
                            response = response + chunk

                    if response is None:
                        response = AIMessage(content="")

                    return response

                except Exception as exc:

                    if is_cancelled():
                        return AIMessage(content="")

                    error_text = str(exc).lower()
                    status_code = getattr(exc, "status_code", None)

                    transient_errors = (
                        429, 500, 502, 503, 504
                    )

                    transient_markers = (
                        "429",
                        "500",
                        "502",
                        "503",
                        "504",
                        "unavailable",
                        "resource_exhausted",
                        "deadline exceeded",
                        "timed out",
                        "timeout",
                        "connection reset",
                        "temporarily unavailable",
                    )

                    is_transient = (
                        status_code in transient_errors
                        or any(
                            marker in error_text
                            for marker in transient_markers
                        )
                    )

                    if not is_transient or attempt == max_attempts - 1:
                        raise

                    delay = (2 ** attempt) + random.uniform(0, 0.5)

                    print(
                        f"[Gemini Retry] Temporary error. "
                        f"Attempt {attempt + 1}/{max_attempts}. "
                        f"Retrying in {delay:.2f} seconds..."
                    )

                    time.sleep(delay)

                finally:

                    if stream_iterator is not None:
                        close_iterator = getattr(
                            stream_iterator,
                            "close",
                            None,
                        )

                        if callable(close_iterator):
                            try:
                                close_iterator()
                            except Exception:
                                pass

            return AIMessage(content="")

        def assistant(
            state: MessagesState,
            config: RunnableConfig,
        ):

            messages = state["messages"]

            cancel_event = (
                config.get("configurable", {}).get("cancel_event")
            )

            def is_cancelled() -> bool:
                return (
                    cancel_event is not None
                    and cancel_event.is_set()
                )

            if is_cancelled():
                return {"messages": []}

            latest_question = next(
                (
                    message.content
                    for message in reversed(state["messages"])
                    if isinstance(message, HumanMessage)
                ),
                "",
            )

            latest_question = str(latest_question)

            # CLASSIFY THE LATEST QUESTION

            route = classify_query(latest_question)

            # Preserve the existing document-detection fallback.

            if (
                route == QueryRoute.GENERAL
                and requires_document_search(latest_question)
            ):
                route = QueryRoute.DOCUMENT

            # ROUTE 1: DOCUMENT SEARCH

            if route == QueryRoute.DOCUMENT:

                print(
                    "[Router] Internal document search selected."
                )

                if is_cancelled():
                    return {"messages": []}

                search_results = search_company_documents.invoke({
                    "query": latest_question,
                })

                if not isinstance(search_results, str):
                    search_results = str(search_results)

                if is_cancelled():
                    return {"messages": []}

                # RECOMMENDATION LETTER CLARIFICATION FIX
                #
                # If multiple separate recommendation letters
                # are found, return the tool's clarification
                # directly instead of asking the language model
                # to generate a summary from ambiguous evidence.

                if (
                    "I found multiple separate recommendation letters"
                    in search_results
                    and "Which letter would you like me to summarize?"
                    in search_results
                ):

                    print(
                        "[Router] Multiple recommendation letters "
                        "found. Returning clarification directly."
                    )

                    return {
                        "messages": [
                            AIMessage(content=search_results)
                        ]
                    }

                if is_project_status_question(latest_question):

                    evidence = extract_project_evidence(search_results)

                    if evidence:

                        print(
                            "[Router] Explicit document evidence found."
                        )

                        project_title = evidence["project_title"]

                        prototype_status = (
                            "The document describes it as a "
                            "working prototype."
                            if evidence["prototype"]
                            else "The document describes it as a prototype."
                        )

                        answer = (
                            "According to your uploaded Letter of "
                            "Recommendation:\n\n"
                            f"**Project:** {project_title}\n\n"
                            f"**Development status:** {prototype_status}\n\n"
                            "**Deployment status:** The document "
                            "explicitly states that it was not "
                            "deployed as a live system.\n\n"
                            "The project was developed and tested, "
                            "but it was not deployed as a live system."
                        )

                        return {
                            "messages": [
                                AIMessage(content=answer)
                            ]
                        }

                grounded_prompt = """
You are Lura.AI, an accurate document-grounded AI assistant.

Your task is to answer the user's original question using
the retrieved document passages.

STRICT EVIDENCE RULES:

1. Every factual statement must be directly supported by
   the retrieved passages.
2. Never convert an assumption, possibility, or expected
   benefit into an established fact.
3. Do not invent achievements, technical capabilities,
   project results, accuracy scores, or implementation details.
4. Do not claim that a system improves outcomes unless the
   document explicitly provides evidence for that result.
5. Distinguish between what the document explicitly states
   and what it does not mention.
6. If evidence is insufficient, clearly say that the
   document does not provide that information.
7. Preserve names, dates, project titles, and technical terms.
8. Do not confuse the student with the recommendation
   letter's author, teacher, or supervisor.
9. Do not repeat the same information unnecessarily.
10. Do not add generic praise or unsupported conclusions.

ANSWER STYLE:

- Start with a direct answer.
- Use headings and bullet points when helpful.
- Summarize the important points clearly.
- Keep the response proportional to the user's question.
- Do not mention information unrelated to the question.

RETRIEVED DOCUMENT PASSAGES:

""" + search_results

                messages = [
                    SystemMessage(content=grounded_prompt)
                ] + state["messages"]

                response = generate_response(
                    self.model,
                    messages,
                    is_cancelled,
                )

                return {"messages": [response]}

            # ROUTE 2: AUTOMATIC WEB SEARCH

            if route == QueryRoute.WEB:

                print(
                    "[Router] Automatic internet search selected."
                )

                if is_cancelled():
                    return {"messages": []}

                search_results = web_search.invoke({
                    "query": latest_question,
                })

                if not isinstance(search_results, str):
                    search_results = str(search_results)

                if is_cancelled():
                    return {"messages": []}

                if (
                    "Internet search is temporarily unavailable."
                    in search_results
                    or "No useful web search results were found."
                    in search_results
                ):

                    return {
                        "messages": [
                            AIMessage(
                                content=(
                                    "I couldn't retrieve reliable "
                                    "internet search results for this "
                                    "question right now. Please try "
                                    "again shortly."
                                )
                            )
                        ]
                    }

                web_prompt = """
You are Lura.AI answering a question using internet search results.

Answer the user's original question using the retrieved results.

IMPORTANT SOURCE RULES:

- Base current-information claims on the retrieved results.
- Do not invent facts or sources.
- Use the exact URLs provided in the results.
- Never modify or guess a URL.
- Include clickable Markdown links for sources you actually use.
- Include a short Sources section at the end.
- If the results do not establish an answer, explain the uncertainty.
- Do not present old information as current.
- Keep the answer focused on the user's question.

RETRIEVED INTERNET SEARCH RESULTS:

""" + search_results

                messages = [
                    SystemMessage(content=self.system_prompt),
                    SystemMessage(content=web_prompt),
                ] + state["messages"]

                response = generate_response(
                    self.model,
                    messages,
                    is_cancelled,
                )

                return {"messages": [response]}

            # ROUTE 3: CALCULATOR

            if route == QueryRoute.CALCULATOR:

                # Check whether the calculator has already executed
                # for the current user question.

                last_user_index = max(
                    (
                        index
                        for index, message in enumerate(messages)
                        if isinstance(message, HumanMessage)
                    ),
                    default=-1,
                )

                calculator_results = [
                    message
                    for message in messages[last_user_index + 1:]
                    if isinstance(message, ToolMessage)
                    and message.name == "calculator"
                ]

                if calculator_results:

                    print(
                        "[Router] Calculator result received. "
                        "Preparing final answer."
                    )

                    if is_cancelled():
                        return {"messages": []}

                    final_messages = [
                        SystemMessage(
                            content=(
                                self.system_prompt
                                + "\n\nThe calculator has already "
                                "executed this calculation. Use its "
                                "ToolMessage result to answer the user. "
                                "Do not call any tools again. "
                                "Explain the result clearly."
                            )
                        )
                    ] + messages

                    response = generate_response(
                        self.model,
                        final_messages,
                        is_cancelled,
                    )

                    return {"messages": [response]}

                print(
                    "[Router] Calculator route selected."
                )

                if is_cancelled():
                    return {"messages": []}

                calculator_messages = [
                    SystemMessage(
                        content=(
                            self.system_prompt
                            + "\n\nFor this mathematical question, "
                            "you MUST use the calculator tool. "
                            "Convert the user's request into a valid "
                            "arithmetic expression."
                        )
                    )
                ] + messages

                response = generate_response(
                    self.model_with_tools,
                    calculator_messages,
                    is_cancelled,
                )

                return {"messages": [response]}

            # ROUTE 4: GENERAL AI

            print(
                "[Router] General AI response selected. No tools."
            )

            messages = [
                SystemMessage(content=self.system_prompt)
            ] + state["messages"]

            response = generate_response(
                self.model,
                messages,
                is_cancelled,
            )

            return {"messages": [response]}

        # BUILD LANGGRAPH WORKFLOW

        workflow = StateGraph(MessagesState)

        workflow.add_node(
            "assistant",
            assistant,
        )

        workflow.add_node(
            "tools",
            ToolNode(self.tools),
        )

        workflow.add_edge(
            START,
            "assistant",
        )

        workflow.add_conditional_edges(
            "assistant",
            tools_condition,
            {
                "tools": "tools",
                END: END,
            },
        )

        workflow.add_edge(
            "tools",
            "assistant",
        )

        database_url = os.getenv("DATABASE_URL", "").strip()

        self._checkpointer_context = None
        self._checkpointer_pool = None

        if database_url:
            self._checkpointer_pool = ConnectionPool(
                conninfo=database_url,
                min_size=1,
                max_size=5,
                kwargs={
                    "autocommit": True,
                    "prepare_threshold": 0,
                },
                check=ConnectionPool.check_connection,
                max_lifetime=1800,
                max_idle=300,
                open=True,
            )

            self._checkpointer_pool.wait()

            self.checkpointer = PostgresSaver(
                self._checkpointer_pool
            )

            self.checkpointer.setup()
            self.checkpointer_backend = "postgres"

        else:
            from langgraph.checkpoint.sqlite import SqliteSaver

            database_path = Path(
                "data/tool_agent_conversations.sqlite"
            )
            database_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            self._checkpointer_context = (
                SqliteSaver.from_conn_string(str(database_path))
            )
            self.checkpointer = (
                self._checkpointer_context.__enter__()
            )
            self.checkpointer_backend = "sqlite"

        self.graph = workflow.compile(
            checkpointer=self.checkpointer
        )

        print(
            f"[Tool Agent] Initialized with {self.checkpointer_backend} memory!"
        )

    def stream(
        self,
        question: str,
        thread_id: str = "default",
        cancel_event: Event = None,
    ):

        if not question.strip():
            raise ValueError(
                "Question cannot be empty."
            )

        if not thread_id.strip():
            raise ValueError(
                "Thread ID cannot be empty."
            )

        config = {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": "tool_calling_agent",
                "cancel_event": cancel_event,
            }
        }

        streamed_any_text = False

        def extract_text(content):
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                )
            return ""

        for message_chunk, metadata in self.graph.stream(
            {
                "messages": [
                    HumanMessage(content=question)
                ]
            },
            config=config,
            stream_mode="messages",
        ):

            if cancel_event is not None and cancel_event.is_set():
                break

            if metadata.get("langgraph_node") != "assistant":
                continue

            if not isinstance(message_chunk, AIMessageChunk):
                continue

            content = extract_text(message_chunk.content)

            if content:
                streamed_any_text = True
                yield content

        if cancel_event is not None and cancel_event.is_set():
            return

        if not streamed_any_text:

            final_state = self.graph.get_state(config)

            messages = final_state.values.get(
                "messages",
                [],
            )

            final_message = next(
                (
                    message
                    for message in reversed(messages)
                    if isinstance(message, AIMessage)
                ),
                None,
            )

            if final_message:
                final_content = extract_text(final_message.content)
                if final_content:
                    yield final_content

    def run(
        self,
        question: str,
        thread_id: str = "default",
    ) -> str:

        if not question.strip():
            raise ValueError(
                "Question cannot be empty."
            )

        if not thread_id.strip():
            raise ValueError(
                "Thread ID cannot be empty."
            )

        result = self.graph.invoke(
            {
                "messages": [
                    HumanMessage(content=question)
                ]
            },
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": "tool_calling_agent",
                }
            },
        )

        final_message = result["messages"][-1]

        return final_message.content

    def close(self):

        if self._checkpointer_pool is not None:

            self._checkpointer_pool.close()
            self._checkpointer_pool = None

            print(
                "[Tool Agent] PostgreSQL checkpoint pool closed."
            )

        if self._checkpointer_context is not None:

            self._checkpointer_context.__exit__(
                None,
                None,
                None,
            )

            self._checkpointer_context = None

            print(
                "[Tool Agent] SQLite checkpoint connection closed."
            )
