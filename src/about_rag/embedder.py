"""Turn text into vectors with a small, local embedding model.

The model runs through fastembed (ONNX Runtime, no PyTorch), so it stays light enough for
free hosting. Text longer than the model's token limit would be cut off silently, so
`embed_passages` refuses it instead.

Questions and chunks go through separate methods because some models embed them
differently (asymmetric retrieval). Some models expect an instruction in front of each
query (Arctic, mxbai) or of both queries and passages (nomic); fastembed doesn't add them,
so QUERY_PREFIXES and PASSAGE_PREFIXES do. The default, jina-v2-base-en, needs none.
"""

from functools import lru_cache

import numpy as np
from fastembed import TextEmbedding

from about_rag.config import get_settings

EMBED_BATCH_SIZE = 4
RETRIEVAL_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
QUERY_PREFIXES = {
    "snowflake/snowflake-arctic-embed-xs": RETRIEVAL_QUERY_PREFIX,
    "snowflake/snowflake-arctic-embed-s": RETRIEVAL_QUERY_PREFIX,
    "snowflake/snowflake-arctic-embed-m": RETRIEVAL_QUERY_PREFIX,
    "mixedbread-ai/mxbai-embed-large-v1": RETRIEVAL_QUERY_PREFIX,
    "nomic-ai/nomic-embed-text-v1.5": "search_query: ",
    "nomic-ai/nomic-embed-text-v1.5-Q": "search_query: ",
}
PASSAGE_PREFIXES = {
    "nomic-ai/nomic-embed-text-v1.5": "search_document: ",
    "nomic-ai/nomic-embed-text-v1.5-Q": "search_document: ",
}


class Embedder:
    """A loaded embedding model. Loading takes seconds, so build it once and reuse it."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self.query_prefix = QUERY_PREFIXES.get(self.model_name, "")
        self.passage_prefix = PASSAGE_PREFIXES.get(self.model_name, "")
        self._model = TextEmbedding(self.model_name, cache_dir=str(settings.model_cache_dir))
        self.max_tokens: int = self._model.model.tokenizer.truncation["max_length"]
        self.dim: int = self.embed_query("dimension probe").shape[0]

    def count_tokens(self, text: str) -> int:
        """Tokens as the model sees them, including special tokens; capped at `max_tokens`."""
        return self._model.token_count(text)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        """Embed documents (chunks). Returns shape (len(texts), dim)."""
        texts = [self.passage_prefix + text for text in texts]
        # token_count is measured after truncation, so hitting the cap means text was lost.
        too_long = [i for i, text in enumerate(texts) if self.count_tokens(text) >= self.max_tokens]
        if too_long:
            raise ValueError(
                f"texts at positions {too_long} reach the {self.max_tokens}-token limit of "
                f"{self.model_name} and would be truncated; split them into smaller chunks"
            )
        # Small batches: ONNX Runtime keeps its peak memory, and one batch of every chunk
        # took the process from ~0.6 GiB to ~1.8 GiB; batches of 4 stay under 0.8 GiB.
        vectors = self._model.passage_embed(texts, batch_size=EMBED_BATCH_SIZE)
        return normalize(np.array(list(vectors), dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        """Embed one question. Returns shape (dim,)."""
        query = self.query_prefix + text
        return normalize(np.array(next(iter(self._model.query_embed([query]))), dtype=np.float32))


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale vectors to length 1, so the dot product equals cosine similarity.

    Some models (nomic, granite) return unnormalised vectors.
    """
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


@lru_cache
def get_embedder() -> Embedder:
    """Return a single shared Embedder (the model is loaded on first call)."""
    return Embedder()
