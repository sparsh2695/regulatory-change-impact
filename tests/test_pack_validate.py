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


def _make_client(
    tmp_path,
    *,
    reserved=False,
    up_to_date_as_of="2026-12-28",
    version_dates=("2018-08-27", "2019-01-01"),
    versions_empty=False,
    section_texts=None,
    forbid_full_for_dates=frozenset(),
):
    """section_texts: dict[(section, date) -> str | 404 | 503 | "CONNECTION_ERROR"].

    forbid_full_for_dates: date strings that must never reach the /full/ endpoint at all — used
    to prove a bad date actually skips the section fetch rather than just happening to pass.
    """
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
            versions = (
                []
                if versions_empty
                else [
                    {"identifier": "1026.52", "date": d, "type": "section", "substantive": True}
                    for d in version_dates
                ]
            )
            return httpx.Response(200, json={"content_versions": versions})
        if path.startswith("/api/versioner/v1/full/"):
            date_str = path.split("/")[-2]
            if date_str in forbid_full_for_dates:
                raise AssertionError(f"section fetch must be skipped for date {date_str}")
            section = request.url.params.get("section")
            key = (section, date_str)
            value = section_texts.get(key)
            if value == 404:
                return httpx.Response(404, json={"error": "No matching content found."})
            if value == 503:
                return httpx.Response(503, text="upstream error")
            if value == "CONNECTION_ERROR":
                raise httpx.ConnectError("connection refused", request=request)
            text = value or f"<DIV8><HEAD>§ {section} Some real rule.</HEAD></DIV8>"
            return httpx.Response(200, text=text)
        raise AssertionError(f"unexpected request: {request.url}")

    return EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))


def test_happy_path_passes(tmp_path):
    client = _make_client(tmp_path)
    result = validate_pack(_pack(), client)
    assert result.ok, result.issues


def test_section_part_mismatch_detected_offline(tmp_path):
    # Zero network calls permitted at all: any request is an AssertionError.
    client = EcfrClient(
        cache_dir=tmp_path,
        transport=httpx.MockTransport(
            lambda r: (_ for _ in ()).throw(AssertionError(f"unexpected network call: {r.url}"))
        ),
    )
    result = validate_pack(_pack(sections=["1005.11"]), client)
    assert not result.ok
    assert len(result.issues) == 1
    assert "1005.11" in result.issues[0] and "1026" in result.issues[0]


def test_wrong_title_reports_single_root_cause_issue(tmp_path):
    client = _make_client(tmp_path)
    result = validate_pack(_pack(title=99), client)
    assert len(result.issues) == 1
    assert "title 99 not found" in result.issues[0]
    assert "no version" not in result.issues[0]
    assert "does not exist" not in result.issues[0]


def test_reserved_title_fails(tmp_path):
    client = _make_client(tmp_path, reserved=True)
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert len(result.issues) == 1
    assert "reserved" in result.issues[0]


def test_wrong_part_reports_single_root_cause_issue(tmp_path):
    client = _make_client(tmp_path, versions_empty=True)
    result = validate_pack(_pack(), client)
    assert len(result.issues) == 1
    assert "part 1026 has no content" in result.issues[0]
    assert "no version" not in result.issues[0]
    assert "does not exist" not in result.issues[0]


def test_date_after_up_to_date_as_of_fails(tmp_path):
    client = _make_client(tmp_path, up_to_date_as_of="2018-01-01")
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("up_to_date_as_of" in i for i in result.issues)


def test_bad_date_skips_section_fetch(tmp_path):
    # version history only has "new"; "old" was never a real amendment date. The /full/
    # endpoint must never be hit for 2018-08-27 — proven by the transport raising if it is.
    client = _make_client(
        tmp_path, version_dates=("2019-01-01",), forbid_full_for_dates={"2018-08-27"}
    )
    result = validate_pack(_pack(), client)
    assert len(result.issues) == 1
    assert "no version of 1026.52 is dated 2018-08-27" in result.issues[0]


def test_date_failure_lists_nearest_versions(tmp_path):
    client = _make_client(
        tmp_path,
        version_dates=("2017-01-01", "2019-01-01", "2020-06-15"),
        forbid_full_for_dates={"2018-08-27"},
    )
    result = validate_pack(_pack(), client)
    issue = next(i for i in result.issues if "2018-08-27" in i)
    assert "nearest versions: 2017-01-01, 2019-01-01" in issue


def test_section_404_fails(tmp_path):
    client = _make_client(tmp_path, section_texts={("1026.52", "2019-01-01"): 404})
    result = validate_pack(_pack(), client)
    assert not result.ok
    issue = next(i for i in result.issues if "2019-01-01" in i)
    assert "does not exist in the regulation text" in issue
    assert "404" not in issue


def test_ecfr_unavailable_reported_plainly(tmp_path, monkeypatch):
    monkeypatch.setattr("engine.ecfr.client.time.sleep", lambda _seconds: None)
    client = _make_client(tmp_path, section_texts={("1026.52", "2019-01-01"): 503})
    result = validate_pack(_pack(), client)
    assert not result.ok
    issue = next(i for i in result.issues if "2019-01-01" in i)
    assert "eCFR unavailable" in issue
    assert "does not exist" not in issue


def test_ecfr_connection_error_reported_plainly(tmp_path):
    client = _make_client(tmp_path, section_texts={("1026.52", "2019-01-01"): "CONNECTION_ERROR"})
    result = validate_pack(_pack(), client)
    assert not result.ok
    issue = next(i for i in result.issues if "2019-01-01" in i)
    assert "eCFR unavailable" in issue


def test_placeholder_section_fails(tmp_path):
    client = _make_client(
        tmp_path,
        section_texts={("1026.52", "2018-08-27"): "<DIV8><HEAD>§ 1026.52 xxx</HEAD></DIV8>"},
    )
    result = validate_pack(_pack(), client)
    assert not result.ok
    assert any("placeholder" in i for i in result.issues)


def test_static_file_source_not_implemented(tmp_path):
    client = _make_client(tmp_path)
    result = validate_pack(_pack(source="static_file"), client)
    assert not result.ok
    assert any("not implemented" in i for i in result.issues)
