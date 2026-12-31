"""`validate-pack` logic: checks a schema-valid Pack against the live eCFR API.

Per CLAUDE.md: fail loudly, never auto-fix. Every issue found is collected and reported
together (not just the first one), so a run tells you everything wrong in one pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.ecfr.client import EcfrClient, EcfrNotFoundError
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
    import re

    m = re.search(r"<HEAD>(.*?)</HEAD>", section_xml, re.DOTALL)
    if not m:
        return False
    head = m.group(1)
    # Strip a leading "§ 1026.52" / "1026.52" style prefix, then see what's left.
    remainder = re.sub(rf"^\s*§?\s*{re.escape(section)}\s*", "", head).strip()
    return 0 < len(remainder) <= _PLACEHOLDER_HEAD_MAX_LEN and remainder.isalpha()


def _check_amendment(amendment: Amendment, client: EcfrClient, result: PackValidationResult) -> None:
    if amendment.source != "ecfr":
        result.add(
            amendment.id,
            f"source {amendment.source!r} is not implemented in milestone 1 (only 'ecfr' is)",
        )
        return

    titles = client.get_titles()
    title_meta = next((t for t in titles["titles"] if t["number"] == amendment.title), None)
    if title_meta is None:
        result.add(amendment.id, f"title {amendment.title} not found in eCFR /titles.json")
        return
    if title_meta.get("reserved"):
        result.add(amendment.id, f"title {amendment.title} is reserved (no content) in eCFR")
        return

    up_to_date_as_of = title_meta["up_to_date_as_of"]
    for which, d in (("old", amendment.compare_dates.old), ("new", amendment.compare_dates.new)):
        if d.isoformat() > up_to_date_as_of:
            result.add(
                amendment.id,
                f"compare_dates.{which} ({d}) is after title {amendment.title}'s "
                f"up_to_date_as_of ({up_to_date_as_of})",
            )

    versions = client.get_versions(amendment.title, amendment.part)
    version_dates_by_section: dict[str, set[str]] = {}
    for v in versions.get("content_versions", []):
        version_dates_by_section.setdefault(v["identifier"], set()).add(v["date"])

    for section in amendment.sections:
        section_dates = version_dates_by_section.get(section, set())
        for which, d in (
            ("old", amendment.compare_dates.old),
            ("new", amendment.compare_dates.new),
        ):
            if d.isoformat() not in section_dates:
                result.add(
                    amendment.id,
                    f"section {section} has no eCFR version dated {d} ({which}) — "
                    f"compare_dates must come from /versions, not be picked arbitrarily",
                )

        for which, d in (
            ("old", amendment.compare_dates.old),
            ("new", amendment.compare_dates.new),
        ):
            try:
                text = client.get_section_text(amendment.title, amendment.part, section, d)
            except EcfrNotFoundError:
                result.add(
                    amendment.id, f"section {section} does not resolve at {d} ({which}): 404"
                )
                continue
            if _is_placeholder(text, section):
                result.add(
                    amendment.id,
                    f"section {section} at {d} ({which}) is an eCFR placeholder, not real text",
                )


def validate_pack(pack: Pack, client: EcfrClient) -> PackValidationResult:
    result = PackValidationResult()
    for amendment in pack.amendments:
        _check_amendment(amendment, client, result)
    return result
