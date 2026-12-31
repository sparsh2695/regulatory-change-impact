"""Pydantic schema for a domain pack (packs/<domain>/pack.yaml).

Milestone 1 scope only. Deliberately excludes `policies`, `applicability`, `evals`, and
`context_lookup` — no milestone needs them yet (see docs/PLAN.md "Schema change log").
`fr_citation` on an amendment is planned for milestone 3, once outputs start citing sources.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

# Amendment ids are permanent once shipped (see docs/PLAN.md decisions log): downstream evals
# and reports reference them by string, so this format is enforced at validation time, before
# an id can ship at all.
_AMENDMENT_ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class CompareDates(BaseModel):
    old: date
    new: date

    @model_validator(mode="after")
    def old_before_new(self) -> CompareDates:
        if not self.old < self.new:
            raise ValueError(f"compare_dates.old ({self.old}) must be before new ({self.new})")
        return self


class Amendment(BaseModel):
    """One real, dated change event — not "the regulation" as a whole."""

    id: str
    regulation: str
    source: Literal["ecfr", "static_file"]
    title: int
    part: int
    sections: list[str] = Field(min_length=1)
    compare_dates: CompareDates

    @field_validator("id")
    @classmethod
    def id_is_lowercase_hyphenated(cls, v: str) -> str:
        if not _AMENDMENT_ID_PATTERN.match(v):
            raise ValueError(
                f"amendment id {v!r} must be lowercase letters/digits separated by single "
                f"hyphens (pattern: {_AMENDMENT_ID_PATTERN.pattern})"
            )
        return v


class Pack(BaseModel):
    id: str
    name: str
    amendments: list[Amendment] = Field(min_length=1)

    @model_validator(mode="after")
    def amendment_ids_unique(self) -> Pack:
        ids = [a.id for a in self.amendments]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate amendment id(s): {sorted(dupes)}")
        return self


def load_pack(path: Path | str) -> Pack:
    """Parse and schema-validate a pack.yaml. Raises pydantic.ValidationError on bad shape."""
    with open(path) as f:
        raw = yaml.safe_load(f)
    return Pack.model_validate(raw)
