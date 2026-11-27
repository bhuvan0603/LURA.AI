from app.db.vector_store import VectorStore


def test_vector_store_add_and_search(tmp_path):
    store = VectorStore(
        persist_directory=str(tmp_path / "chroma_test"),
        collection_name="test_vectors",
    )

    records = [
        {
            "text": "Employees receive 20 days of paid leave every year.",
            "embedding": [1.0, 0.0, 0.0],
            "metadata": {
                "source": "company_policy.txt",
                "file_type": "txt",
                "page": 1,
            },
        },
        {
            "text": "Employees can work remotely with manager approval.",
            "embedding": [0.0, 1.0, 0.0],
            "metadata": {
                "source": "work_policy.txt",
                "file_type": "txt",
                "page": 2,
            },
        },
    ]

    store.add_records(records)

    assert store.count() == 2

    results = store.search(
        query_embedding=[1.0, 0.0, 0.0],
        n_results=2,
    )

    assert len(results["documents"][0]) == 2
    assert "20 days of paid leave" in results["documents"][0][0]
    assert results["metadatas"][0][0]["source"] == "company_policy.txt"


def test_vector_store_handles_empty_records(tmp_path):
    store = VectorStore(
        persist_directory=str(tmp_path / "empty_test"),
        collection_name="empty_vectors",
    )

    store.add_records([])

    assert store.count() == 0


def test_vector_store_search_on_empty_collection(tmp_path):
    store = VectorStore(
        persist_directory=str(tmp_path / "empty_search"),
        collection_name="empty_search_vectors",
    )

    results = store.search(
        query_embedding=[1.0, 0.0, 0.0],
    )

    assert results["documents"] == [[]]
    assert results["metadatas"] == [[]]
    assert results["distances"] == [[]]
