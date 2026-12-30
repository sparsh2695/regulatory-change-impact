# Regulatory Change Impact Assistant

Milestones, refresh plan and decisions log: see @docs/PLAN.md

## What this is
A domain-agnostic engine. Given an old and a new version of a regulation section and a
policy document, it:
1. Diffs the regulation versions (in code, not the LLM)
2. Summarizes what changed and whether the change is substantive
3. Maps each change to the affected policy clauses
4. Labels each match: covered / gap / conflict / not applicable, with citations to both texts
5. Drafts a remediation (policy redline + task with effective date) for human approval

## Key terms
- Regulation: the government's rule (e.g., Reg Z). Binding; only the issuing agency changes it.
- Policy: an organization's own document stating how it complies or what it promises
  (e.g., a card agreement, a privacy policy, an internal disclosure policy).
- Citation: a pointer in the output linking each claim to the exact supporting passage.
  Every finding carries two: a regulation section ID (with version date) and a policy clause ID.

## Architecture rules
- Engine is domain-agnostic. Domain specifics live in /packs/<domain>/pack.yaml
  (sources, CFR title/parts, policy docs, applicability profile). Never hardcode a domain.
- Deterministic work stays in code: fetching, diffing, dates, IDs, effective-date math.
  The LLM is used only for judgment (summarizing, mapping, labeling, drafting).
- Workflow, not agent: route -> map -> judge -> check citations -> draft. Each step testable alone.
- No citation = no claim. A code-level citation checker drops any finding without a valid
  regulation section ID and policy clause ID.
- Use the Messages API citations feature with section-level search-result blocks titled by ID.
- Use tool-based structured output for labels; validate against a schema.
- Prompt-cache the system prompt and policy text.
- Before writing API or MCP code, check the current Anthropic and MCP SDK docs. Course
  material may be outdated (e.g., MCP SDK v1 vs v2, forced tool_choice, assistant prefill,
  temperature on newer models).

## Data sources

### Regulation text (federal): eCFR versioner API — free, no key
- Base: https://www.ecfr.gov/api/versioner/v1
- Available dates per title: /titles.json
- Section text at a date: /full/{YYYY-MM-DD}/title-{N}.xml?part={P}&section={S}
- Version history for a part: /versions/title-{N}.json?part={P} (find amendment dates;
  the "substantive" flag helps separate real changes from editorial ones)
- Docs: https://www.ecfr.gov/developers/documentation/api/v1
- Cache every response in /data/raw/ecfr/ with fetch date. Never edit raw files.

### Pack 1 — Finance (credit cards)
- Regulation: Reg Z, 12 CFR part 1026. Start with credit card sections (Subparts B and G).
- Policy documents: CFPB Credit Card Agreement Database
  https://www.consumerfinance.gov/credit-cards/agreements/
  Quarterly collection from 600+ issuers; earlier quarters are linked from that page.
  Start with 3–5 agreements from different issuers. Save to /packs/finance/policies/
  with source URL and quarter.
- Replay: pick a Reg Z amendment from the version history, pair it with an agreement from
  the quarter before it took effect, then compare against the issuer's later agreement.

### Pack 2 — Privacy
- Policy documents with expert labels:
  - C3PA (primary answer key): expert annotations of CCPA-mandated disclosures from
    411 organizations. Paper: https://aclanthology.org/2024.emnlp-main.217
    (find the dataset link in the paper).
  - OPP-115: 115 website privacy policies annotated by law students.
    https://usableprivacy.org/data (OPP-115_v1_0.zip). Labels general data practices,
    not one specific law; use as a secondary benchmark. Cite the paper if used.
  - Princeton-Leuven longitudinal corpus (snapshots as git commits, for replay):
    https://github.com/citp/privacy-policy-historical
- Regulation side:
  - Federal: COPPA, 16 CFR part 312 (via the eCFR API).
  - California: CCPA statute and CPPA regulations are NOT in the eCFR. Download the official
    text once, store as a static dated file in /packs/privacy/regs/, record the source URL.
    This proves the engine is source-agnostic.

### Policy strategy
- v1 uses real public documents (card agreements, privacy policies). These are
  customer-facing proxies for internal policies; say so in the README.
- Synthetic internal policy suite (added at milestone 6): generated from an OLDER regulation
  version, gaps planted by hand, reviewed and edited by a human, labeled "synthetic" in file
  names, metadata and reports. Never let the same run generate and grade the same policy.

## Domain pack schema (/packs/<domain>/pack.yaml)
The sketch below shows the SHAPE only. It is not a spec and its values are placeholders.
Rules:
- In plan mode at milestone 1, propose the schema from what the engine actually needs, show
  how it differs from this sketch and why, and wait for approval before writing it.
- Never copy sketch values. Every value must come from real data:
  - compare_dates: chosen from the eCFR /versions endpoint where the listed sections actually
    changed (prefer versions flagged substantive). Show me the candidates; I pick.
  - sections: verified to exist at both dates via the eCFR API.
  - policies: real files with real source URLs and collection quarter. No placeholder URLs.
- Implement the schema with Pydantic and a `validate-pack` command that checks: files exist,
  dates are valid and available in eCFR, section IDs resolve at both dates, kind is
  public|synthetic, and every eval file referenced exists. Fail loudly; never auto-fix.
- Keep the schema minimal; add fields only when a milestone needs them, and log the change
  in docs/PLAN.md.

```yaml
# SKETCH ONLY — placeholder values, do not copy
id: finance
name: Credit cards (Reg Z)
regulations:
  - id: regz
    source: ecfr              # ecfr | static_file (e.g., CCPA text)
    title: 12
    part: 1026
    sections: ["<verified section ids>"]
    compare_dates: { old: "<from /versions>", new: "<from /versions>" }
policies:
  - id: "<issuer>-<quarter>"
    path: packs/finance/policies/<file>
    source_url: "<real CFPB database URL>"
    collected: "<YYYY-Qn>"
    kind: public              # public | synthetic
applicability:
  entity_type: "<e.g., card issuer>"
  products: ["<e.g., consumer credit card>"]
context_lookup:
  enabled: false
  allowed_domains: [consumerfinance.gov, ecfr.gov, federalregister.gov]
evals:
  planted_gaps: evals/<domain>/planted_gaps.yaml
  decoys: evals/<domain>/decoys.yaml
  replay: evals/<domain>/replay.yaml
```

## Agent roadmap (why v1 is a workflow)
- v1 engine is a fixed workflow: same steps every run, each testable, auditable, predictable cost.
- The MCP server is the agent layer: when connected to Claude Desktop/Claude Code, Claude plans
  which tools to call (list_packs -> diff_section -> analyze_impact ...). Reliability lives
  inside the tools; flexible planning happens on top.
- Later, bounded agent steps (each with a tool-call cap and full logging):
  1. Investigation step for ambiguous changes: follow cross-references, read the rule preamble.
  2. Pack builder: given a new domain (e.g., HIPAA), research sources and DRAFT pack.yaml;
     a human reviews and edits before validate-pack runs.
  3. v2 monitoring: watch sources without APIs (agency guidance, FAQs, enforcement news)
     using web search restricted to allowed_domains.

## Evals (/evals)
- Planted gaps: deleted clause, wrong number/deadline, outdated citation, contradiction.
- Decoys: harmless rewording/reordering that must NOT be flagged (measures false alarms).
- Historical replay: real amendment vs matching policy (finance); policy snapshots (privacy).
- Expert-label benchmark: score mapping against C3PA (and OPP-115 as secondary).
- Synthetic internal policy suite (milestone 6), reported separately.
- Run each eval twice; pass criteria written in evals/README.md BEFORE running.
- Report: gaps found, gaps missed, false alarms, citation validity, cost and time per run.
- Use code graders where the answer is exact; model graders only with a rubric and an
  "unknown" option; hand-check a sample of model-graded items.

## MCP server (/mcp_server)
Tools (model-controlled; Claude decides when to call them):
- list_packs()
- get_section(pack, section_id, date)            # mirrors the resource for tools-only clients
- diff_section(pack, section_id, old_date, new_date)
- analyze_impact(pack, section_id, old_date, new_date, policy_id)   # full workflow, cited output
- draft_remediation(analysis_id)
Resources (app-controlled; the user or app attaches them as context):
- reg://{pack}/{section_id}@{date}
- policy://{pack}/{policy_id}/{clause_id}
Prompts (user-triggered, e.g., from a slash/prompt menu):
- impact_report(pack, section_id, policy_id)
Transport: stdio first (Claude Desktop / Claude Code); Streamable HTTP later for hosting as a
custom connector. Every capability must also be reachable through a tool.

## Optional context lookup (v1, off by default)
For ambiguous changes, use the web search tool with allowed_domains limited to the issuing
agency (consumerfinance.gov, ecfr.gov, federalregister.gov, ftc.gov). Results must be cited
and may never override the regulation text.

## Out of scope (v2)
Scheduled monitoring and alerts, multi-user/org setup, more state and EU sources, polished UI.
Periodic project refresh (every 3–6 months) via a manually triggered GitHub Actions workflow
(workflow_dispatch). Public repos auto-disable scheduled workflows after 60 days of no activity.

## Guardrails
- Demo only, not legal advice; state this in the README and the demo UI.
- Use only public, de-identified data. Respect dataset licenses and citation requirements.
- Never commit secrets; .env is in .gitignore.

## Cost
Use Haiku for bulk eval runs; a stronger model for judging. Cache aggressively. Keep eval sets
small until pass rules are met.

## Working style
- Plan mode before each milestone; small steps; run tests after each step.
- Commit after each working step (checkpoints are local undo, git is history).
- Ask before adding dependencies or changing the architecture rules above.
- Record every decision in docs/PLAN.md under "Decisions log".
