"""CLI entry points: `validate-pack`, `diff-section`."""

from __future__ import annotations

import argparse
import sys

from engine.diff.differ import diff_sections
from engine.diff.parse import parse_section_xml
from engine.ecfr.client import EcfrClient
from engine.pack.schema import Amendment, load_pack
from engine.pack.validate import validate_pack


def validate_pack_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="validate-pack")
    parser.add_argument("pack_path", help="Path to a pack.yaml")
    args = parser.parse_args(argv)

    pack = load_pack(args.pack_path)  # raises pydantic.ValidationError, fails loudly

    with EcfrClient() as client:
        result = validate_pack(pack, client)

    if result.ok:
        print(f"PASS: {pack.id} ({len(pack.amendments)} amendment(s)) validated against eCFR.")
        return

    print(f"FAIL: {pack.id} — {len(result.issues)} issue(s):", file=sys.stderr)
    for issue in result.issues:
        print(f"  - {issue}", file=sys.stderr)
    sys.exit(1)


def _print_amendment_diff(amendment: Amendment, client: EcfrClient) -> None:
    print(f"=== {amendment.id} ({amendment.regulation}) ===")
    print(f"    {amendment.compare_dates.old} -> {amendment.compare_dates.new}")
    if amendment.source != "ecfr":
        print(f"    skipped: source {amendment.source!r} not implemented in milestone 1")
        return
    for section in amendment.sections:
        old_xml = client.get_section_text(
            amendment.title, amendment.part, section, amendment.compare_dates.old
        )
        new_xml = client.get_section_text(
            amendment.title, amendment.part, section, amendment.compare_dates.new
        )
        old = parse_section_xml(old_xml)
        new = parse_section_xml(new_xml)
        d = diff_sections(
            old, new, amendment.compare_dates.old.isoformat(), amendment.compare_dates.new.isoformat()
        )
        if not d.changed:
            print(f"  {section}: no paragraph-level changes detected")
            continue
        print(f"  {section}: {len(d.changed_ids)} paragraph(s) changed")
        for p in d.paragraphs:
            if p.status == "unchanged":
                continue
            print(f"    [{p.status:>8}] {p.id}")
            if p.status in ("modified", "removed"):
                print(f"               old: {p.old_text[:90]!r}")
            if p.status in ("modified", "added"):
                print(f"               new: {p.new_text[:90]!r}")


def diff_section_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="diff-section")
    parser.add_argument("pack_path", help="Path to a pack.yaml")
    parser.add_argument(
        "amendment_id", nargs="?", default=None, help="Diff only this amendment (default: all)"
    )
    args = parser.parse_args(argv)

    pack = load_pack(args.pack_path)
    amendments = pack.amendments
    if args.amendment_id is not None:
        amendments = [a for a in amendments if a.id == args.amendment_id]
        if not amendments:
            print(f"no amendment {args.amendment_id!r} in pack {pack.id!r}", file=sys.stderr)
            sys.exit(1)

    with EcfrClient() as client:
        for amendment in amendments:
            _print_amendment_diff(amendment, client)
