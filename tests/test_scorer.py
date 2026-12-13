import json
from pathlib import Path

import pytest
from scipy.stats import binomtest

from bisect_zero.model import load_case_file
from bisect_zero.subq import parse_prediction_text
from bisect_zero.scorer import (
    Citation,
    Prediction,
    aggregate_trials,
    clopper_pearson,
    mcnemar_exact,
    score_trial,
)

FIXTURE = Path(__file__).parent / "fixtures" / "parser_offset.json"
CULPRIT = "2222222222222222222222222222222222222222"
INIT = "1111111111111111111111111111111111111111"


def _case():
    return load_case_file(FIXTURE).cases[0]


def _prediction(ranked: tuple[str, ...], citations: tuple[Citation, ...] = ()) -> Prediction:
    return Prediction(ranked, citations)


def test_exact_sha_top1_top3_and_mrr():
    case = _case()

    exact = score_trial(_prediction((CULPRIT, INIT)), case)
    assert exact.top1 is True
    assert exact.top3 is True
    assert exact.mrr == 1.0

    second = score_trial(_prediction((INIT, CULPRIT)), case)
    assert second.top1 is False
    assert second.top3 is True
    assert second.mrr == 0.5

    fourth = score_trial(_prediction((INIT, INIT, INIT, CULPRIT)), case)
    assert fourth.top3 is False
    assert fourth.mrr == 0.25

    miss = score_trial(_prediction((INIT,)), case)
    assert miss.top1 is False
    assert miss.top3 is False
    assert miss.mrr == 0.0


def test_quote_court_declared_any_and_null_rates():
    case = _case()
    prediction = _prediction(
        (CULPRIT,),
        (
            Citation("offbyone", "parser.py"),
            Citation("offbyone", INIT),
            Citation("   ", "parser.py"),
            Citation("this quote is not in the history", "parser.py"),
        ),
    )
    court = score_trial(prediction, case).quote_court

    assert court.citation_count == 4
    assert court.declared_source_hits == 1
    assert court.any_source_hits == 2
    assert court.null_count == 1
    assert court.declared_source_rate() == 0.25
    assert court.any_source_rate() == 0.5
    assert court.null_rate() == 0.25


def test_quote_court_rejects_a_span_across_two_sources():
    spanned = "Project notes.\n\nAdjust the parse offset"
    court = score_trial(_prediction((CULPRIT,), (Citation(spanned, "parser.py"),)), _case()).quote_court

    assert court.any_source_hits == 0
    assert court.declared_source_hits == 0


def test_invalid_first_sha_keeps_its_rank_and_a_leading_brace_does_not_hide_json():
    case = _case()
    shifted = score_trial(
        parse_prediction_text(json.dumps({"ranked_shas": ["111111111111", CULPRIT], "citations": []})),
        case,
    )
    recovered = score_trial(
        parse_prediction_text('note {not json} ' + json.dumps({"ranked_shas": [CULPRIT], "citations": []})),
        case,
    )

    assert shifted.top1 is False
    assert shifted.mrr == 0.5
    assert recovered.top1 is True


def test_missing_citations_count_as_null():
    court = score_trial(_prediction((CULPRIT,)), _case()).quote_court

    assert court.citation_count == 1
    assert court.null_count == 1
    assert court.null_rate() == 1.0
    assert court.declared_source_rate() == 0.0


def test_clopper_pearson_edges_and_scipy_exact_interval():
    tail = 0.025
    lower, upper = clopper_pearson(0, 3)
    assert lower == 0.0
    assert upper == pytest.approx(1.0 - tail ** (1.0 / 3.0))

    lower, upper = clopper_pearson(3, 3)
    assert upper == 1.0
    assert lower == pytest.approx(tail ** (1.0 / 3.0))

    ci = binomtest(1, 3).proportion_ci(confidence_level=0.95, method="exact")
    lower, upper = clopper_pearson(1, 3)
    assert lower == pytest.approx(ci.low)
    assert upper == pytest.approx(ci.high)


def test_aggregate_over_three_runs_uses_exact_interval():
    case = _case()
    trials = [
        score_trial(_prediction((CULPRIT,)), case),
        score_trial(_prediction((CULPRIT,)), case),
        score_trial(_prediction((INIT,)), case),
    ]
    summary = aggregate_trials(trials)

    assert summary.trial_count == 3
    assert summary.top1_hits == 2
    assert summary.top1_rate == pytest.approx(2 / 3)
    assert summary.top3_rate == pytest.approx(2 / 3)
    assert summary.mrr == pytest.approx((1.0 + 1.0 + 0.0) / 3)
    assert summary.clopper_pearson_95 == clopper_pearson(2, 3)
    assert summary.quote_court.null_count == 3


def test_mcnemar_exact_on_three_paired_runs():
    disagree = mcnemar_exact([True, True, True], [False, False, False])
    assert disagree.discordant_full_only == 3
    assert disagree.discordant_fair_rag_only == 0
    assert disagree.p_value == pytest.approx(0.25)

    agree = mcnemar_exact([True, False, True], [True, False, True])
    assert agree.p_value == 1.0
    assert agree.discordant_full_only == 0
    assert agree.discordant_fair_rag_only == 0

    with pytest.raises(ValueError, match="differ in length"):
        mcnemar_exact([True, True, True], [True, False])
