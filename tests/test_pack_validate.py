import httpx

from engine.ecfr.client import EcfrClient
from engine.pack.schema import Pack
from engine.pack.validate import validate_pack

BASE_AMENDMENT = {
    "id": "regz-late-fee-adjustment-2019",
    "regulation": "regz",
    "source": "ecfr",
    "title": 12,
    "part": 1026,
    "sections": ["1026.52"],
    "compare_dates": {"old": "2018-08-27", "new": "2019-01-01"},
}


def _pack(**amendment_overrides) -> Pack:
    amendment = {**BASE_AMENDMENT, **amendment_overrides}
    return Pack.model_validate({"id": "finance", "name": "Test", "amendments": [amendment]})


def _make_client(tmp_path, *, reserved=False, up_to_date_as_of="2026-12-28",
                  version_dates=("2018-08-27", "2019-01-01"), section_texts=None):
    """section_texts: dict[(section, date) -> str | 404]. Defaults to real-looking text."""
    section_texts = section_texts or {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/versioner/v1/titles.json":
            return httpx.Response(
                200,
                json={
                    "titles": [
                        {
                            "number": 12,
                            "reserved": reserved,
                            "up_to_date_as_of": up_to_date_as_of,
                        }
                    ]
                },
            )
        if path == "/api/versioner/v1/versions/title-12.json":
            versions = [
                {"identifier": "1026.52", "date": d, "type": "section", "substantive": True}
                for d in version_dates
            ]
            return httpx.Response(200, json={"content_versions": versions})
        if path.startswith("/api/versioner/v1/full/"):
            date_str = path.split("/")[-2]
            section = request.url.params.get("section")
            key = (section, date_str)
            if key in section_texts and section_texts[key] == 404:
                return httpx.Response(404, json={"error": "No matching content found."})
            text = section_texts.get(key, f"<DIV8><HEAD>§ {section} Some real rule.</HEAD></DIV8>")
            return httpx.Response(200, text=text)
        raise AssertionError(f"unexpected request: {request.url}")

    return EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))


def test_happy_path_passes(tmp_path):
    client = _make_client(tmp_path)
    result = validate_pack(_pack(), client)
    assert result.ok, result.issues


def test_reserved_title_fails(tmp_path):
    client = _make_client(tmp_path, reserved=True)
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("reserved" in i for i in result.issues)


def test_date_after_up_to_date_as_of_fails(tmp_path):
    client = _make_client(tmp_path, up_to_date_as_of="2018-01-01")
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("up_to_date_as_of" in i for i in result.issues)


def test_date_not_a_real_version_fails(tmp_path):
    # version history only has "new"; "old" was never a real amendment date
    client = _make_client(tmp_path, version_dates=("2019-01-01",))
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("no eCFR version dated 2018-08-27" in i for i in result.issues)


def test_section_404_fails(tmp_path):
    client = _make_client(tmp_path, section_texts={("1026.52", "2019-01-01"): 404})
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("404" in i for i in result.issues)


def test_placeholder_section_fails(tmp_path):
    client = _make_client(
        tmp_path,
        section_texts={
            ("1026.52", "2018-08-27"): "<DIV8><HEAD>§ 1026.52 xxx</HEAD></DIV8>"
        },
    )
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("placeholder" in i for i in result.issues)


def test_static_file_source_not_implemented(tmp_path):
    client = _make_client(tmp_path)
    result = validate_pack(_pack(source="static_file"), client)
    assert not result.ok
    assert any("not implemented" in i for i in result.issues)
