"""Paragraph-level diff between two parsed section versions, with a section-level rollup.

Classification here is purely mechanical (added / removed / modified / unchanged text) — no
judgment about whether a change is substantive. That call belongs to the LLM at milestone 3,
per CLAUDE.md ("deterministic work stays in code; the LLM is used only for judgment").
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from engine.diff.parse import ParsedSection

Status = Literal["added", "removed", "modified", "unchanged"]


@dataclass
class ParagraphDiff:
    id: str
    status: Status
    old_text: str | None
    new_text: str | None


@dataclass
class SectionDiff:
    section: str
    old_date: str
    new_date: str
    paragraphs: list[ParagraphDiff]

    @property
    def changed_ids(self) -> list[str]:
        return [p.id for p in self.paragraphs if p.status != "unchanged"]

    @property
    def changed(self) -> bool:
        return bool(self.changed_ids)


def diff_sections(old: ParsedSection, new: ParsedSection, old_date: str, new_date: str) -> SectionDiff:
    if old.section != new.section:
        raise ValueError(f"section mismatch: {old.section!r} vs {new.section!r}")

    old_by_id = {p.id: p.text for p in old.paragraphs}
    diffs: list[ParagraphDiff] = []
    seen: set[str] = set()

    for p in new.paragraphs:
        old_text = old_by_id.get(p.id)
        if old_text is None:
            diffs.append(ParagraphDiff(p.id, "added", None, p.text))
        elif old_text != p.text:
            diffs.append(ParagraphDiff(p.id, "modified", old_text, p.text))
        else:
            diffs.append(ParagraphDiff(p.id, "unchanged", old_text, p.text))
        seen.add(p.id)

    for p in old.paragraphs:
        if p.id not in seen:
            diffs.append(ParagraphDiff(p.id, "removed", p.text, None))

    return SectionDiff(section=new.section, old_date=old_date, new_date=new_date, paragraphs=diffs)
