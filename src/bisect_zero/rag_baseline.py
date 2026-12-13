from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from bisect_zero.history import included_commits, included_issues, tree_files
from bisect_zero.model import Case
from bisect_zero.scorer import Citation, Prediction

RERANKER_MODEL = "BAAI/bge-reranker-base"
CANDIDATE_LIMIT = 20
_TOKEN = re.compile(r"[a-z0-9]+")


class Reranker(Protocol):
    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        pass


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    kind: Literal["commit", "file"]
    source_sha: str
    declared_source: str
    text: str


@dataclass(frozen=True)
class RankedChunk:
    chunk: Chunk
    bm25: float
    rerank: float | None
    rank: int


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def retrieval_query(case: Case) -> str:
    issues = included_issues(case)
    return "\n\n".join(f"{issue.title}\n{issue.body}" for issue in issues)


def chunk_case(case: Case) -> tuple[Chunk, ...]:
    chunks: list[Chunk] = []
    for commit in included_commits(case):
        chunks.append(
            Chunk(
                chunk_id=f"commit:{commit.sha}",
                kind="commit",
                source_sha=commit.sha,
                declared_source=commit.sha,
                text=commit.message,
            )
        )
    for tree_file in tree_files(case):
        chunks.append(
            Chunk(
                chunk_id=f"file:{tree_file.path}",
                kind="file",
                source_sha=tree_file.source_sha,
                declared_source=tree_file.path,
                text=tree_file.content,
            )
        )
    return tuple(chunks)


def bm25_scores(query: str, documents: Sequence[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    tokenized = [tokenize(document) for document in documents]
    count = len(tokenized)
    if count == 0:
        return []
    query_terms = tokenize(query)
    lengths = [len(tokens) for tokens in tokenized]
    average = sum(lengths) / count
    document_frequency: dict[str, int] = {}
    for tokens in tokenized:
        for term in set(tokens):
            document_frequency[term] = document_frequency.get(term, 0) + 1
    scores: list[float] = []
    for tokens, length in zip(tokenized, lengths, strict=True):
        if average == 0 or not query_terms:
            scores.append(0.0)
            continue
        term_frequency: dict[str, int] = {}
        for term in tokens:
            term_frequency[term] = term_frequency.get(term, 0) + 1
        score = 0.0
        for term in query_terms:
            freq = term_frequency.get(term, 0)
            if freq == 0:
                continue
            df = document_frequency[term]
            idf = math.log(1.0 + (count - df + 0.5) / (df + 0.5))
            denominator = freq + k1 * (1.0 - b + b * length / average)
            score += idf * (freq * (k1 + 1.0)) / denominator
        scores.append(score)
    return scores


class LexicalReranker:
    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        terms = tokenize(query)
        scores: list[float] = []
        for document in documents:
            bag = tokenize(document)
            scores.append(float(sum(bag.count(term) for term in terms)))
        return scores


class FastEmbedReranker:
    def __init__(self, encoder: Reranker | None = None, model_name: str = RERANKER_MODEL) -> None:
        self._encoder = encoder
        self.model_name = model_name

    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        docs = list(documents)
        if not docs:
            return []
        encoder = self._load()
        return [float(value) for value in encoder.rerank(query, docs)]

    def _load(self) -> object:
        if self._encoder is not None:
            return self._encoder
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._encoder = TextCrossEncoder(model_name=self.model_name)
        return self._encoder


def drop_leaking_chunks(
    chunks: Sequence[Chunk],
    needles: Sequence[str],
    blocked_shas: Sequence[str] = (),
) -> tuple[Chunk, ...]:
    blocked = {sha.lower() for sha in blocked_shas if sha}
    kept: list[Chunk] = []
    for chunk in chunks:
        if chunk.source_sha.lower() in blocked:
            continue
        lowered = chunk.text.lower()
        if any(needle.lower() in lowered for needle in needles if needle):
            continue
        kept.append(chunk)
    return tuple(kept)


def rank_prepared(
    query: str,
    chunks: Sequence[Chunk],
    reranker: Reranker,
    candidate_limit: int = CANDIDATE_LIMIT,
) -> tuple[RankedChunk, ...]:
    chunk_list = list(chunks)
    if not chunk_list:
        return ()
    scores = bm25_scores(query, [chunk.text for chunk in chunk_list])
    bm25_order = sorted(range(len(chunk_list)), key=lambda index: (-scores[index], chunk_list[index].chunk_id))
    chosen = bm25_order[:candidate_limit]
    rerank_values = list(reranker.score(query, [chunk_list[index].text for index in chosen]))
    if len(rerank_values) != len(chosen):
        raise ValueError("reranker returned a different number of scores")
    rerank_by_index = {index: score for index, score in zip(chosen, rerank_values, strict=True)}
    final = sorted(
        chosen,
        key=lambda index: (-rerank_by_index[index], -scores[index], chunk_list[index].chunk_id),
    )
    rank_by_index = {index: rank for rank, index in enumerate(final, start=1)}
    next_rank = len(final) + 1
    for index in bm25_order:
        if index in rank_by_index:
            continue
        rank_by_index[index] = next_rank
        next_rank += 1
    ranked = tuple(
        RankedChunk(chunk_list[index], scores[index], rerank_by_index.get(index), rank_by_index[index])
        for index in range(len(chunk_list))
    )
    return tuple(sorted(ranked, key=lambda item: item.rank))


def rank_chunks(
    case: Case,
    reranker: Reranker,
    candidate_limit: int = CANDIDATE_LIMIT,
) -> tuple[str, tuple[RankedChunk, ...]]:
    query = retrieval_query(case)
    return query, rank_prepared(query, chunk_case(case), reranker, candidate_limit)


def prediction_from_ranking(ranked: Sequence[RankedChunk], top_k: int = 3) -> Prediction:
    shas: list[str] = []
    seen: set[str] = set()
    citations: list[Citation] = []
    for item in sorted(ranked, key=lambda item: item.rank):
        if item.chunk.source_sha not in seen:
            seen.add(item.chunk.source_sha)
            shas.append(item.chunk.source_sha)
        if item.rerank is not None and len(citations) < top_k:
            citations.append(Citation(item.chunk.text, item.chunk.declared_source))
    return Prediction(tuple(shas), tuple(citations))


def provenance_records(ranked: Sequence[RankedChunk]) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for item in sorted(ranked, key=lambda item: item.rank):
        records.append(
            {
                "chunk_id": item.chunk.chunk_id,
                "kind": item.chunk.kind,
                "source_sha": item.chunk.source_sha,
                "declared_source": item.chunk.declared_source,
                "text": item.chunk.text,
                "bm25": item.bm25,
                "rerank": item.rerank,
                "rank": item.rank,
            }
        )
    return records
