"""Parse eCFR section XML into a flat list of citable paragraph nodes.

Reg Z sections render as a flat list of <P> elements (no real nesting in the XML — the
nesting is implied by each paragraph's leading marker: (a), (1), (i), (A), ...). This module
rebuilds that nesting with a depth stack and emits one `ParagraphNode` per <P>, with an id
like ``1026.52(b)(1)(ii)(A)``.

Two structural quirks this handles, found by inspecting real section XML during milestone 1:

1. **Compound heading lines.** A <P> sometimes opens several levels at once, e.g.
   ``(c) <I>Treatment of protected balances</I>—(1) <I>Definition...</I> For purposes...``.
   All of that is ONE <P> element. We walk its full leading marker chain to update the depth
   stack correctly, but keep the whole flattened text as a single node (at the *deepest*
   marker's id) — splitting it would discard the separator character, which is exactly where
   one of milestone 1's eval decoys (hyphen -> em dash) lives.
2. **Depth reuse via italics.** Beyond upper-alpha (depth 4), CFR drafting cycles back through
   digits/roman/alpha again, but *italicized*, e.g. ``(<I>1</I>)`` at depth 5 vs. plain ``(1)``
   at depth 2. Italic-ness is tracked as part of a marker's "kind" so these never collide.

`HEAD`, `XREF`, and `CITA` elements are not paragraphs — they're housekeeping (title, forward
amendment pointers, Federal Register citation trail), not citable regulatory text, and CITA in
particular changes on *every* amendment regardless of substance. They're captured as section
metadata instead of being fed into the paragraph tree / differ.

Known limitation (documented, not silently papered over): single-letter markers reused as
depth-1 letters match only to depth 4 (a-h collision-free up to upper-alpha); a section with
more than ~8 top-level paragraphs reaching letter (i) or beyond could be misclassified. None of
this pack's sections come close.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

ITALIC = "\x01"
_ROMAN_MULTI = {"ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii", "xiii"}
_AMBIGUOUS_SINGLE = set("ivxlcdm")  # overlaps both the alphabet and roman numerals

# No leading `^`: these are only ever used with re.Pattern.match(string, pos), which already
# anchors the attempt at `pos`. A literal `^` asserts the real start of the whole string (index
# 0), not `pos` — using it here would silently stop every chain after its first marker.
_MARKER_RE = re.compile(rf"\(({ITALIC}?)([A-Za-z0-9]+)({ITALIC}?)\)\s*")
_CONNECTOR_RE = re.compile(rf"{ITALIC}[^{ITALIC}]*{ITALIC}\s*[-—]\s*(?=\()")

Kind = tuple[str, bool]  # (type, italic) — e.g. ("digit", False), ("roman", True)


@dataclass
class ParagraphNode:
    id: str  # e.g. "1026.52(b)(1)(ii)(A)", or "1026.52#p0007" (positional fallback)
    text: str
    order: int  # document order within the section, for stable fallback ids / display


@dataclass
class ParsedSection:
    section: str
    head: str
    xrefs: list[str] = field(default_factory=list)
    citation_history: str | None = None
    paragraphs: list[ParagraphNode] = field(default_factory=list)


def _flatten_with_italic_markers(p: ET.Element) -> str:
    """Flatten a <P>'s mixed content to text, wrapping <I> spans in ITALIC sentinels."""
    parts: list[str] = []
    if p.text:
        parts.append(p.text)
    for child in p:
        inner = "".join(child.itertext())
        parts.append(f"{ITALIC}{inner}{ITALIC}" if child.tag == "I" else inner)
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def _successor(letter: str) -> str:
    return chr(ord(letter) + 1)


def _classify(token: str, italic: bool, stack: list[tuple[Kind, str]]) -> Kind | None:
    if token.isdigit():
        return ("digit", italic)
    low = token.lower()
    if len(token) > 1 and low in _ROMAN_MULTI:
        return ("roman", italic)
    if len(token) == 1:
        if token.isupper():
            return ("upper", italic)
        if low in _AMBIGUOUS_SINGLE:
            # Ambiguous between a top-level letter and a roman numeral. Only treat it as the
            # former if it's the very next letter after an already-open alpha frame of the
            # same italic-ness — otherwise (the common case: "i" showing up as a roman depth-3
            # marker while some unrelated "a" sits at depth 1) it's roman.
            for kind, tok in reversed(stack):
                if kind == ("alpha", italic) and _successor(tok) == low:
                    return ("alpha", italic)
            return ("roman", italic)
        return ("alpha", italic)
    return None  # unrecognized marker shape -> caller falls back to a positional id


def _place(stack: list[tuple[Kind, str]], kind: Kind, token: str) -> list[tuple[Kind, str]]:
    for depth, (k, _) in enumerate(stack):
        if k == kind:
            return [*stack[:depth], (kind, token)]  # sibling (same depth) or dedent
    return [*stack, (kind, token)]  # a new, deeper level


def _path_id(section: str, stack: list[tuple[Kind, str]]) -> str:
    return section + "".join(f"({tok})" for _, tok in stack)


def parse_section_xml(xml_text: str) -> ParsedSection:
    root = ET.fromstring(xml_text)
    div8 = root if root.tag == "DIV8" else root.find(".//DIV8")
    if div8 is None:
        raise ValueError("no <DIV8> (section) element found")
    section = div8.get("N", "")

    parsed = ParsedSection(section=section, head="")
    stack: list[tuple[Kind, str]] = []
    order = 0

    for child in div8:
        if child.tag == "HEAD":
            parsed.head = "".join(child.itertext()).strip()
            continue
        if child.tag == "XREF":
            parsed.xrefs.append("".join(child.itertext()).strip())
            continue
        if child.tag == "CITA":
            parsed.citation_history = "".join(child.itertext()).strip()
            continue
        if child.tag != "P":
            continue  # unexpected element type; ignore rather than guess

        flattened = _flatten_with_italic_markers(child)
        pos = 0
        matched_any = False
        local_stack = stack
        while True:
            m = _MARKER_RE.match(flattened, pos)
            if not m:
                break
            italic = bool(m.group(1) or m.group(3))
            token = m.group(2)
            kind = _classify(token, italic, local_stack)
            if kind is None:
                break
            local_stack = _place(local_stack, kind, token)
            pos = m.end()
            matched_any = True
            conn = _CONNECTOR_RE.match(flattened, pos)
            if not conn:
                break
            pos = conn.end()

        # The node's text is the FULL <P> content, including any leading marker chain and its
        # connectors — not just the tail after the last marker. Slicing to the tail would
        # silently discard exactly the kind of change this pack's decoys live in (e.g. the
        # hyphen -> em dash edit in the connector between a compound heading's markers).
        text = flattened.replace(ITALIC, "")
        if matched_any:
            stack = local_stack
            node_id = _path_id(section, stack)
        else:
            node_id = f"{section}#p{order:04d}"

        parsed.paragraphs.append(ParagraphNode(id=node_id, text=text.strip(), order=order))
        order += 1

    return parsed
