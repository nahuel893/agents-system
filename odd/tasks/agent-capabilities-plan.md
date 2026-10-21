# Agent capabilities plan — CLI, sub-agents, swarms, basic tools

Requested by the owner on 2026-10-18 from the root `to-do` list:
1. A CLI that is properly designed and tested.
2. Agent swarms.
3. Sub-agents, tested.
4. Basic tools.

The owner asked for an exhaustive plan, the corresponding document, the missing ADRs and the missing ADR items.

## Objective

Produce a delivery plan for the four features plus the ADRs they need, ready for the owner to review and accept. This task writes documentation only: no source code changes.

## Scope (authorized)

- Write a delivery plan: `docs/delivery/agent-capabilities-plan.md` plus an ES twin.
- Write new ADRs, status Proposed, EN + ES:
  - **006, agent delegation.** The number is reserved by #170.
  - **012, confined code execution.** The number is reserved by #284.
  - **013, workspace tools.**
  - **014, agent swarms.**
  - **015, the command-line interface.**
- Add amendment notes to the existing ADRs these new ones amend: 002, 003, 004, 005, 010 and 011.
- Fix the dangling `ADR-002 G.4` reference in `docs/architecture/webhook-delivery.md` and its ES twin.
- Add an ADR index (`docs/architecture/adr-index.md` plus an ES twin). None exists today, so "listed wherever the other ADRs are listed" has nowhere to point.

Not in scope:
- Source changes.
- Creating implementation issues. That waits for owner review of the ADRs.
- Merging. Proposed ADRs wait for the owner, as PR #160 and PR #191 do.

## Evidence (exploration, 2026-10-18)

Four read-only explorers mapped the ground. Their key findings:

- **CLI.** The #312 worktree holds T1 only (skeleton plus `serve`, commit ab823a7, not pushed). There is no exit-code contract and no `--json`. structlog writes to stdout in library mode because `setup_logging()` is only called from `main.py`. Migrations are referenced from the Dockerfile, `docker-compose.prod.yml`, `live_harness._run_migrations`, 12 test modules (`rg -l alembic tests` at 98aa9e8) and EN/ES docs. `check` cannot reuse `resolve_tool_surface` as it stands, because an unknown tool raises `InjectionError`.
- **Sub-agents and swarms.**
  - No runtime exists. `delegation_policy` and `max_delegation_depth` are parsed but never enforced (`agent/graph.py:114`), and `spawn:*` has no consumer.
  - The docs conflict on child permissions: the child manifest intersected with the user's RBAC, versus #170's "never exceeds its parent".
  - Constraints a fan-out runs into (Engram #852):
    - one `AsyncSession` per turn, so tool calls run sequentially;
    - turn admission is capped at 10;
    - budgets are written at turn end;
    - audit has no agent or parent id.
- **Basic tools.**
  - `use_term` takes argv only, with no shell, inside bwrap.
  - `read_file` is bounded to the root and capped in bytes, with no offset; it requires `read:files` at T3.
  - Nothing is registered by default.
  - There is no write, edit, list, grep or web-fetch tool, and no SSRF guard.
  - Workspaces: one fixed root, or a temp dir per call for command tools. #284 asks for one workspace per (runtime, subject).
  - R4 bars T3 tools from agents marked `untrusted_input`.
- **ADRs.**
  - Present on main: 001-005, 007, 010 and 011.
  - 008 and 009 exist only on open PRs #160 and #191. 006 is reserved by #170 and 012 by #284, so the next free number is 013.
  - ADR-002 numbers its items globally from A.1 to H.34. Amendments go in a blockquote at the head of the amended item.
  - Dangling reference: `ADR-002 G.4` in `webhook-delivery.md:161`.
  - No ADR index exists, and no test enforces ADR shape or EN/ES twins.

## Tasks

- [x] T1 — Explore the four features and the ADR inventory (route: delegated, 4 read-only explorers in parallel; trigger: mapping more than 5 lookups per area).
- [x] T2 — EN: ADR-006, 012, 013, 014 and 015, the amendment notes, the G.4 fix, the ADR index and the delivery plan (route: delegated writer on Opus; trigger: 2+ non-trivial files, design work).
- [x] T3 — ES twins of every file T2 created or changed (route: delegated writer on Sonnet; trigger: 2+ non-trivial files, translation).
- [ ] T4 — Structural readback, forbidden-terms scan, link check, commit, PR left open for the owner (route: inline).
- [x] T5 — Align ADR-015 and Wave 1 with PR #317, the cloud CLI for #312 (route: delegated writer on Opus; trigger: 2+ non-trivial files, EN + ES). The owner approved this on 2026-10-20 ("Si hacelo"):
  - D1, D2 (with a `--strict` flag) and D4 follow what the PR built.
  - `--json`, `ask` and `--env-file` move to a follow-up PR.
  - ADR-005 gets an amendment note for the migration path.
- [x] T6 — Split the branch into eight commits and run the native review on each (route: inline git, native review per commit; trigger: START on the whole branch stopped with `lens_context_budget_exceeded`). The owner chose this on 2026-10-21 ("Dividir y revisar"). The pre-split branch is kept as `backup/acp-pre-split` (74d1f8b). The commits:
  1. ADR-006
  2. ADR-012
  3. ADR-013
  4. ADR-014
  5. ADR-015
  6. the index, the amendment notes and the G.4 fix
  7. the plan EN, with this document
  8. the plan ES
- [x] T7 — Address the 16 non-blocking advisory findings from the T6 reviews, EN + ES (route: delegated writer on Opus; trigger: 2+ non-trivial files, design clarifications).

## Acceptance criteria

- Every new ADR follows the house template:
  - the `# ADR-NNN — Title` heading;
  - a status line;
  - Summary, Context, Decision, Consequences and Alternatives sections.
- Every decision the owner has not yet taken is marked as an owner decision, with options and a recommendation.
- Each amended ADR carries a blockquote note at the amended item, and the amending ADR lists that item in its `Amends:` line.
- The plan maps every work item to an existing issue or marks it "new issue". Each item has dependencies, acceptance criteria, tests (offline plus the live modules AGENTS.md requires) and docs.
- EN and ES twins exist for every new or changed file.
- `rg -c -i -f .pi/ops/forbidden-terms.txt` is clean on every changed file.

## Progress

- 2026-10-18: T1 done. Worktree `agents-system-worktrees/agent-capabilities-plan`, branch `docs/agent-capabilities-plan` from 98aa9e8.
- 2026-10-18: T2 done.
  - **New EN files:** five ADRs (006: 170 lines, 012: 180, 013: 171, 014: 140, 015: 228), `adr-index.md` (40) and `docs/delivery/agent-capabilities-plan.md` (620).
  - **Amendments:** notes in ADRs 002, 003, 004, 005, 010 and 011, plus the G.4 heading fix in `webhook-delivery.md`. These come to 40 insertions and 10 deletions.
  - **Writer-reported checks:** forbidden-terms clean, no `/home/` paths, every relative link resolves, only allowed files touched.
  - **Deviations the writer reported:**
    - The toolkit lives under `connectors/workspace`.
    - `confined:python` and `confined:shell` are a new family.
    - `read:workspace` and `write:workspace` are open to `untrusted_input` agents, because they run no code.
    - `AgentDefinition` gains a description field, used for delegate tool descriptions.
    - The deployment wires the delegation edges.
    - A `delegation` capability is added to ADR-010.
    - The next free ADR number is now 016.
  - **Owner decisions left open:**
    - ADR-006 D3: the child's permissions.
    - ADR-006 D6: the spend caps for the delegation tree.
    - ADR-012 D2: untrusted-input agents and confined execution.
    - ADR-012 D2 and D6: whether execution needs an approval checkpoint.
    - ADR-013 D5: the tier of web fetch.
    - ADR-014 D8: the swarm's first use case.
- 2026-10-18: T3 done.
  - **ES twins:** 7 new files and 7 updated ones, with the same line counts as EN.
  - **Heading parity:** 15/14/14/16/19/4/48. The D and work-item id counts match.
  - **Parent readback:**
    - forbidden-terms scan exit 1 (clean) over `docs` and `odd`;
    - no new absolute paths. The only pre-existing ones are in `odd/tasks/durable-webhook-delivery.md`, which this task does not touch.
    - `pytest -k 'doc or adr or feature or twin or stale or link'`: 144 passed.
- 2026-10-20: T5 done.
  - **ADR-015 (EN + ES):**
    - D1, D2 and D4 now describe what PR #317 built. The exit codes are 0/1/2/130, plus 3 from `check --strict`. Logs go to stderr at ERROR, and `-v` gives DEBUG.
    - D3, D5 and D9, plus D8's stderr tool calls and D11's golden and subprocess tests, move to CLI-6, the follow-up.
    - D12 now records how the work is delivered: #317, then CLI-3 with #310, then CLI-6.
  - **ADR-005 §4** gets an amendment note for the packaged migration path.
  - **Plan Wave 1:**
    - CLI-1 is now the merge gate for #317. It requires the live CLI chat scenario, plus the APP and RT sets.
    - Each CLI item has a status line.
    - CLI-6 is the follow-up.
  - **Checks:**
    - forbidden-terms scan exit 1 (clean);
    - no `/home/` paths;
    - heading parity: ADR-015 20/20 and the plan 48/48;
    - `pytest -k 'doc or adr or feature or twin or stale or link'`: 144 passed.
- 2026-10-21: T6 done.
  - **The split.** Eight commits, ee45f0c to 415de84. The tree equals the pre-split branch plus this document's T6 entry.
  - **Native review, one slice at a time.** The owner granted every consent.

    | Slice | Commits | Lenses | Result |
    |---|---|---|---|
    | 1 | ADR-006 + ADR-012 | reliability | approved, acknowledged |
    | — | ADR-013 | none (passive) | — |
    | 2 | ADR-014 + ADR-015 | reliability | approved, acknowledged |
    | 3 | the index, the amendment notes and the G.4 fix (high risk) | all four | approved, acknowledged |
    | 4 | the plan EN with this document | reliability | approved, acknowledged |
    | 5 | the plan ES | reliability | approved, acknowledged |

  - **Advisory findings.** The reviews left 16 non-blocking advisory findings. They go to T7.
- 2026-10-21: T7 done. All 16 findings are fixed in EN and ES, and none was skipped.
  - **ADR-012.** A quota-backed workspace, with `/tmp` as a capped tmpfs. A host without a quota fails closed with `sandbox_unavailable`. The per-workspace lock is in-process, and the single-process limit is stated; purge, export and delete take the same lock.
  - **ADR-014.**
    - A child waiting on its own delegates releases its slot.
    - Settlement is shielded from cancellation.
    - Reservations expire at the root timeout plus a margin.
    - A failing child no longer cancels its siblings.
  - **ADR-015.** `ask` exits 4 on `tool_errors` or `timed_out`, and `check` defines exit 2 as a usage error.
  - **ADR-006.** D8 gains five mechanism cases.
  - **The index.** The ES twin link is fixed, and the next free number is derived from the table.
  - **The plan.** The CLI-4 exit codes and the WS-4 acceptance are fixed. The plan's acceptance lines mirror the new guarantees.
  - **Checks:**
    - forbidden-terms clean;
    - no `/home/`;
    - heading and line parity in every EN/ES pair;
    - `pytest -k 'doc or adr or feature or twin or stale or link'`: 144 passed.
  - **Native review of 166c46f.** Assessed high risk (15 files, 229 lines). The owner granted consent. Lineage `review-572ccf2b873077cf`: four lenses, approved and acknowledged.
  - **Advisory findings, not fixed here.** The review left seven non-blocking findings, kept as follow-ups for the owner's ADR review:
    - ADR-015:107, two findings: the exit-4 row of the table reads as contradicting D9.
    - ADR-015:220: whether retrying `ask` after exit 4 is safe.
    - ADR-012:109: availability cost of failing closed without a quota.
    - ADR-012:129: the export wait bound is not guaranteed.
    - ADR-014:78: the reservation margin is not specified.
    - Plan:440: quota conformance cannot be tested offline.
