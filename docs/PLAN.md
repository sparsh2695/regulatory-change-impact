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

## Schema change log
(Record each field added or changed, the milestone that needed it, and why.)
