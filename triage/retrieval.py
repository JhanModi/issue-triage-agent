"""Search indexes behind the tools.

Order, one change at a time (steps 2 and 3 are Experiment 3 variants):
  1. BM25 only (now). Strong on issue titles, error messages and stack traces.
  2. Hybrid: BM25 + embeddings.
  3. Hybrid + reranker.

A few thousand issues fit in memory: numpy, no vector database server.
"""

from datetime import datetime
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer


class SearchIndex:
    """BM25 over an in-memory list of documents (past issues, release notes or docs passages).

    A document's score is a sum over the query's words. For word t in document d:

        idf(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / average_len))

    idf: rare words count more. tf: how often t appears in d; k1 caps how much
    repeating a word helps. b: how much long documents are penalised.
    """

    def __init__(self, docs: list[dict[str, Any]], k1: float = 1.2, b: float = 0.75) -> None:
        """docs: dicts with at least "text" and "created_at"."""
        self.docs = docs
        self.k1 = k1
        self.vectorizer = CountVectorizer(stop_words="english")
        counts = self.vectorizer.fit_transform(d["text"] for d in docs)  # docs x words
        doc_freq = np.bincount(counts.indices, minlength=counts.shape[1])
        n_docs = len(docs)
        self.idf = np.log(1 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
        lengths = np.asarray(counts.sum(axis=1)).ravel()
        self.length_norm = k1 * (1 - b + b * lengths / lengths.mean())
        self.counts = counts.tocsc()  # by column: for word t, which docs have it and how often
        self.times = np.array([_timestamp(d["created_at"]) for d in docs])

    def search(
        self, query: str, k: int = 5, before: datetime | None = None
    ) -> list[tuple[dict[str, Any], float]]:
        """Top-k (doc, score) pairs. If `before` is set, skip docs created at or after it."""
        scores = np.zeros(len(self.docs))
        for t in self.vectorizer.transform([query]).indices:
            start, end = self.counts.indptr[t], self.counts.indptr[t + 1]
            rows, tf = self.counts.indices[start:end], self.counts.data[start:end]
            scores[rows] += self.idf[t] * tf * (self.k1 + 1) / (tf + self.length_norm[rows])
        if before is not None:
            scores[self.times >= before.timestamp()] = 0
        top = np.argsort(-scores, kind="stable")[:k]
        return [(self.docs[i], float(scores[i])) for i in top if scores[i] > 0]


def _timestamp(value: datetime | str) -> float:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.timestamp()
