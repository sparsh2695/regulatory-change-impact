from pathlib import Path

from engine.diff.parse import parse_section_xml

FIXTURES = Path(__file__).parent / "fixtures" / "ecfr"


def _parse(name: str):
    return parse_section_xml((FIXTURES / name).read_text())


def test_head_xrefs_and_citation_are_metadata_not_paragraphs():
    ps = _parse("1026.52_2019-01-01.xml")
    assert ps.section == "1026.52"
    assert ps.head == "§ 1026.52 Limitations on fees."
    assert len(ps.xrefs) == 3
    assert ps.citation_history.startswith("[76 FR 79772")
    ids = [p.id for p in ps.paragraphs]
    assert all("HEAD" not in i and "XREF" not in i and "CITA" not in i for i in ids)


def test_compound_opening_line_resolves_to_deepest_marker():
    # "(a) <I>...</I> - (1) <I>General rule.</I> Except..." is ONE <P> opening two levels.
    ps = _parse("1026.52_2019-01-01.xml")
    node = next(p for p in ps.paragraphs if p.order == 0)
    assert node.id == "1026.52(a)(1)"
    assert node.text.startswith("(a)")  # full <P> text kept, not just the tail


def test_nested_depth_to_upper_alpha():
    ps = _parse("1026.52_2019-01-01.xml")
    by_id = {p.id: p.text for p in ps.paragraphs}
    assert by_id["1026.52(b)(1)(ii)(A)"] == "(A) $28"
    assert by_id["1026.52(b)(1)(ii)(B)"].startswith("(B) $39")


def test_italic_depth_reuse_does_not_collide_with_shallow_digit():
    # (<I>1</I>) (<I>2</I>) (<I>3</I>) are depth-5 children of (b)(2)(i)(B); they must not
    # collide with the depth-2 digit frame "(1)"/"(2)" used earlier in the same section.
    ps = _parse("1026.52_2019-01-01.xml")
    ids = {p.id for p in ps.paragraphs}
    assert "1026.52(b)(2)(i)(B)(1)" in ids
    assert "1026.52(b)(2)(i)(B)(2)" in ids
    assert "1026.52(b)(2)(i)(B)(3)" in ids
    # and the dedent back to depth 3 afterward is correctly resolved
    assert "1026.52(b)(2)(ii)" in ids


def test_libor_added_paragraphs_at_expected_ids():
    ps = _parse("1026.55_2022-04-01.xml")
    by_id = {p.id: p.text for p in ps.paragraphs}
    assert by_id["1026.55(b)(7)"].startswith("(7)")
    assert "index" in by_id["1026.55(b)(7)"].lower()
    assert by_id["1026.55(b)(7)(i)"].startswith("(i)")
    assert by_id["1026.55(b)(7)(ii)"].startswith("(ii)")


def test_dash_decoy_character_survives_in_node_text():
    old = _parse("1026.55_2021-12-08.xml")
    new = _parse("1026.55_2022-04-01.xml")
    old_text = next(p.text for p in old.paragraphs if p.id == "1026.55(c)(1)")
    new_text = next(p.text for p in new.paragraphs if p.id == "1026.55(c)(1)")
    assert " - (1)" in old_text  # hyphen
    assert "—(1)" in new_text  # em dash
