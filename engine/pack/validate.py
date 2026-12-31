"""`validate-pack` logic: checks a schema-valid Pack against the live eCFR API.

Per CLAUDE.md: fail loudly, never auto-fix. Checks run in stages, each depending on the one
before it: source -> section/part prefix (offline) -> title -> part -> dates/sections. A stage
failure reports ONE root-cause issue and skips everything after it for that amendment, instead
of cascading into a pile of confusing downstream errors (e.g. a wrong title breaking every
section/date check and each one getting reported as if it were its own problem). Dates and
sections (stage 4) still evaluate every (section, date) pair independently, since once
title/part are confirmed good, each pair's correctness is unrelated to the others.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from engine.ecfr.client import EcfrClient, EcfrNotFoundError, EcfrUnavailableError
from engine.pack.schema import Amendment, Pack

# A section that exists in eCFR but has no real text yet reads as just its own number
# followed by a short placeholder like "xxx" (see e.g. § 1026.61 at 2018-02-13).
_PLACEHOLDER_HEAD_MAX_LEN = 6


@dataclass
class PackValidationResult:
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues

    def add(self, amendment_id: str, message: str) -> None:
        self.issues.append(f"[{amendment_id}] {message}")


def _is_placeholder(section_xml: str, section: str) -> bool:
    m = re.search(r"<HEAD>(.*?)</HEAD>", section_xml, re.DOTALL)
    if not m:
        return False
    head = m.group(1)
    remainder = re.sub(rf"^\s*§?\s*{re.escape(section)}\s*", "", head).strip()
    return 0 < len(remainder) <= _PLACEHOLDER_HEAD_MAX_LEN and remainder.isalpha()


def _nearest_dates(available: set[str], target_iso: str, limit: int = 2) -> list[str]:
    """The version dates bracketing `target_iso` that aren't itself (it isn't a real one)."""
    before = sorted(d for d in available if d < target_iso)
    after = sorted(d for d in available if d > target_iso)
    nearest = ([before[-1]] if before else []) + ([after[0]] if after else [])
    return nearest[:limit]


def _check_amendment(amendment: Amendment, client: EcfrClient, result: PackValidationResult) -> None:
    # Stage 0: source.
    if amendment.source != "ecfr":
        result.add(
            amendment.id,
            f"source {amendment.source!r} is not implemented in milestone 1 (only 'ecfr' is)",
        )
        return

    # Stage 1: section/part prefix — a pure offline sanity check, no network call. Catches a
    # pack-authoring mistake (e.g. a 1026-part amendment accidentally listing a 1005 section)
    # before it has a chance to produce a confusing downstream 404.
    part_prefix = f"{amendment.part}."
    mismatched = [s for s in amendment.sections if not s.startswith(part_prefix)]
    if mismatched:
        for s in mismatched:
            result.add(amendment.id, f"section {s} does not belong to part {amendment.part}")
        return

    # Stage 2: title.
    try:
        titles = client.get_titles()
    except EcfrUnavailableError as e:
        result.add(amendment.id, f"eCFR unavailable, couldn't verify title {amendment.title}: {e}")
        return
    title_meta = next((t for t in titles["titles"] if t["number"] == amendment.title), None)
    if title_meta is None:
        result.add(amendment.id, f"title {amendment.title} not found in eCFR")
        return
    if title_meta.get("reserved"):
        result.add(amendment.id, f"title {amendment.title} is reserved (no content) in eCFR")
        return
    up_to_date_as_of = title_meta["up_to_date_as_of"]

    # Stage 3: part.
    try:
        versions = client.get_versions(amendment.title, amendment.part)
    except EcfrUnavailableError as e:
        result.add(amendment.id, f"eCFR unavailable, couldn't verify part {amendment.part}: {e}")
        return
    if not versions.get("content_versions"):
        result.add(amendment.id, f"part {amendment.part} has no content in eCFR title {amendment.title}")
        return

    version_dates_by_section: dict[str, set[str]] = {}
    for v in versions["content_versions"]:
        version_dates_by_section.setdefault(v["identifier"], set()).add(v["date"])

    # Stage 4: dates + sections, per (section, date) pair. A bad date skips the section fetch
    # for that date — no double-counting a single root cause as two issues.
    for section in amendment.sections:
        section_dates = version_dates_by_section.get(section, set())
        for which, d in (
            ("old", amendment.compare_dates.old),
            ("new", amendment.compare_dates.new),
        ):
            if not _date_is_valid(d, section, section_dates, up_to_date_as_of, which, amendment.id, result):
                continue
            _check_section_resolves(amendment, client, section, d, which, result)


def _date_is_valid(
    d: date,
    section: str,
    section_dates: set[str],
    up_to_date_as_of: str,
    which: str,
    amendment_id: str,
    result: PackValidationResult,
) -> bool:
    d_iso = d.isoformat()
    if d_iso > up_to_date_as_of:
        result.add(
            amendment_id,
            f"compare_dates.{which} ({d}) is after title's up_to_date_as_of ({up_to_date_as_of})",
        )
        return False
    if d_iso not in section_dates:
        nearest = _nearest_dates(section_dates, d_iso)
        nearest_str = ", ".join(nearest) if nearest else "none found"
        result.add(
            amendment_id,
            f"no version of {section} is dated {d} ({which}); nearest versions: {nearest_str}",
        )
        return False
    return True


def _check_section_resolves(
    amendment: Amendment,
    client: EcfrClient,
    section: str,
    d: date,
    which: str,
    result: PackValidationResult,
) -> None:
    try:
        text = client.get_section_text(amendment.title, amendment.part, section, d)
    except EcfrNotFoundError:
        result.add(
            amendment.id, f"section {section} does not exist in the regulation text at {d} ({which})"
        )
        return
    except EcfrUnavailableError as e:
        result.add(
            amendment.id, f"eCFR unavailable, couldn't verify section {section} at {d} ({which}): {e}"
        )
        return
    if _is_placeholder(text, section):
        result.add(
            amendment.id, f"section {section} at {d} ({which}) is an eCFR placeholder, not real text"
        )


def validate_pack(pack: Pack, client: EcfrClient) -> PackValidationResult:
    result = PackValidationResult()
    for amendment in pack.amendments:
        _check_amendment(amendment, client, result)
    return result
