"""CLI entry points: `validate-pack`, `diff-section`."""

from __future__ import annotations

import argparse
import sys

from engine.ecfr.client import EcfrClient
from engine.pack.schema import load_pack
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


def diff_section_main() -> None:
    raise NotImplementedError("diff-section ships in milestone 1 step 7")
