import httpx
from langchain_core.embeddings import Embeddings
from pydantic import TypeAdapter

BATCH_SIZE = 16
VECTOR_PAYLOAD = TypeAdapter(list[list[float]])


class EmbeddingError(RuntimeError):
    pass


class OllamaEmbeddings(Embeddings):
    def __init__(self, model: str, base_url: str):
        self.model = model
        self.url = f"{base_url.rstrip('/')}/api/embed"
        self.is_embeddinggemma = model.split(":", 1)[0] == "embeddinggemma"
        self.profile = f"ollama:{model}:search-v1"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        try:
            with httpx.Client(timeout=60, trust_env=False) as client:
                for offset in range(0, len(texts), BATCH_SIZE):
                    batch = texts[offset : offset + BATCH_SIZE]
                    response = client.post(self.url, json={
                        "model": self.model, "input": batch, "truncate": False,
                    })
                    response.raise_for_status()
                    payload = VECTOR_PAYLOAD.validate_python(response.json()["embeddings"])
                    if len(payload) != len(batch):
                        raise EmbeddingError("Ollama a retourné un nombre inattendu de vecteurs.")
                    vectors.extend(payload)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise EmbeddingError("Impossible de générer les embeddings avec Ollama.") from error
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        inputs = [f"title: none | text: {text}" for text in texts] if self.is_embeddinggemma else texts
        return self._embed(inputs)

    def embed_query(self, text: str) -> list[float]:
        query = f"task: search result | query: {text}" if self.is_embeddinggemma else text
        return self._embed([query])[0]
