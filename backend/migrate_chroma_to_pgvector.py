import os
import chromadb
from dotenv import load_dotenv
from app.db.vector_store import VectorStore

load_dotenv(override=False)

collection_name = os.getenv(
    "CHROMA_COLLECTION_NAME",
    "enterprise_documents_gemini"
).strip()

source_client = chromadb.PersistentClient(
    path="data/chroma_db"
)

source = source_client.get_collection(name=collection_name)
expected_count = source.count()

print(f"Source collection: {collection_name}")
print(f"ChromaDB records: {expected_count}")

target = VectorStore()
print(f"Target backend: {target.backend}")

if target.backend != "postgres":
    raise RuntimeError("Migration target is not PostgreSQL.")

batch_size = 100

try:
    for offset in range(0, expected_count, batch_size):
        batch = source.get(
            limit=batch_size,
            offset=offset,
            include=["documents", "embeddings", "metadatas"]
        )

        records = []

        for i, record_id in enumerate(batch["ids"]):
            embedding = batch["embeddings"][i]

            if hasattr(embedding, "tolist"):
                embedding = embedding.tolist()
            else:
                embedding = list(embedding)

            if len(embedding) != target.dimensions:
                raise ValueError(
                    f"Embedding dimension mismatch for {record_id}: "
                    f"{len(embedding)}"
                )

            records.append({
                "id": record_id,
                "text": batch["documents"][i],
                "embedding": embedding,
                "metadata": batch["metadatas"][i]
            })

        target.add_records(records)
        print(f"Migrated {len(records)} records from offset {offset}")

    migrated_count = target.count()

    print(f"Expected records: {expected_count}")
    print(f"PostgreSQL records: {migrated_count}")

    if migrated_count != expected_count:
        raise RuntimeError("Migration count verification failed.")

    print("CHROMADB TO NEON MIGRATION: SUCCESS")

finally:
    target.close()
