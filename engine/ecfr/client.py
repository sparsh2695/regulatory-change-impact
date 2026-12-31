"""Caching client for the eCFR versioner API.

Docs: https://www.ecfr.gov/developers/documentation/api/v1
Base: https://www.ecfr.gov/api/versioner/v1

Every response is cached under ``data/raw/ecfr/`` exactly as received (never edited), with a
sibling ``.meta.json`` recording the fetch date and source URL. A cache hit never touches the
network. Note: the API requires a client that accepts compressed responses — plain curl without
an explicit ``Accept-Encoding`` header gets HTTP 406; httpx sends one automatically, so this
isn't a problem here.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

ECFR_BASE = "https://www.ecfr.gov/api/versioner/v1"
# No personal contact info in a header sent to a third-party service — a generic,
# project-identifying User-Agent is enough to be a polite API client.
USER_AGENT = "regulatory-change-impact/0.1 (demo research tool; not legal advice)"
DEFAULT_CACHE_DIR = Path("data/raw/ecfr")


class EcfrNotFoundError(Exception):
    """Raised when the eCFR API has no matching content (HTTP 404) for a request."""


class EcfrUnavailableError(Exception):
    """Raised on a network error, timeout, or HTTP 5xx — eCFR didn't answer, so we genuinely
    don't know whether the content exists. Distinct from EcfrNotFoundError's "it answered: no".
    """


class EcfrClient:
    """Read-through cache in front of the eCFR versioner API."""

    def __init__(
        self,
        cache_dir: Path | str = DEFAULT_CACHE_DIR,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self._client = httpx.Client(
            base_url=ECFR_BASE,
            headers={"User-Agent": USER_AGENT},
            timeout=30.0,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> EcfrClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---- cache helpers --------------------------------------------------

    @staticmethod
    def _read_cached(raw_path: Path) -> str | None:
        if raw_path.exists():
            return raw_path.read_text()
        return None

    @staticmethod
    def _write_cache(raw_path: Path, body: str, url: str) -> None:
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(body)
        meta_path = raw_path.with_name(raw_path.name + ".meta.json")
        meta_path.write_text(
            json.dumps(
                {"url": url, "fetched_at": datetime.now(timezone.utc).date().isoformat()},
                indent=2,
            )
        )

    # ---- request helper --------------------------------------------------

    def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        """GET with eCFR-specific error translation: network/timeout/5xx -> EcfrUnavailableError.

        A 404 is left to the caller (it means different things at different endpoints: an empty
        result for /versions, a real "not found" for /full).
        """
        try:
            resp = self._client.get(path, params=params)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise EcfrUnavailableError(f"network error calling eCFR {path}: {e}") from e
        if resp.status_code >= 500:
            raise EcfrUnavailableError(f"eCFR returned HTTP {resp.status_code} for {path}")
        return resp

    # ---- endpoints --------------------------------------------------------

    def get_titles(self, *, force_refresh: bool = False) -> dict:
        """GET /titles.json — available dates and metadata per CFR title."""
        raw_path = self.cache_dir / "titles.json"
        if not force_refresh:
            cached = self._read_cached(raw_path)
            if cached is not None:
                return json.loads(cached)
        resp = self._get("/titles.json")
        resp.raise_for_status()
        self._write_cache(raw_path, resp.text, str(resp.request.url))
        return json.loads(resp.text)

    def get_versions(self, title: int, part: int, *, force_refresh: bool = False) -> dict:
        """GET /versions/title-{title}.json?part={part} — amendment history for a part.

        A part with no content returns HTTP 200 with an empty ``content_versions`` list, not
        a 404 — confirmed live against the real API. Callers check for that themselves.
        """
        raw_path = self.cache_dir / "versions" / f"title-{title}_part-{part}.json"
        if not force_refresh:
            cached = self._read_cached(raw_path)
            if cached is not None:
                return json.loads(cached)
        resp = self._get(f"/versions/title-{title}.json", params={"part": part})
        resp.raise_for_status()
        self._write_cache(raw_path, resp.text, str(resp.request.url))
        return json.loads(resp.text)

    def get_section_text(
        self,
        title: int,
        part: int,
        section: str,
        on_date: date | str,
        *,
        force_refresh: bool = False,
    ) -> str:
        """GET /full/{on_date}/title-{title}.xml?part={part}&section={section}.

        Returns the raw section XML as text. Raises ``EcfrNotFoundError`` if the API
        returns 404 (no matching content — e.g. the section didn't exist yet at that date).
        """
        on_date = on_date if isinstance(on_date, str) else on_date.isoformat()
        raw_path = (
            self.cache_dir
            / "full"
            / f"title-{title}_part-{part}_section-{section}_date-{on_date}.xml"
        )
        if not force_refresh:
            cached = self._read_cached(raw_path)
            if cached is not None:
                return cached
        resp = self._get(
            f"/full/{on_date}/title-{title}.xml", params={"part": part, "section": section}
        )
        if resp.status_code == 404:
            raise EcfrNotFoundError(
                f"No section {section} in title {title} part {part} at {on_date}"
            )
        resp.raise_for_status()
        self._write_cache(raw_path, resp.text, str(resp.request.url))
        return resp.text
