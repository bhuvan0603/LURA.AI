
from pathlib import Path
from typing import TypedDict, List, Dict, Any

import ollama

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver

from app.rag.retriever import Retriever
from app.rag.answer_generator import AnswerGenerator


class ResearchState(TypedDict):
    question: str
    documents: List[Dict[str, Any]]
    answer: str
    verification: str
    retry_count: int
    chat_history: List[Dict[str, str]]


class ResearchAgent:

    def __init__(self):

        self.retriever = Retriever()
        self.answer_generator = AnswerGenerator()

        # Create persistent SQLite storage
        database_path = Path("data/conversations.sqlite")
        database_path.parent.mkdir(parents=True, exist_ok=True)

        self._checkpointer_context = SqliteSaver.from_conn_string(
            str(database_path)
        )

        self.checkpointer = self._checkpointer_context.__enter__()

        # Build LangGraph workflow
        workflow = StateGraph(ResearchState)

        workflow.add_node("research", self.research)
        workflow.add_node("generate_answer", self.generate_answer)
        workflow.add_node("verify_answer", self.verify_answer)
        workflow.add_node("revise_answer", self.revise_answer)
        workflow.add_node("save_turn", self.save_turn)

        workflow.add_edge(START, "research")
        workflow.add_edge("research", "generate_answer")
        workflow.add_edge("generate_answer", "verify_answer")

        workflow.add_conditional_edges(
            "verify_answer",
            self.route_after_verification,
            {
                "retry": "revise_answer",
                "finish": "save_turn"
            }
        )

        workflow.add_edge("revise_answer", "verify_answer")
        workflow.add_edge("save_turn", END)

        # Compile with persistent checkpointing
        self.graph = workflow.compile(
            checkpointer=self.checkpointer
        )

        print("[Memory] SQLite conversation memory initialized.")

    def get_history_context(self, state: ResearchState) -> str:

        history = state.get("chat_history", [])

        recent_history = history[-4:]

        if not recent_history:
            return ""

        return "\n\n".join(
            f"User: {turn['question']}\nAssistant: {turn['answer']}"
            for turn in recent_history
        )

    # STEP 1: Research documents
    def research(self, state: ResearchState):

        print("\n[Research Agent] Searching company documents...")

        history_context = self.get_history_context(state)

        if history_context:
            retrieval_query = (
                f"Previous conversation:\n{history_context}\n\n"
                f"Current question: {state['question']}"
            )
        else:
            retrieval_query = state["question"]

        documents = self.retriever.retrieve(
            query=retrieval_query,
            top_k=3
        )

        print(f"[Research Agent] Found {len(documents)} documents.")

        return {
            "documents": documents
        }

    # STEP 2: Generate answer
    def generate_answer(self, state: ResearchState):

        print("\n[Answer Agent] Generating answer...")

        history_context = self.get_history_context(state)

        if history_context:
            contextual_question = (
                f"Previous conversation:\n{history_context}\n\n"
                f"Current question:\n{state['question']}"
            )
        else:
            contextual_question = state["question"]

        answer = self.answer_generator.generate_from_documents(
            question=contextual_question,
            documents=state["documents"]
        )

        return {
            "answer": answer
        }

    # STEP 3: Verify answer
    def verify_answer(self, state: ResearchState):

        print("\n[Verification Agent] Checking answer...")

        if not state["documents"]:
            return {
                "verification": "NOT SUPPORTED"
            }

        context = "\n\n".join(
            document["text"]
            for document in state["documents"]
        )

        prompt = f"""
You are an enterprise answer verification agent.

Check whether the answer is supported by the documents.

DOCUMENTS:
{context}

QUESTION:
{state["question"]}

GENERATED ANSWER:
{state["answer"]}

Return exactly one:
SUPPORTED
NOT SUPPORTED

Do not use outside knowledge.
"""

        response = ollama.chat(
            model="qwen2.5:3b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        raw_result = response["message"]["content"].strip().upper()

        if raw_result.startswith("NOT SUPPORTED"):
            verification = "NOT SUPPORTED"
        elif raw_result.startswith("SUPPORTED"):
            verification = "SUPPORTED"
        else:
            verification = "NOT SUPPORTED"

        print("[Verification Result]:", verification)

        return {
            "verification": verification
        }

    # STEP 4: Conditional routing
    def route_after_verification(self, state: ResearchState):

        if state["verification"] == "SUPPORTED":
            print("\n[Workflow] Answer verified successfully.")
            return "finish"

        if not state["documents"]:
            print("\n[Workflow] No supporting documents. Finishing.")
            return "finish"

        if state["retry_count"] < 1:
            print("\n[Workflow] Answer not supported. Retrying once.")
            return "retry"

        print("\n[Workflow] Retry limit reached.")
        return "finish"

    # STEP 5: Revise answer once
    def revise_answer(self, state: ResearchState):

        print("\n[Revision Agent] Improving the answer...")

        context = "\n\n".join(
            document["text"]
            for document in state["documents"]
        )

        prompt = f"""
You are an enterprise answer revision agent.

Revise the answer using ONLY the company documents.

COMPANY DOCUMENTS:
{context}

QUESTION:
{state["question"]}

PREVIOUS ANSWER:
{state["answer"]}

Instructions:
1. Answer directly.
2. Use only supported facts.
3. Remove unsupported claims.
4. Do not invent information.
5. If information is unavailable, say so.

Return only the revised answer.
"""

        response = ollama.chat(
            model="qwen2.5:3b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        revised_answer = response["message"]["content"].strip()

        print("[Revision Agent] Answer revised.")

        return {
            "answer": revised_answer,
            "retry_count": state["retry_count"] + 1
        }

    # STEP 6: Save conversation turn
    def save_turn(self, state: ResearchState):

        print("\n[Memory] Saving conversation...")

        history = list(state.get("chat_history", []))

        if state["verification"] == "SUPPORTED":
            stored_answer = state["answer"]
        else:
            stored_answer = (
                "I could not verify an answer using the available "
                "company documents."
            )

        history.append({
            "question": state["question"],
            "answer": stored_answer
        })

        return {
            "chat_history": history
        }

    # STEP 7: Run workflow
    def run(self, question: str, thread_id: str = "default"):

        if not question.strip():
            raise ValueError("Question cannot be empty.")

        if not thread_id.strip():
            raise ValueError("Thread ID cannot be empty.")

        print("\nStarting Agentic Enterprise Knowledge Assistant...")

        result = self.graph.invoke(
            {
                "question": question,
                "retry_count": 0
            },
            config={
                "configurable": {
                    "thread_id": thread_id
                }
            }
        )

        if result["verification"] != "SUPPORTED":
            result["answer"] = (
                "I could not verify an answer using the available "
                "company documents."
            )

        return result

    # Close SQLite connection cleanly
    def close(self):

        if self._checkpointer_context is not None:
            self._checkpointer_context.__exit__(None, None, None)
            self._checkpointer_context = None

            print("[Memory] SQLite connection closed.")
