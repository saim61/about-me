"""Runs the real model (downloaded once into .cache/models). Skip with: pytest -m "not model"."""

from types import SimpleNamespace

import numpy as np
import pytest

from about_rag.embedder import QUERY_PREFIXES, Embedder, get_embedder

pytestmark = pytest.mark.model


def test_vectors_have_model_dimension_and_unit_length():
    embedder = get_embedder()
    vectors = embedder.embed_passages(["Saeem loves hiking.", "Saeem writes Go."])
    assert vectors.shape == (2, embedder.dim) == (2, 768)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)


def test_similar_meaning_lands_closer_than_unrelated_meaning():
    embedder = get_embedder()
    salary, compensation, hiking = embedder.embed_passages(
        ["What is his salary?", "How much compensation does he get paid?", "He loves hiking."]
    )
    assert salary @ compensation > salary @ hiking


def test_the_default_model_needs_no_prefix():
    embedder = get_embedder()
    assert embedder.model_name not in QUERY_PREFIXES
    assert embedder.query_prefix == embedder.passage_prefix == ""


class FakeModel:
    def __init__(self, model_name, cache_dir):
        self.model = SimpleNamespace(tokenizer=SimpleNamespace(truncation={"max_length": 512}))
        self.seen = []

    def token_count(self, text):
        return len(text.split())

    def query_embed(self, texts):
        self.seen += texts
        return [np.ones(4) for _ in texts]

    def passage_embed(self, texts, batch_size):
        self.seen += texts
        return [np.ones(4) for _ in texts]


def test_queries_and_passages_get_their_own_prefixes(monkeypatch):
    monkeypatch.setattr("about_rag.embedder.TextEmbedding", FakeModel)
    embedder = Embedder("nomic-ai/nomic-embed-text-v1.5")
    embedder.embed_passages(["Saeem writes Go."])
    embedder.embed_query("Where did Saeem study?")
    assert embedder._model.seen[-2:] == [
        "search_document: Saeem writes Go.",
        "search_query: Where did Saeem study?",
    ]


def test_text_over_the_token_limit_is_refused():
    embedder = get_embedder()
    with pytest.raises(ValueError, match="token limit"):
        embedder.embed_passages(["short", "word " * (embedder.max_tokens + 10)])
