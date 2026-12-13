from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from scipy.stats import beta, binomtest

from bisect_zero.history import included_commits, tree_files
from bisect_zero.model import Case


@dataclass(frozen=True)
class Citation:
    quote: str
    declared_source: str | None


@dataclass(frozen=True)
class Prediction:
    ranked_shas: tuple[str, ...]
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class QuoteCourt:
    citation_count: int
    declared_source_hits: int
    any_source_hits: int
    null_count: int

    def declared_source_rate(self) -> float:
        return _rate(self.declared_source_hits, self.citation_count)

    def any_source_rate(self) -> float:
        return _rate(self.any_source_hits, self.citation_count)

    def null_rate(self) -> float:
        return _rate(self.null_count, self.citation_count)


@dataclass(frozen=True)
class TrialScore:
    top1: bool
    top3: bool
    mrr: float
    ranked_shas: tuple[str, ...]
    quote_court: QuoteCourt


@dataclass(frozen=True)
class Aggregate:
    trial_count: int
    top1_hits: int
    top1_rate: float
    top3_rate: float
    mrr: float
    clopper_pearson_95: tuple[float, float]
    quote_court: QuoteCourt


@dataclass(frozen=True)
class McNemarResult:
    p_value: float
    discordant_full_only: int
    discordant_fair_rag_only: int


def _rate(hits: int, total: int) -> float:
    if total == 0:
        return 0.0
    return hits / total


def legal_source_texts(case: Case) -> dict[str, str]:
    texts: dict[str, str] = {}
    for commit in included_commits(case):
        parts = [commit.message, *(blob.content for blob in commit.files)]
        texts[commit.sha] = "\n".join(parts)
    for tree_file in tree_files(case):
        texts[tree_file.path] = tree_file.content
    return texts


def quote_court_sources(prediction: Prediction, texts: dict[str, str]) -> QuoteCourt:
    citations = prediction.citations or (Citation("", None),)
    blobs = list(texts.values())
    declared_hits = 0
    any_hits = 0
    nulls = 0
    for citation in citations:
        if citation.quote.strip() == "":
            nulls += 1
            continue
        if any(citation.quote in blob for blob in blobs):
            any_hits += 1
        source = citation.declared_source
        if source is not None and citation.quote in texts.get(source, ""):
            declared_hits += 1
    return QuoteCourt(len(citations), declared_hits, any_hits, nulls)


def quote_court(prediction: Prediction, case: Case) -> QuoteCourt:
    return quote_court_sources(prediction, legal_source_texts(case))


def score_sha(prediction: Prediction, culprit_sha: str, sources: dict[str, str]) -> TrialScore:
    ranked = prediction.ranked_shas
    top1 = bool(ranked) and ranked[0] == culprit_sha
    top3 = culprit_sha in ranked[:3]
    mrr = 0.0
    for index, sha in enumerate(ranked, start=1):
        if sha == culprit_sha:
            mrr = 1.0 / index
            break
    return TrialScore(top1, top3, mrr, ranked, quote_court_sources(prediction, sources))


def score_trial(prediction: Prediction, case: Case) -> TrialScore:
    return score_sha(prediction, case.culprit_sha, legal_source_texts(case))


def clopper_pearson(successes: int, trials: int, confidence: float = 0.95) -> tuple[float, float]:
    if trials < 1:
        raise ValueError("trials must be positive")
    if successes < 0 or successes > trials:
        raise ValueError("successes must be between 0 and trials")
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be between 0 and 1")
    tail = (1.0 - confidence) / 2.0
    lower = 0.0 if successes == 0 else float(beta.ppf(tail, successes, trials - successes + 1))
    upper = 1.0 if successes == trials else float(beta.ppf(1.0 - tail, successes + 1, trials - successes))
    return lower, upper


def aggregate_trials(trials: Sequence[TrialScore]) -> Aggregate:
    if not trials:
        raise ValueError("trials must be non-empty")
    count = len(trials)
    top1_hits = sum(1 for trial in trials if trial.top1)
    top3_hits = sum(1 for trial in trials if trial.top3)
    mrr = sum(trial.mrr for trial in trials) / count
    court = QuoteCourt(
        sum(trial.quote_court.citation_count for trial in trials),
        sum(trial.quote_court.declared_source_hits for trial in trials),
        sum(trial.quote_court.any_source_hits for trial in trials),
        sum(trial.quote_court.null_count for trial in trials),
    )
    return Aggregate(
        count,
        top1_hits,
        top1_hits / count,
        top3_hits / count,
        mrr,
        clopper_pearson(top1_hits, count),
        court,
    )


def mcnemar_exact(full_top1: Sequence[bool], fair_top1: Sequence[bool]) -> McNemarResult:
    if len(full_top1) != len(fair_top1):
        raise ValueError("paired runs differ in length")
    if not full_top1:
        raise ValueError("paired runs must be non-empty")
    full_only = 0
    fair_only = 0
    for left, right in zip(full_top1, fair_top1, strict=True):
        if left and not right:
            full_only += 1
        elif right and not left:
            fair_only += 1
    discordant = full_only + fair_only
    if discordant == 0:
        p_value = 1.0
    else:
        p_value = float(binomtest(full_only, discordant, 0.5, alternative="two-sided").pvalue)
    return McNemarResult(p_value, full_only, fair_only)
