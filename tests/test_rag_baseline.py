import sys
import types
from pathlib import Path

from bisect_zero.model import load_case_file
from bisect_zero.rag_baseline import (
    RERANKER_MODEL,
    FastEmbedReranker,
    LexicalReranker,
    chunk_case,
    prediction_from_ranking,
    provenance_records,
    rank_chunks,
)
from bisect_zero.scorer import quote_court

FIXTURE = Path(__file__).parent / "fixtures" / "parser_offset.json"
CULPRIT = "2222222222222222222222222222222222222222"
SIDE = "5555555555555555555555555555555555555555"
BOUNDARY = "3333333333333333333333333333333333333333"
FILE_TEXT = "def parse(raw):\n    return len(raw) + offbyone\n"


def _case():
    return load_case_file(FIXTURE).cases[0]


class _ScriptedReranker:
    def __init__(self, scores: list[float]) -> None:
        self.scores = scores
        self.seen: list[str] = []

    def score(self, query: str, documents: list[str]) -> list[float]:
        self.seen = list(documents)
        return list(self.scores)


def test_chunks_stay_inside_the_pre_boundary_tree():
    chunks = chunk_case(_case())
    blob = "\n".join(chunk.text for chunk in chunks)

    assert any(chunk.chunk_id == "file:parser.py" and chunk.source_sha == CULPRIT for chunk in chunks)
    assert FILE_TEXT in {chunk.text for chunk in chunks}
    assert SIDE not in blob
    assert BOUNDARY not in blob
    assert "must stay out of the pack" not in blob
    assert "Revert the parse offset" not in blob


def test_lexical_rerank_places_the_culprit_file_first():
    query, ranked = rank_chunks(_case(), LexicalReranker())
    prediction = prediction_from_ranking(ranked)
    top = ranked[0]

    assert "offbyone" in query
    assert top.chunk.chunk_id == "file:parser.py"
    assert top.chunk.source_sha == CULPRIT
    assert top.rank == 1
    assert prediction.ranked_shas[0] == CULPRIT
    assert prediction.citations[0].quote == FILE_TEXT
    assert prediction.citations[0].declared_source == "parser.py"
    court = quote_court(prediction, _case())
    assert court.declared_source_hits == court.citation_count
    assert court.null_count == 0

    records = provenance_records(ranked)
    assert records[0]["rank"] == 1
    assert records[0]["text"] == FILE_TEXT
    assert records[0]["bm25"] > 0
    assert records[0]["rerank"] is not None
    assert [record["rank"] for record in records] == list(range(1, len(records) + 1))


def test_reranker_scores_override_bm25_order():
    case = _case()
    _, baseline = rank_chunks(case, LexicalReranker())
    documents_in_bm25_order = [item.chunk.text for item in baseline if item.rerank is not None]
    scripted = _ScriptedReranker([0.01] * (len(documents_in_bm25_order) - 1) + [9.0])
    _, ranked = rank_chunks(case, scripted)
    prediction = prediction_from_ranking(ranked)

    assert scripted.seen[0] == FILE_TEXT
    assert ranked[0].chunk.text == scripted.seen[-1]
    assert ranked[0].chunk.source_sha != CULPRIT
    assert prediction.ranked_shas[0] != CULPRIT


def test_fastembed_reranker_requests_bge_base(monkeypatch):
    captured: dict[str, object] = {}

    class FakeEncoder:
        def __init__(self, model_name: str) -> None:
            captured["model_name"] = model_name

        def rerank(self, query: str, documents: list[str]) -> list[float]:
            captured["query"] = query
            return [float(index) for index, _document in enumerate(documents)]

    package = types.ModuleType("fastembed")
    rerank_pkg = types.ModuleType("fastembed.rerank")
    cross = types.ModuleType("fastembed.rerank.cross_encoder")
    cross.TextCrossEncoder = FakeEncoder
    monkeypatch.setitem(sys.modules, "fastembed", package)
    monkeypatch.setitem(sys.modules, "fastembed.rerank", rerank_pkg)
    monkeypatch.setitem(sys.modules, "fastembed.rerank.cross_encoder", cross)

    scores = FastEmbedReranker().score("offbyone", ["alpha", "beta"])

    assert captured["model_name"] == RERANKER_MODEL
    assert captured["query"] == "offbyone"
    assert scores == [0.0, 1.0]
