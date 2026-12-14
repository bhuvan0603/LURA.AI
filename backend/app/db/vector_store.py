import os
import chromadb

from threading import Lock
from psycopg_pool import ConnectionPool
from typing import Any, Dict, List
from dotenv import load_dotenv
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb

_VECTOR_POOLS = {}
_VECTOR_POOLS_LOCK = Lock()

class VectorStore:

    def __init__(
        self,
        persist_directory: str | None = None,
        collection_name: str | None = None
    ):
        load_dotenv(override=False)

        self.collection_name = (
            collection_name
            or os.getenv(
                "CHROMA_COLLECTION_NAME",
                "enterprise_documents"
            ).strip()
        )

        database_url = os.getenv("DATABASE_URL", "").strip()

        self.backend = (
            "postgres"
            if database_url and persist_directory is None
            else "chroma"
        )

        self.client = None
        self.collection = None
        self.pool = None

        if self.backend == "postgres":
            self.dimensions = int(
                os.getenv("GEMINI_EMBEDDING_DIMENSIONS", "768")
            )

            if not 1 <= self.dimensions <= 2000:
                raise ValueError(
                    "Vector dimensions must be between 1 and 2000."
                )

            # Reuse a shared PostgreSQL connection pool.
            with _VECTOR_POOLS_LOCK:
                pool = _VECTOR_POOLS.get(database_url)

                if pool is None:
                    pool = ConnectionPool(
                        conninfo=database_url,
                        min_size=1,
                        max_size=5,
                        kwargs={"prepare_threshold": 0},
                        configure=register_vector,
                        check=ConnectionPool.check_connection,
                        max_lifetime=1800,
                        max_idle=300,
                        open=True,
                    )

                    pool.wait()
                    _VECTOR_POOLS[database_url] = pool

                self.pool = pool

            # Initialize the database tables using a pooled connection.
            with self.pool.connection() as connection:
                connection.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS lura_document_vectors (
                        collection_name TEXT NOT NULL,
                        id TEXT NOT NULL,
                        document TEXT NOT NULL,
                        metadata JSONB NOT NULL,
                        embedding vector({self.dimensions}) NOT NULL,
                        PRIMARY KEY (collection_name, id)
                    )
                    """
                )

                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS lura_documents (
                        document_id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        storage_key TEXT NOT NULL UNIQUE,
                        vector_source TEXT NOT NULL,
                        file_type TEXT NOT NULL,
                        chunks_count INTEGER NOT NULL DEFAULT 0,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )

                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS
                    lura_document_vectors_cosine_idx
                    ON lura_document_vectors
                    USING hnsw (embedding vector_cosine_ops)
                    """
                )

        else:
            self.client = chromadb.PersistentClient(
                path=persist_directory or "data/chroma_db"
            )

            self.collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"}
            )

        print(
            f"[Vector Store] Backend: {self.backend}, "
            f"Collection: {self.collection_name}"
        )



    def add_records(self, records: List[Dict[str, Any]]) -> None:
        if not records:
            return

        ids = []
        documents = []
        embeddings = []
        metadatas = []

        for index, record in enumerate(records):
            metadata = record["metadata"]

            if record.get("id"):
                record_id = record["id"]

            elif metadata.get("document_id"):
                record_id = (
                    f'{metadata["document_id"]}_'
                    f'{metadata.get("page")}_'
                    f'{index}'
                )

            else:
                record_id = (
                    f'{metadata["source"]}_'
                    f'{metadata.get("page")}_'
                    f'{index}'
                )

            ids.append(str(record_id))
            documents.append(record["text"])
            embeddings.append(record["embedding"])


            vector_metadata = {
                "source": str(metadata["source"]),
                "file_type": str(metadata["file_type"]),
                "page": metadata.get("page") or 0
            }

            if metadata.get("document_id"):
                vector_metadata["document_id"] = str(
                    metadata["document_id"]
                )

            metadatas.append(vector_metadata)


        if self.backend == "chroma":
            self.collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas
            )

        else:
            for embedding in embeddings:
                if len(embedding) != self.dimensions:
                    raise ValueError(
                        f"Expected {self.dimensions} dimensions, "
                        f"received {len(embedding)}."
                    )

            with self.pool.connection() as connection:
                for record_id, document, embedding, metadata in zip(
                    ids, documents, embeddings, metadatas
                ):
                    connection.execute(
                        """
                        INSERT INTO lura_document_vectors
                        (collection_name, id, document, metadata, embedding)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (collection_name, id)
                        DO UPDATE SET
                            document = EXCLUDED.document,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                        """,
                        (
                            self.collection_name,
                            record_id,
                            document,
                            Jsonb(metadata),
                            Vector(embedding)
                        )
                    )

        print(f"Stored {len(records)} records successfully!")


    def search(
        self,
        query_embedding: List[float],
        n_results: int = 3
    ) -> Dict[str, Any]:

        if n_results <= 0:
            raise ValueError("n_results must be greater than zero.")

        if self.backend == "chroma":
            count = self.collection.count()

            if count == 0:
                return {
                    "documents": [[]],
                    "metadatas": [[]],
                    "distances": [[]]
                }

            return self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, count)
            )

        if len(query_embedding) != self.dimensions:
            raise ValueError(
                f"Expected {self.dimensions} query dimensions, "
                f"received {len(query_embedding)}."
            )

        with self.pool.connection() as connection:
            rows = connection.execute(
                """
                SELECT document, metadata,
                       embedding <=> %s AS distance
                FROM lura_document_vectors
                WHERE collection_name = %s
                ORDER BY embedding <=> %s
                LIMIT %s
                """,
                (
                    Vector(query_embedding),
                    self.collection_name,
                    Vector(query_embedding),
                    n_results
                )
            ).fetchall()

        return {
            "documents": [[row[0] for row in rows]],
            "metadatas": [[row[1] for row in rows]],
            "distances": [[float(row[2]) for row in rows]]
        }



    def register_document(
        self,
        document_id: str,
        filename: str,
        storage_key: str,
        vector_source: str,
        file_type: str,
        chunks_count: int,
    ) -> None:
        """Register an uploaded document in PostgreSQL."""

        if self.backend != "postgres":
            raise RuntimeError(
                "Document registry currently requires PostgreSQL."
            )

        with self.pool.connection() as connection:
            connection.execute(
                """
                INSERT INTO lura_documents (
                    document_id,
                    filename,
                    storage_key,
                    vector_source,
                    file_type,
                    chunks_count
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    document_id,
                    filename,
                    storage_key,
                    vector_source,
                    file_type,
                    chunks_count,
                )
            )


    def get_document(self, document_id: str):
        """Retrieve a registered document by its unique ID."""

        if self.backend != "postgres":
            raise RuntimeError(
                "Document registry currently requires PostgreSQL."
            )

        with self.pool.connection() as connection:
            row = connection.execute(
                """
                SELECT document_id, filename, storage_key,
                       vector_source, file_type, chunks_count,
                       created_at
                FROM lura_documents
                WHERE document_id = %s
                """,
                (document_id,)
            ).fetchone()

        if row is None:
            return None

        return {
            "document_id": row[0],
            "filename": row[1],
            "storage_key": row[2],
            "vector_source": row[3],
            "file_type": row[4],
            "chunks_count": row[5],
            "created_at": row[6],
        }

    def get_all_documents(self):
        """Retrieve all registered documents."""

        if self.backend != "postgres":
            raise RuntimeError(
                "Document registry currently requires PostgreSQL."
            )

        with self.pool.connection() as connection:
            rows = connection.execute(
                """
                SELECT document_id, filename, file_type,
                chunks_count, created_at
                FROM lura_documents
                ORDER BY created_at DESC
                """
            ).fetchall()

        return [
            {
                "document_id": row[0],
                "filename": row[1],
                "file_type": row[2],
                "chunks_count": row[3],
                "created_at": row[4],
            }
            for row in rows
        ]

    def delete_document_records(self, document_id: str) -> bool:
        """Delete a document and its vectors in one transaction."""

        if self.backend != "postgres":
            raise RuntimeError(
                "Document deletion currently requires PostgreSQL."
            )

        with self.pool.connection() as connection:
            row = connection.execute(
                """
                SELECT document_id
                FROM lura_documents
                WHERE document_id = %s
                FOR UPDATE
                """,
                (document_id,)
            ).fetchone()

            if row is None:
                return False

            connection.execute(
                """
                DELETE FROM lura_document_vectors
                WHERE collection_name = %s
                  AND metadata->>'document_id' = %s
                """,
                (self.collection_name, document_id)
            )

            connection.execute(
                """
                DELETE FROM lura_documents
                WHERE document_id = %s
                """,
                (document_id,)
            )

        return True

    def get_by_source(self, source: str) -> Dict[str, Any]:
        """Retrieve all stored document chunks for a specific source."""

        if self.backend == "chroma":
            return self.collection.get(
                where={"source": source},
                include=["documents", "metadatas"]
            )

        with self.pool.connection() as connection:
            rows = connection.execute(
                """
                SELECT id, document, metadata
                FROM lura_document_vectors
                WHERE collection_name = %s
                  AND metadata->>'source' = %s
                ORDER BY id
                """,
                (self.collection_name, source)
            ).fetchall()

        return {
            "ids": [row[0] for row in rows],
            "documents": [row[1] for row in rows],
            "metadatas": [row[2] for row in rows]
        }



    def count(self) -> int:
        if self.backend == "chroma":
            return self.collection.count()

        with self.pool.connection() as connection:
            result = connection.execute(
                """
                SELECT COUNT(*)
                FROM lura_document_vectors
                WHERE collection_name = %s
                """,
                (self.collection_name,)
            ).fetchone()

        return result[0]



    @classmethod
    def close_all_pools(cls) -> None:
        """Close all shared PostgreSQL connection pools during shutdown."""

        with _VECTOR_POOLS_LOCK:
            pools = list(_VECTOR_POOLS.values())
            _VECTOR_POOLS.clear()

        for pool in pools:
            pool.close()

        print("[Vector Store] PostgreSQL connection pools closed.")
