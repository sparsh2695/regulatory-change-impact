import json

import httpx
import pytest

from engine.ecfr.client import EcfrClient, EcfrNotFoundError, EcfrUnavailableError


def _mock_transport(call_counter: list[int]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        call_counter[0] += 1
        if request.url.path == "/api/versioner/v1/titles.json":
            return httpx.Response(200, json={"titles": [{"number": 12}]})
        if request.url.path == "/api/versioner/v1/versions/title-12.json":
            return httpx.Response(200, json={"content_versions": []})
        if request.url.path == "/api/versioner/v1/full/2019-01-01/title-12.xml":
            if request.url.params.get("section") == "9999.99":
                return httpx.Response(404, json={"error": "No matching content found."})
            return httpx.Response(200, text="<DIV8><HEAD>stub</HEAD></DIV8>")
        raise AssertionError(f"unexpected request: {request.url}")

    return httpx.MockTransport(handler)


def test_get_titles_caches_and_avoids_second_network_call(tmp_path):
    calls = [0]
    client = EcfrClient(cache_dir=tmp_path, transport=_mock_transport(calls))

    first = client.get_titles()
    second = client.get_titles()

    assert first == second == {"titles": [{"number": 12}]}
    assert calls[0] == 1  # second call was served from cache

    raw_path = tmp_path / "titles.json"
    meta_path = tmp_path / "titles.json.meta.json"
    assert raw_path.exists()
    assert json.loads(raw_path.read_text()) == {"titles": [{"number": 12}]}
    meta = json.loads(meta_path.read_text())
    assert "fetched_at" in meta and "url" in meta


def test_get_versions_cache_path_and_content(tmp_path):
    calls = [0]
    client = EcfrClient(cache_dir=tmp_path, transport=_mock_transport(calls))

    result = client.get_versions(title=12, part=1026)

    assert result == {"content_versions": []}
    assert (tmp_path / "versions" / "title-12_part-1026.json").exists()


def test_get_section_text_caches_raw_xml_unedited(tmp_path):
    calls = [0]
    client = EcfrClient(cache_dir=tmp_path, transport=_mock_transport(calls))

    body = client.get_section_text(title=12, part=1026, section="1026.52", on_date="2019-01-01")
    body_again = client.get_section_text(
        title=12, part=1026, section="1026.52", on_date="2019-01-01"
    )

    assert body == body_again == "<DIV8><HEAD>stub</HEAD></DIV8>"
    assert calls[0] == 1
    cached_path = tmp_path / "full" / "title-12_part-1026_section-1026.52_date-2019-01-01.xml"
    assert cached_path.read_text() == body


def test_get_section_text_404_raises_not_found(tmp_path):
    calls = [0]
    client = EcfrClient(cache_dir=tmp_path, transport=_mock_transport(calls))

    with pytest.raises(EcfrNotFoundError):
        client.get_section_text(title=12, part=1026, section="9999.99", on_date="2019-01-01")


def test_5xx_raises_unavailable_not_http_status_error(tmp_path, monkeypatch):
    monkeypatch.setattr("engine.ecfr.client.time.sleep", lambda _seconds: None)
    client = EcfrClient(
        cache_dir=tmp_path,
        transport=httpx.MockTransport(lambda r: httpx.Response(503, text="upstream error")),
    )
    with pytest.raises(EcfrUnavailableError):
        client.get_titles()


def test_connection_error_raises_unavailable(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))
    with pytest.raises(EcfrUnavailableError):
        client.get_titles()


def test_429_retries_then_succeeds(tmp_path, monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("engine.ecfr.client.time.sleep", sleeps.append)
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, json={"titles": [{"number": 12}]})

    client = EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))
    result = client.get_titles()

    assert result == {"titles": [{"number": 12}]}
    assert calls[0] == 2
    assert len(sleeps) == 1


def test_429_exhausts_retries_then_raises_unavailable(tmp_path, monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("engine.ecfr.client.time.sleep", sleeps.append)
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(429, text="slow down")

    client = EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))
    with pytest.raises(EcfrUnavailableError, match="rate-limited"):
        client.get_titles()

    assert calls[0] == 3  # initial attempt + 2 retries, never retries forever
    assert len(sleeps) == 2


def test_retry_after_header_is_honored(tmp_path, monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("engine.ecfr.client.time.sleep", sleeps.append)
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            return httpx.Response(429, headers={"Retry-After": "5"}, text="slow down")
        return httpx.Response(200, json={"titles": []})

    client = EcfrClient(cache_dir=tmp_path, transport=httpx.MockTransport(handler))
    client.get_titles()

    assert sleeps == [5.0]

    # A 404 is never cached as if it were content.
    assert not (tmp_path / "full" / "title-12_part-1026_section-9999.99_date-2019-01-01.xml").exists()


@pytest.mark.network
def test_live_fetch_and_cache_roundtrip(tmp_path):
    client = EcfrClient(cache_dir=tmp_path)

    titles = client.get_titles()
    assert any(t["number"] == 12 for t in titles["titles"])

    text = client.get_section_text(title=12, part=1026, section="1026.52", on_date="2019-01-01")
    assert "$28" in text and "$39" in text

    cached_path = tmp_path / "full" / "title-12_part-1026_section-1026.52_date-2019-01-01.xml"
    assert cached_path.exists()

    # Second call must not hit the network: swap in a transport that always errors.
    client2 = EcfrClient(
        cache_dir=tmp_path,
        transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(AssertionError("network hit"))),
    )
    text_again = client2.get_section_text(
        title=12, part=1026, section="1026.52", on_date="2019-01-01"
    )
    assert text_again == text
