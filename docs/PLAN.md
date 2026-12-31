# Project Plan

## Milestones
Each milestone ends in something runnable and testable. Start each in plan mode.

| # | Milestone | Done when |
|---|---|---|
| 1 | Pack schema, fetch and diff | Pack schema proposed in plan mode and approved; `validate-pack` works; compare dates picked from eCFR version history; two dated versions of 3–5 Reg Z sections fetched, cached, and diffed at section level. No LLM. |
| 2 | Policy loader | One card agreement split into clauses with stable IDs. |
| 3 | Map and judge | Hybrid search finds candidate clauses; Claude labels each match (covered / gap / conflict / not applicable) with schema-validated, cited output. |
| 4 | Citation checker | Code drops any finding without a valid regulation section ID and policy clause ID. |
| 5 | Evals on real documents | Planted gaps, decoys, one historical replay; pass rules written first; each run twice. |
| 6 | Remediation + synthetic suite | Redline and task drafts; synthetic internal policy suite added and reported separately. |
| 7 | MCP server | Tools, resources and prompts working over stdio in Claude Desktop or Claude Code. |
| 8 | Privacy pack | CCPA/COPPA sources added without engine changes; scored against C3PA. |
| 9 | Demo and write-up | Simple demo page, README with results and limits, blog post, LinkedIn post. |

## Refresh plan (just in time, 10–20 minutes before each milestone)
Course status: [done] = completed, [new] = not yet taken.

| Milestone | Refresh | Course |
|---|---|---|
| 1–2 | Nothing needed | — |
| 3 | Chunking, embeddings, BM25, multi-index retrieval | Building with the Claude API [done], plus product-search-demo code |
| 3 | Tools for structured data | Claude on Google Cloud [new] (also in Claude with Amazon Bedrock); deeper: Tool use with the Messages API [new] |
| 3 | Prompt caching | Building with the Claude API [done] |
| 4 | Citations | Building with the Claude API [done] |
| 3–6 | Chaining, routing, workflows vs agents | Building with the Claude API [done] (agents and workflows section) |
| 5 | Test sets, code and model grading | Building with the Claude API [done] (prompt evaluation), then Introduction to evals [new] |
| 5 | Benchmarks, run twice, decide pass rules first | AI Fluency for Scientists [new] (benchmark lessons) |
| 7 | Tools, resources, prompts, transports | Introduction to MCP [done], MCP Advanced [done], then Build an MCP server [new] |
| optional | Web search tool, allowed domains | Building with the Claude API [done] |
| all | Plan mode, CLAUDE.md, rewind, clear | Claude Code 101 [done], Claude Code in action [done] |

## Claude Code quick reference
- /plan or Shift+Tab: plan mode (read-only; proposes, does not edit)
- /rewind or Esc Esc (empty prompt): undo Claude's edits to a checkpoint
- /clear: fresh conversation between milestones (project memory stays)
- /compact: shrink a long session
- /memory: view and edit CLAUDE.md
- Second opinion: have a fresh Claude review the plan or eval results before trusting them

## Decisions log
- Scope: assistant first; monitoring is v2.
- Engine is domain-agnostic with domain packs.
- Pack 1: Finance (Reg Z + CFPB card agreements). Pack 2: Privacy (CCPA/COPPA + C3PA, OPP-115).
- Policies: real public documents first (option A); synthetic internal policy suite at milestone 6 (option C) as an extra eval layer. Option B skipped unless a good public manual turns up.
- Workflow, not agent. Deterministic steps in code.
- Web search with allowed domains: optional context lookup, off by default.
- Periodic refresh: manual GitHub Actions run every 3–6 months.
- Pack YAML: schema derived from engine needs, approved in plan mode; the CLAUDE.md sketch is shape only. Values come from real data; compare dates chosen from eCFR version history by me.
- v1 is a workflow; the MCP server is the agent layer (Claude orchestrates the tools).
- Later agent steps, each bounded and logged: ambiguous-change investigation, pack builder (drafts pack.yaml for human review), v2 monitoring of sources without APIs.
- **Milestone 1 compare_dates** (chosen from real eCFR version history, candidates shown before picking): `regz-late-fee-adjustment-2019` (§1026.52, 2018-08-27 → 2019-01-01, CPI safe-harbor bump $27→$28/$38→$39, 83 FR 43505 — cleanest isolated diff, nothing else changes), `regz-late-fee-adjustment-2022` (§1026.52, 2021-11-02 → 2022-01-01, $29→$30/$40→$41, 86 FR 60360 — same CPI mechanism, plus 2 hyphen→em-dash decoys kept deliberately for evals), `regz-libor-transition` (§1026.55, 2021-12-08 → 2022-04-01, adds (b)(7) LIBOR index-replacement exception, 86 FR 69782 — plus a (c)(1) dash decoy, kept deliberately). The CFPB's 2024 late-fee rule (2024-03-15 → 2024-05-14) was considered and rejected: it was later vacated in court, so it isn't operative law.
- `amendments[]`, not `regulations[]` (sketch's name): each entry is one real, dated change event, not "the regulation" as a whole — real data showed §1026.52's annual CPI bumps and §1026.55's one-off LIBOR rule land on completely different dates, so one shared `compare_dates` per regulation (as the sketch implied) doesn't hold. Added a `regulation` field (e.g. `regz`) to carry the "which regulation" grouping instead.
- Amendment ids are permanent once shipped — never renamed or reused, since downstream evals/reports reference them by string. `validate-pack` enforces lowercase-hyphen format (`^[a-z0-9]+(-[a-z0-9]+)*$`) so a bad id can't ship in the first place.
- `docs/PLAN.md` vs `Docs/PLAN.md`: git's index already tracked this file as lowercase `docs/PLAN.md`; only the on-disk directory casing (from macOS's case-insensitive filesystem) was out of sync. Fixed by renaming the directory on disk, with no git history change needed.
- `/data/raw/` added to `.gitignore`: the eCFR cache is fully regenerable from a free public API, fetch-dated, never edited — committing it would bloat the repo with regenerable data.

## Schema change log
| Field | Added at | Why |
|---|---|---|
| `id`, `name` | M1 | Pack identity; referenced by `list_packs()` and every MCP tool call. |
| `amendments[].id` | M1 | Stable, permanent id for one diff fixture (CLI selection, cache naming, eval references). |
| `amendments[].regulation` | M1 | Which regulation this amendment belongs to (e.g. `regz`); separate from `title`/`part` so a pack can span multiple regulations and so `static_file` sources (no CFR title/part) still have a label. |
| `amendments[].source` | M1 | `ecfr` \| `static_file` — modeled now so Pack 2 (CCPA, a static file) doesn't force a schema change later. Only `ecfr` is implemented in M1. |
| `amendments[].title`, `.part`, `.sections` | M1 | Build eCFR URLs; sections validated to resolve (non-placeholder) at both dates. |
| `amendments[].compare_dates.{old,new}` | M1 | Drives the diff; validated against `/versions` so dates are real amendment events. |
| `policies[]` | deferred to M2 | No policy loader yet in M1. |
| `applicability` | deferred to M3 | No mapping/judging step reads it yet. |
| `amendments[].fr_citation` | planned for M3 | Outputs start citing sources then (e.g. "86 FR 69782, Dec. 8, 2021"); would sit unused if added now. |
| `evals` | deferred to M5 | No eval harness yet. |
| `context_lookup` | deferred (off by default, unbuilt) | Optional feature per CLAUDE.md; add fields only when built. |
