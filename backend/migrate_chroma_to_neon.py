import os
from dotenv import load_dotenv

load_dotenv(dotenv_path=".env", override=False)

from app.db.vector_store import VectorStore


collection_name = os.getenv(
    "CHROMA_COLLECTION_NAME",
    "enterprise_documents"
).strip()

source = VectorStore(
    persist_directory="data/chroma_db",
    collection_name=collection_name
)

target = VectorStore(
    collection_name=collection_name
)

try:
    data = source.collection.get(
        include=["documents", "metadatas", "embeddings"]
    )

    records = []

    for record_id, document, metadata, embedding in zip(
        data["ids"],
        data["documents"],
        data["metadatas"],
        data["embeddings"]
    ):
        if embedding is None:
            raise RuntimeError(
                f"Missing embedding for record: {record_id}"
            )

        records.append({
            "id": record_id,
            "text": document,
            "metadata": metadata,
            "embedding": embedding.tolist()
        })

    print("Source records:", len(records))

    target.add_records(records)

    source_ids = set(data["ids"])

    target_rows = target.connection.execute(
        """
        SELECT id, document, metadata, embedding
        FROM lura_document_vectors
        WHERE collection_name = %s
        """,
        (collection_name,)
    ).fetchall()

    target_ids = {row[0] for row in target_rows}

    if source_ids != target_ids:
        raise RuntimeError(
            "Migration verification failed. "
            f"Missing: {len(source_ids - target_ids)}, "
            f"Unexpected: {len(target_ids - source_ids)}"
        )

    source_records = {
        record["id"]: record for record in records
    }

    for record_id, document, metadata, embedding in target_rows:
        original = source_records[record_id]

        if document != original["text"]:
            raise RuntimeError(
                f"Document mismatch: {record_id}"
            )

        if metadata != {
            "source": str(original["metadata"]["source"]),
            "file_type": str(original["metadata"]["file_type"]),
            "page": original["metadata"].get("page") or 0
        }:
            raise RuntimeError(
                f"Metadata mismatch: {record_id}"
            )

        if len(embedding) != 768:
            raise RuntimeError(
                f"Invalid embedding dimensions: {record_id}"
            )

    print("Migration verification: SUCCESS")
    print("Migrated records:", len(target_ids))
    print("Embedding dimensions: 768")
    print("Original ChromaDB records: PRESERVED")

finally:
    target.close()
