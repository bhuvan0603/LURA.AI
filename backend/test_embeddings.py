
import ollama

print("Testing local embedding model...")

try:
    response = ollama.embeddings(
        model="nomic-embed-text",
        prompt="Agentic Enterprise Knowledge Assistant"
    )

    embedding = response["embedding"]

    print("\nEmbedding generated successfully!")
    print("Vector dimensions:", len(embedding))
    print("First 5 values:", embedding[:5])

except Exception as error:
    print("\nEmbedding test failed!")
    print("Error:", error)
