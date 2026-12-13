import hashlib
from pathlib import Path

import pytest

from bisect_zero.history import included_commits, validate_cut
from bisect_zero.model import CaseError, load_case_file
from bisect_zero.packer import leakage_check, pack_case, render_pack
from bisect_zero.tokens import count_tokens

FIXTURE = Path(__file__).parent / "fixtures" / "parser_offset.json"
BOUNDARY = "3333333333333333333333333333333333333333"
CULPRIT = "2222222222222222222222222222222222222222"
INIT = "1111111111111111111111111111111111111111"
AFTER = "4444444444444444444444444444444444444444"
SIDE = "5555555555555555555555555555555555555555"


def test_fixture_pack_passes_leakage_check():
    case = load_case_file(FIXTURE).cases[0]
    pack = pack_case(case)

    assert pack.leakage_check == "PASS"
    assert pack.leakage_hits == ()
    assert pack.included_shas == (INIT, CULPRIT)
    assert pack.sha256 == hashlib.sha256(pack.text.encode("utf-8")).hexdigest()
    assert pack.token_count == count_tokens(pack.text)
    assert BOUNDARY not in pack.text
    assert AFTER not in pack.text
    assert SIDE not in pack.text
    assert "Offset fix shipped" not in pack.text
    assert "Revert the offset change" not in pack.text
    assert "Revert the parse offset" not in pack.text
    assert "must stay out of the pack" not in pack.text
    assert "offbyone" in pack.text
    assert "Wrong return value" in pack.text
    assert CULPRIT in pack.text


def test_poisoned_pack_text_fails_leakage_check():
    case = load_case_file(FIXTURE).cases[0]
    text = render_pack(case) + "\n" + BOUNDARY + "\n"
    report = leakage_check(text, case)

    assert report.status == "FAIL"
    assert BOUNDARY in report.hits


def test_excluded_short_sha_and_subject_fail_when_copied_in():
    case = load_case_file(FIXTURE).cases[0]
    pack = render_pack(case)

    short = leakage_check(pack + "\nFixed by 3333333\n", case)
    subject = leakage_check(pack + "\nRevert the parse offset\n", case)
    clean = pack_case(case)

    assert short.status == "FAIL"
    assert "3333333" in short.hits
    assert subject.status == "FAIL"
    assert "Revert the parse offset" in subject.hits
    assert clean.leakage_check == "PASS"
    assert CULPRIT in clean.text


def test_post_boundary_revert_message_fails_when_copied_in():
    case = load_case_file(FIXTURE).cases[0]
    revert = "Revert the parse offset\n\nThis reverts commit 2222222222222222222222222222222222222222"
    report = leakage_check(render_pack(case) + "\n" + revert, case)

    assert report.status == "FAIL"
    assert any("Revert the parse offset" in hit for hit in report.hits)


def test_side_branch_and_later_commit_are_excluded():
    case = load_case_file(FIXTURE).cases[0]
    included = {commit.sha for commit in included_commits(case)}

    assert included == {INIT, CULPRIT}
    assert SIDE not in included
    assert AFTER not in included
    assert BOUNDARY not in included


def test_culprit_at_boundary_is_rejected():
    case = load_case_file(FIXTURE).cases[0]
    illegal = type(case)(
        case.case_id,
        case.repo,
        case.boundary_sha,
        case.boundary_sha,
        case.commits,
        case.issues,
    )

    with pytest.raises(CaseError, match="culprit_sha"):
        validate_cut(illegal)
    with pytest.raises(CaseError, match="culprit_sha"):
        pack_case(illegal)


def test_missing_parent_is_rejected():
    raw = load_case_file(FIXTURE).cases[0]
    broken_commit = raw.commits[2]
    orphan = type(broken_commit)(
        broken_commit.sha,
        ("abcdefabcdefabcdefabcdefabcdefabcdefabcd",),
        broken_commit.timestamp,
        broken_commit.message,
        broken_commit.files,
    )
    commits = (raw.commits[0], raw.commits[1], orphan, raw.commits[3], raw.commits[4])
    case = type(raw)(
        raw.case_id,
        raw.repo,
        raw.boundary_sha,
        raw.culprit_sha,
        commits,
        raw.issues,
    )

    with pytest.raises(CaseError, match="unknown commit"):
        included_commits(case)


def test_schema_rejects_bad_sha_and_unknown_version(tmp_path: Path):
    payload = (FIXTURE.read_text(encoding="utf-8")).replace(
        '"schema_version": 1',
        '"schema_version": 2',
        1,
    )
    path = tmp_path / "cases.json"
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(CaseError, match="schema_version"):
        load_case_file(path)
