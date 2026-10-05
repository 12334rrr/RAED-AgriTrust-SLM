"""Lexical and dense retrieval with reciprocal rank fusion.

This module implements two published algorithms from their published
definitions and copies no upstream source code:

* Okapi BM25 scoring, as described in Robertson and Zaragoza, "The Probabilistic
  Relevance Framework: BM25 and Beyond" (2009).
* Reciprocal rank fusion, as described in Cormack, Clarke and Buettcher,
  "Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning
  Methods" (SIGIR 2009).

Everything is standard library only. Ties are broken by chunk id so that a run
is reproducible regardless of dictionary or sort stability details.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Protocol, Sequence

from .text import Tokenizer

DEFAULT_RRF_K = 60


@dataclass(frozen=True)
class RankedChunk:
    """One retrieval hit. ``rank`` is 1-based and unique within a ranking."""

    chunk_id: str
    score: float
    rank: int


class Retriever(Protocol):
    """Everything the evaluation harness is allowed to call."""

    retriever_id: str

    def retrieve(self, query: str, top_k: int) -> list[RankedChunk]:
        ...


def _rank(scores: dict[str, float], top_k: int) -> list[RankedChunk]:
    """Order by descending score then ascending chunk id, and number the hits."""
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [
        RankedChunk(chunk_id=chunk_id, score=score, rank=position)
        for position, (chunk_id, score) in enumerate(ordered[:top_k], start=1)
    ]


class BM25Index:
    """In-memory Okapi BM25 over an explicit document set.

    The inverse document frequency uses the ``ln(1 + (N - df + 0.5)/(df + 0.5))``
    form, which stays positive for terms that appear in every document. This is a
    research baseline sized for pilot collections; it holds every posting in
    memory and is not a replacement for a dedicated search engine at the million
    chunk scale.
    """

    def __init__(
        self,
        documents: Iterable[tuple[str, str]],
        tokenizer: Tokenizer,
        *,
        k1: float = 1.2,
        b: float = 0.75,
    ) -> None:
        if k1 <= 0.0:
            raise ValueError("k1 must be positive")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must lie between 0 and 1")
        self.tokenizer = tokenizer
        self.k1 = k1
        self.b = b
        self._ids: list[str] = []
        self._term_frequencies: list[dict[str, int]] = []
        self._document_frequency: dict[str, int] = {}
        self._lengths: list[int] = []
        seen: set[str] = set()
        for chunk_id, text in documents:
            if not chunk_id:
                raise ValueError("chunk_id must not be empty")
            if chunk_id in seen:
                raise ValueError(f"duplicate chunk_id in index: {chunk_id}")
            seen.add(chunk_id)
            tokens = tokenizer.tokenize(text)
            frequencies: dict[str, int] = {}
            for token in tokens:
                frequencies[token] = frequencies.get(token, 0) + 1
            self._ids.append(chunk_id)
            self._term_frequencies.append(frequencies)
            self._lengths.append(len(tokens))
            for token in frequencies:
                self._document_frequency[token] = self._document_frequency.get(token, 0) + 1
        self._position = {chunk_id: index for index, chunk_id in enumerate(self._ids)}
        total = sum(self._lengths)
        self._average_length = total / len(self._ids) if self._ids else 0.0

    def __len__(self) -> int:
        return len(self._ids)

    def search(self, query: str, top_k: int) -> list[RankedChunk]:
        """Return at most ``top_k`` chunks with a strictly positive score."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        if not self._ids:
            return []
        scores: dict[str, float] = {}
        for token in set(self.tokenizer.tokenize(query)):
            document_frequency = self._document_frequency.get(token)
            if not document_frequency:
                continue
            idf = _bm25_idf(len(self._ids), document_frequency)
            for position, frequencies in enumerate(self._term_frequencies):
                frequency = frequencies.get(token)
                if not frequency:
                    continue
                chunk_id = self._ids[position]
                scores[chunk_id] = scores.get(chunk_id, 0.0) + idf * _bm25_term(
                    frequency, self._lengths[position], self._average_length, self.k1, self.b
                )
        return _rank(scores, top_k)


class BM25Retriever:
    """Adapter exposing :class:`BM25Index` through the :class:`Retriever` protocol."""

    def __init__(self, index: BM25Index, *, retriever_id: str = "bm25") -> None:
        self.index = index
        self.retriever_id = retriever_id

    def retrieve(self, query: str, top_k: int) -> list[RankedChunk]:
        return self.index.search(query, top_k)


class VectorIndex:
    """Exact nearest-neighbour search over pre-computed, L2-normalised vectors.

    Vectors are supplied by the caller, so this class never loads a model. At
    pilot scale an exhaustive scan is exact and adequate; the architecture notes
    require a real load test before any approximate index is trusted at the
    million chunk scale.
    """

    def __init__(self, vectors: dict[str, Sequence[float]]) -> None:
        if not vectors:
            raise ValueError("VectorIndex requires at least one vector")
        self._ids: list[str] = []
        self._vectors: list[tuple[float, ...]] = []
        dimensions: int | None = None
        for chunk_id, vector in vectors.items():
            if not chunk_id:
                raise ValueError("chunk_id must not be empty")
            values = tuple(float(value) for value in vector)
            if dimensions is None:
                dimensions = len(values)
            elif len(values) != dimensions:
                raise ValueError("all vectors must share one dimensionality")
            self._ids.append(chunk_id)
            self._vectors.append(values)
        self.dimensions = dimensions or 0

    def __len__(self) -> int:
        return len(self._ids)

    def search(self, query_vector: Sequence[float], top_k: int) -> list[RankedChunk]:
        """Return at most ``top_k`` chunks with a strictly positive dot product.

        Chunks whose similarity is zero or negative are dropped rather than
        ranked, mirroring :meth:`BM25Index.search`. For L2-normalised vectors a
        negative score means the chunk points away from the query, so dropping
        it is normally what is wanted; if a downstream use ever needs those
        chunks, this is the behaviour to change deliberately.
        """
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        query = tuple(float(value) for value in query_vector)
        if len(query) != self.dimensions:
            raise ValueError("query vector dimensionality does not match the index")
        scores: dict[str, float] = {}
        for chunk_id, vector in zip(self._ids, self._vectors):
            score = sum(left * right for left, right in zip(vector, query))
            if score > 0.0:
                scores[chunk_id] = score
        return _rank(scores, top_k)


class DenseRetriever:
    """Adapter turning a text embedder plus a vector index into a retriever."""

    def __init__(self, embedder, index: VectorIndex, *, retriever_id: str = "dense") -> None:
        self.embedder = embedder
        self.index = index
        self.retriever_id = retriever_id

    def retrieve(self, query: str, top_k: int) -> list[RankedChunk]:
        vector = self.embedder.encode([query])[0]
        return self.index.search(vector, top_k)


def rrf_fuse(
    rankings: Sequence[Sequence[RankedChunk]],
    *,
    k: int = DEFAULT_RRF_K,
    weights: Sequence[float] | None = None,
    top_k: int | None = None,
) -> list[RankedChunk]:
    """Reciprocal rank fusion of several rankings.

    Each ranking contributes ``weight / (k + rank)`` for every chunk it contains.
    A chunk absent from a ranking simply contributes nothing from it. ``k`` must
    be at least 1; the usual default of 60 damps the influence of top ranks.
    """
    if k < 1:
        raise ValueError("RRF k must be at least 1")
    if top_k is not None and top_k < 1:
        raise ValueError("top_k must be at least 1 when given")
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("weights must match the number of rankings")
    effective = list(weights) if weights is not None else [1.0] * len(rankings)
    scores: dict[str, float] = {}
    for ranking, weight in zip(rankings, effective):
        if weight == 0.0:
            continue
        for hit in ranking:
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + weight / (k + hit.rank)
    limit = len(scores) if top_k is None else top_k
    return _rank(scores, limit)


class HybridRetriever:
    """Run several retrievers, then fuse their rankings with RRF."""

    def __init__(
        self,
        components: Sequence[tuple[Retriever, float]],
        *,
        candidate_k: int,
        rrf_k: int = DEFAULT_RRF_K,
        retriever_id: str = "hybrid-rrf",
    ) -> None:
        if not components:
            raise ValueError("HybridRetriever requires at least one component")
        if candidate_k < 1:
            raise ValueError("candidate_k must be at least 1")
        self.components = list(components)
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k
        self.retriever_id = retriever_id

    def retrieve(self, query: str, top_k: int) -> list[RankedChunk]:
        rankings = [retriever.retrieve(query, self.candidate_k) for retriever, _ in self.components]
        weights = [weight for _, weight in self.components]
        return rrf_fuse(rankings, k=self.rrf_k, weights=weights, top_k=top_k)


def _bm25_idf(document_count: int, document_frequency: int) -> float:
    return math.log(1.0 + (document_count - document_frequency + 0.5) / (document_frequency + 0.5))


def _bm25_term(
    frequency: int,
    length: int,
    average_length: float,
    k1: float,
    b: float,
) -> float:
    if average_length == 0.0:
        return 0.0
    denominator = frequency + k1 * (1.0 - b + b * length / average_length)
    return frequency * (k1 + 1.0) / denominator
