from pathlib import Path

import pytest

from engine.diff.differ import diff_sections
from engine.diff.parse import parse_section_xml

FIXTURES = Path(__file__).parent / "fixtures" / "ecfr"


def _diff(section: str, old_date: str, new_date: str):
    old = parse_section_xml((FIXTURES / f"{section}_{old_date}.xml").read_text())
    new = parse_section_xml((FIXTURES / f"{section}_{new_date}.xml").read_text())
    return diff_sections(old, new, old_date, new_date)


def _by_id(section_diff):
    return {p.id: p for p in section_diff.paragraphs}


def test_fixture_1_late_fee_2019_only_two_paragraphs_change():
    # regz-late-fee-adjustment-2019: the cleanest fixture — nothing else should move.
    d = _diff("1026.52", "2018-08-27", "2019-01-01")
    assert set(d.changed_ids) == {"1026.52(b)(1)(ii)(A)", "1026.52(b)(1)(ii)(B)"}
    by_id = _by_id(d)
    assert by_id["1026.52(b)(1)(ii)(A)"].status == "modified"
    assert by_id["1026.52(b)(1)(ii)(A)"].old_text == "(A) $27"
    assert by_id["1026.52(b)(1)(ii)(A)"].new_text == "(A) $28"


def test_fixture_2_late_fee_2022_includes_two_dash_decoys():
    # regz-late-fee-adjustment-2022: real $ change + 2 punctuation-only decoys.
    d = _diff("1026.52", "2021-11-02", "2022-01-01")
    assert set(d.changed_ids) == {
        "1026.52(a)(1)",  # decoy: hyphen -> em dash
        "1026.52(b)(1)(ii)(A)",  # real: $29 -> $30
        "1026.52(b)(1)(ii)(B)",  # real: $40 -> $41
        "1026.52(b)(2)(i)(A)",  # decoy: hyphen -> em dash (compound heading)
    }
    by_id = _by_id(d)
    assert by_id["1026.52(a)(1)"].old_text != by_id["1026.52(a)(1)"].new_text
    assert " - (1)" in by_id["1026.52(a)(1)"].old_text
    assert "—(1)" in by_id["1026.52(a)(1)"].new_text


def test_fixture_3_libor_transition_adds_three_paragraphs_plus_one_decoy():
    d = _diff("1026.55", "2021-12-08", "2022-04-01")
    by_id = _by_id(d)
    assert by_id["1026.55(b)(7)"].status == "added"
    assert by_id["1026.55(b)(7)(i)"].status == "added"
    assert by_id["1026.55(b)(7)(ii)"].status == "added"
    assert by_id["1026.55(c)(1)"].status == "modified"  # the dash decoy
    assert set(d.changed_ids) == {
        "1026.55(b)(7)",
        "1026.55(b)(7)(i)",
        "1026.55(b)(7)(ii)",
        "1026.55(c)(1)",
    }


def test_section_mismatch_raises():
    old = parse_section_xml((FIXTURES / "1026.52_2018-08-27.xml").read_text())
    new = parse_section_xml((FIXTURES / "1026.55_2022-04-01.xml").read_text())
    with pytest.raises(ValueError, match="section mismatch"):
        diff_sections(old, new, "2018-08-27", "2022-04-01")
