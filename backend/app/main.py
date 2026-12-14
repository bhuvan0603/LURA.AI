import traceback
import json
import os
import sqlite3
import tempfile
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv(override=False)
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agents.tool_agent import ToolCallingAgent
from app.rag.ingestion import IngestionPipeline
from app.db.vector_store import VectorStore
from app.services.tigris_storage import TigrisStorage


app = FastAPI(
    title="LURA.AI",
    description="LURA.AI - AI-powered enterprise knowledge assistant.",
    version="1.4.0"
)

ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    *[
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent = ToolCallingAgent()
ingestion_pipeline = IngestionPipeline()
vector_store = VectorStore()
tigris_storage = TigrisStorage()
@app.on_event("shutdown")
def shutdown_resources():
    agent.close()
    VectorStore.close_all_pools()

UPLOAD_DIR = Path("data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_BACKEND = "postgres" if DATABASE_URL else "sqlite"

DATABASE_PATH = Path("data/chat_history.sqlite")

if DATABASE_BACKEND == "sqlite":
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    # Documents
    ".pdf",
    ".txt",
    ".md",
    ".csv",

    # Microsoft Word
    ".doc",
    ".docx",

    # Microsoft Excel
    ".xls",
    ".xlsx",

    # Microsoft PowerPoint
    ".ppt",
    ".pptx",

    # Images
    ".jpg",
    ".jpeg",
    ".png",
}

# Active generation cancellation events, keyed by conversation ID.
active_generations = {}
generation_lock = Lock()


# -------------------------------------
# DATABASE INITIALIZATION
# -------------------------------------

class DatabaseConnection:

    def __init__(self, connection, backend):
        self.connection = connection
        self.backend = backend

    def execute(self, query, parameters=()):
        if self.backend == "postgres":
            query = query.replace("?", "%s")

        return self.connection.execute(query, parameters)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def get_db_connection():

    if DATABASE_BACKEND == "postgres":
        connection = psycopg.connect(
            DATABASE_URL,
            row_factory=dict_row,
        )
        return DatabaseConnection(connection, "postgres")

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return DatabaseConnection(connection, "sqlite")


def initialize_chat_database():

    connection = get_db_connection()

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                thread_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        if DATABASE_BACKEND == "postgres":
            message_id_column = "BIGSERIAL PRIMARY KEY"
        else:
            message_id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"

        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id {message_id_column},
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(thread_id)
                    REFERENCES chats(thread_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_chat_messages_thread_id
            ON chat_messages(thread_id)
        """)

        connection.commit()

    finally:
        connection.close()


initialize_chat_database()


# -------------------------------------
# REQUEST AND RESPONSE MODELS
# -------------------------------------

class ChatRequest(BaseModel):

    question: str
    thread_id: str = "default"


class ChatResponse(BaseModel):

    answer: str
    thread_id: str


class RenameChatRequest(BaseModel):

    title: str


# -------------------------------------
# CHAT HISTORY HELPERS
# -------------------------------------

def save_chat_message(
    thread_id: str,
    role: str,
    content: str
):

    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, default=str)

    now = datetime.now(timezone.utc).isoformat()

    connection = get_db_connection()

    try:

        chat = connection.execute(
            "SELECT thread_id FROM chats WHERE thread_id = ?",
            (thread_id,)
        ).fetchone()

        if not chat:

            title = (
                content.strip().replace("\n", " ")[:60]
                if role == "user"
                else "New conversation"
            )

            connection.execute(
                """
                INSERT INTO chats (
                    thread_id,
                    title,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (thread_id, title, now, now)
            )

        else:

            connection.execute(
                """
                UPDATE chats
                SET updated_at = ?
                WHERE thread_id = ?
                """,
                (now, thread_id)
            )

        connection.execute(
            """
            INSERT INTO chat_messages (
                thread_id,
                role,
                content,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (thread_id, role, content, now)
        )

        connection.commit()

    finally:
        connection.close()


# -------------------------------------
# ROOT AND HEALTH
# -------------------------------------

@app.get("/")
def root():

    return {
        "message": "LURA.AI API is running!"
    }


@app.get("/health")
def health():

    with generation_lock:
        active_count = len(active_generations)

    return {
        "status": "healthy",
        "chat_history": "enabled",
        "streaming": "enabled",
        "cancellation": "enabled",
        "active_generations": active_count
    }



# -------------------------------------
# STANDARD CHAT ENDPOINT
# -------------------------------------

@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):

    try:

        if not request.question.strip():

            raise HTTPException(
                status_code=400,
                detail="Question cannot be empty."
            )

        if not request.thread_id.strip():

            raise HTTPException(
                status_code=400,
                detail="Thread ID cannot be empty."
            )

        # Save user message
        save_chat_message(
            request.thread_id,
            "user",
            request.question
        )

        # Generate AI response
        answer = agent.run(
            question=request.question,
            thread_id=request.thread_id
        )

        # Normalize Gemini content blocks into a plain text response
        if isinstance(answer, list):

            answer = "\n".join(
                block.get("text", "")
                for block in answer
                if isinstance(block, dict)
                and block.get("type") == "text"
            ).strip()

        elif isinstance(answer, dict):

            answer = answer.get("text") or json.dumps(
                answer,
                ensure_ascii=False,
                default=str
            )

        elif not isinstance(answer, str):

            answer = str(answer)

        # Save assistant response
        save_chat_message(
            request.thread_id,
            "assistant",
            answer
        )

        return ChatResponse(
            answer=answer,
            thread_id=request.thread_id
        )

    except HTTPException:
        raise

    except Exception as error:

        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )





# -------------------------------------
# CANCEL GENERATION ENDPOINT
# -------------------------------------

@app.post("/chat/cancel/{thread_id}")
def cancel_generation(thread_id: str):

    if not thread_id.strip():

        raise HTTPException(
            status_code=400,
            detail="Thread ID cannot be empty."
        )

    with generation_lock:

        cancel_event = active_generations.get(thread_id)

        if cancel_event is None:

            return {
                "message": "No active generation found.",
                "thread_id": thread_id,
                "cancelled": False
            }

        cancel_event.set()

    print(
        f"[Cancellation] Stop requested for conversation: {thread_id}"
    )

    return {
        "message": "Generation cancellation requested.",
        "thread_id": thread_id,
        "cancelled": True
    }


# -------------------------------------
# STREAMING CHAT ENDPOINT
# -------------------------------------

@app.post("/chat/stream")
def stream_chat(request: ChatRequest):

    if not request.question.strip():

        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty."
        )

    if not request.thread_id.strip():

        raise HTTPException(
            status_code=400,
            detail="Thread ID cannot be empty."
        )

    cancel_event = Event()

    # Prevent overlapping generations in the same conversation.
    with generation_lock:

        if request.thread_id in active_generations:

            raise HTTPException(
                status_code=409,
                detail="A response is already being generated for this conversation."
            )

        active_generations[request.thread_id] = cancel_event

    def generate():

        complete_answer = ""
        stream_iterator = None
        assistant_saved = False

        try:

            save_chat_message(
                request.thread_id,
                "user",
                request.question
            )

            stream_iterator = iter(
                agent.stream(
                    question=request.question,
                    thread_id=request.thread_id,
                    cancel_event=cancel_event
                )
            )

            for token in stream_iterator:

                if cancel_event.is_set():
                    break

                if not token:
                    continue

                complete_answer += token

                yield (
                    "data: "
                    + json.dumps(
                        {"token": token},
                        ensure_ascii=False
                    )
                    + "\n\n"
                )

            # Save any generated response, including partial output.
            if complete_answer:

                save_chat_message(
                    request.thread_id,
                    "assistant",
                    complete_answer
                )

                assistant_saved = True

            if cancel_event.is_set():

                print(
                    f"[Cancellation] Generation stopped: "
                    f"{request.thread_id}"
                )

                yield (
                    "data: "
                    + json.dumps({
                        "cancelled": True,
                        "thread_id": request.thread_id
                    })
                    + "\n\n"
                )

            else:

                yield (
                    "data: "
                    + json.dumps({
                        "done": True,
                        "thread_id": request.thread_id
                    })
                    + "\n\n"
                )

        except GeneratorExit:

            # The client disconnected or aborted the stream.
            print(
                f"[Streaming] Client disconnected: "
                f"{request.thread_id}"
            )

            cancel_event.set()
            raise

        except Exception as error:

            print(
                f"[Streaming] Generation error: {error}"
            )

            yield (
                "data: "
                + json.dumps({
                    "error": str(error)
                })
                + "\n\n"
            )

        finally:

            # Signal cancellation before closing the iterator.
            if not assistant_saved and cancel_event.is_set():

                print(
                    "[Streaming] Finalizing interrupted generation."
                )

            if stream_iterator is not None:

                close_method = getattr(
                    stream_iterator,
                    "close",
                    None
                )

                if callable(close_method):

                    close_method()

            # If the client disconnected, preserve partial output.
            if complete_answer and not assistant_saved:

                try:

                    save_chat_message(
                        request.thread_id,
                        "assistant",
                        complete_answer
                    )

                    print(
                        "[Streaming] Partial response saved."
                    )

                except Exception as error:

                    print(
                        f"[Streaming] Could not save partial response: "
                        f"{error}"
                    )

            with generation_lock:

                if active_generations.get(request.thread_id) is cancel_event:

                    del active_generations[request.thread_id]

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# -------------------------------------
# LIST RECENT CHATS
# -------------------------------------

@app.get("/chats")
def get_recent_chats():

    connection = get_db_connection()

    try:

        rows = connection.execute(
            """
            SELECT
                c.thread_id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM chats c
            LEFT JOIN chat_messages m
                ON c.thread_id = m.thread_id
            GROUP BY c.thread_id
            ORDER BY c.updated_at DESC
            """
        ).fetchall()

        return {
            "chats": [dict(row) for row in rows]
        }

    finally:
        connection.close()


# -------------------------------------
# LOAD A PREVIOUS CONVERSATION
# -------------------------------------

@app.get("/chats/{thread_id}")
def get_chat(thread_id: str):

    connection = get_db_connection()

    try:

        chat_record = connection.execute(
            """
            SELECT *
            FROM chats
            WHERE thread_id = ?
            """,
            (thread_id,)
        ).fetchone()

        if not chat_record:

            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        messages = connection.execute(
            """
            SELECT role, content, created_at
            FROM chat_messages
            WHERE thread_id = ?
            ORDER BY id ASC
            """,
            (thread_id,)
        ).fetchall()

        return {
            "chat": dict(chat_record),
            "messages": [dict(row) for row in messages]
        }

    finally:
        connection.close()


# -------------------------------------
# RENAME A CONVERSATION
# -------------------------------------

@app.patch("/chats/{thread_id}")
def rename_chat(
    thread_id: str,
    request: RenameChatRequest
):

    title = request.title.strip()

    if not title:

        raise HTTPException(
            status_code=400,
            detail="Chat title cannot be empty."
        )

    if len(title) > 100:

        raise HTTPException(
            status_code=400,
            detail="Chat title cannot exceed 100 characters."
        )

    connection = get_db_connection()

    try:

        cursor = connection.execute(
            """
            UPDATE chats
            SET title = ?
            WHERE thread_id = ?
            """,
            (title, thread_id)
        )

        connection.commit()

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        return {
            "message": "Conversation renamed successfully.",
            "thread_id": thread_id,
            "title": title
        }

    finally:
        connection.close()


# -------------------------------------
# DELETE A CONVERSATION
# -------------------------------------

@app.delete("/chats/{thread_id}")
def delete_chat(thread_id: str):

    with generation_lock:

        cancel_event = active_generations.get(thread_id)

        if cancel_event is not None:
            cancel_event.set()

    connection = get_db_connection()

    try:

        cursor = connection.execute(
            "DELETE FROM chats WHERE thread_id = ?",
            (thread_id,)
        )

        connection.commit()

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        return {
            "message": "Conversation deleted successfully.",
            "thread_id": thread_id
        }

    finally:
        connection.close()


# -------------------------------------
# DOCUMENT UPLOAD
# -------------------------------------


@app.post("/upload")
def upload_document(file: UploadFile = File(...)):

    original_name = Path(file.filename or "").name
    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Supported formats: PDF, TXT, MD, CSV, DOC, DOCX, XLS, XLSX, PPT, PPTX, JPG, JPEG, PNG."
        )

    content = file.file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size cannot exceed 25 MB."
        )


    # Generate a stable unique identifier for this uploaded document.
    document_id = uuid4().hex

    unique_name = f"{document_id}{extension}"
    object_key = f"documents/{unique_name}"

    content_types = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

    content_type = content_types.get(
    extension,
    "application/octet-stream",
)

    temp_path = None
    uploaded_to_tigris = False
    registration_attempted = False
    document_registered = False
    safe_to_delete_tigris = True

    try:
        # Step 1: Store the original document in Tigris.
        tigris_storage.upload_file(
            file_content=content,
            object_key=object_key,
            content_type=content_type,
        )
        uploaded_to_tigris = True

        # Step 2: Create a temporary local file for ingestion.
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=extension,
            delete=False,
        ) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        # Step 3: Extract chunks and generate embeddings.
        records = ingestion_pipeline.ingest_file(
            str(temp_path),
            document_id=document_id,
            original_name=original_name,
        )

        if not records:
            raise ValueError(
                "No readable text was found in the uploaded document."
            )

        # Step 4: Register the document in Neon.
        registration_attempted = True

        vector_store.register_document(
            document_id=document_id,
            filename=original_name,
            storage_key=object_key,
            vector_source=original_name,
            file_type=extension.lstrip("."),
            chunks_count=len(records),
        )

        document_registered = True

        # Step 5: Store document vectors in Neon.
        vector_store.add_records(records)

        return {
            "message": "Document uploaded and indexed successfully!",
            "document_id": document_id,
            "filename": original_name,
            "storage_key": object_key,
            "chunks_processed": len(records),
            "total_chunks_in_database": vector_store.count()
        }

    except Exception as error:

        print("\n========== UPLOAD ERROR TRACEBACK ==========")
        traceback.print_exc()
        print("========== END UPLOAD ERROR ===============\n")

        # Roll back the document registration and its vectors.
        if document_registered:
            try:
                vector_store.delete_document_records(document_id)

                print(
                    f"[Upload Cleanup] Neon records removed: "
                    f"{document_id}"
                )

            except Exception:
                safe_to_delete_tigris = False

                print(
                    "[Upload Cleanup] Neon cleanup failed. "
                    "Preserving the Tigris object to avoid "
                    "a broken document reference."
                )
                traceback.print_exc()

        elif registration_attempted:
            # Registration outcome may be uncertain.
            safe_to_delete_tigris = False

            print(
                "[Upload Cleanup] Registration outcome uncertain. "
                "Preserving the Tigris object."
            )

        # Delete the Tigris object only when database cleanup is safe.
        if uploaded_to_tigris and safe_to_delete_tigris:
            try:
                tigris_storage.delete_file(object_key)
                print("[Upload Cleanup] Tigris object removed.")

            except Exception:
                print(
                    "[Upload Cleanup] Tigris object cleanup failed."
                )
                traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(error)}"
        )

    finally:
        # Always remove the temporary local file.
        if temp_path and temp_path.exists():
            temp_path.unlink()

        file.file.close()


@app.get("/documents")
def list_documents():

    try:
        documents = vector_store.get_all_documents()

        return {
            "documents": documents,
            "total": len(documents),
        }

    except Exception as error:
        print("\n========== DOCUMENT LIST ERROR ==========")
        traceback.print_exc()
        print("========== END DOCUMENT LIST ERROR ======\n")

        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve documents: {str(error)}"
        )

# -------------------------------------
# DOCUMENT DELETION
# -------------------------------------

@app.delete("/documents/{document_id}")
def delete_document(document_id: str):

    try:
        # Step 1: Find the registered document.
        document = vector_store.get_document(document_id)

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        storage_key = document["storage_key"]

        # Step 2: Delete the original file from Tigris.
        tigris_storage.delete_file(storage_key)

        # Step 3: Delete its vectors and registry entry from Neon.
        deleted = vector_store.delete_document_records(document_id)

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="Document was not found in the database."
            )

        return {
            "message": "Document deleted successfully.",
            "document_id": document_id,
            "filename": document["filename"],
        }

    except HTTPException:
        raise

    except Exception as error:
        print("\n========== DOCUMENT DELETION ERROR ==========")
        traceback.print_exc()
        print("========== END DOCUMENT DELETION ERROR ======\n")

        raise HTTPException(
            status_code=500,
            detail=f"Document deletion failed: {str(error)}"
        )
