# Architecture decision records

Every ADR of this repository, with its status and where its decision is tracked. An ADR records one decision, why it was taken and what it changes; the code and the feature docs say how the decision is used.

## Index

| ADR | Title | Status | Issue | Document |
|---|---|---|---|---|
| 001 | Runtime topology | Accepted | — (task D-029) | [adr-001](adr-001-runtime-topology.md) |
| 002 | Agent model and capabilities | Accepted, implementation pending per item | — (items map to issues) | [adr-002](adr-002-agent-model-and-capabilities.md) |
| 003 | Permission hierarchy | Accepted | — | [adr-003](adr-003-permission-hierarchy.md) |
| 004 | Library-first custom agents | Accepted | — | [adr-004](adr-004-library-first-agents.md) |
| 005 | Operational safety and governance roadmap | Proposed | — | [adr-005](adr-005-operational-safety-roadmap.md) |
| 006 | Agent delegation (sub-agents) | Proposed | #170 | [adr-006](adr-006-agent-delegation.md) |
| 007 | Read-only SQL tool | Accepted | #80 | [adr-007](adr-007-read-only-sql-tool.md) |
| 008 | Model Context Protocol (MCP) support | Proposed, on PR #160, not merged | #159 | Not on `main` yet |
| 009 | Agent versioning and a development lifecycle per agent | Proposed, on PR #191, not merged | #189 | Not on `main` yet |
| 010 | Capability-based evals, with predefined roles as reference agents | Accepted | #219 | [adr-010](adr-010-capability-evals-and-reference-agents.md) |
| 011 | End-user scope: turn subject, per-user data, budgets and proactive actions | Accepted | #253 | [adr-011](adr-011-end-user-scope.md) |
| 012 | Confined code execution and per-subject workspaces | Proposed | #284 | [adr-012](adr-012-confined-code-execution.md) |
| 013 | Workspace tools: built-in file and command tools | Proposed | none yet | [adr-013](adr-013-workspace-tools.md) |
| 014 | Agent swarms | Proposed | none yet | [adr-014](adr-014-agent-swarms.md) |
| 015 | The command-line interface | Proposed | #312 | [adr-015](adr-015-command-line-interface.md) |

Each ADR has a Spanish twin with the same file name under [`docs/architecture_es/`](../architecture_es/).

## Numbers

- **Reserved before writing.** An issue may reserve a number before the ADR exists, as #170 did for 006 and #284 for 012. A reserved number is never reused for something else.
- **Proposed on a branch.** 008 and 009 are taken by their open pull requests, even though their files are not on `main`.
- **The next free number** is one above the highest number in the table or reserved by an issue. When this index was last updated, that was 016. Add a row when you take a number, so the table stays the source.

## Conventions

- **The template.** Line 1 is `# ADR-NNN — Title`. Line 3 is the status line: `**Status:** … · **Date:** … · **Amends:** … · **Issue:** #N`. The sections are Summary, Context, Decision, Consequences, Alternatives considered and Delivery.
- **Numbering inside an ADR.** Newer ADRs number their decision items `D1`, `D2`, …. ADR-002 numbers its items globally, from A.1 to H.34, and a reference to one names both, such as "ADR-002 C.11".
- **Citations.** `#NN` is an issue or a pull request. A hash in backticks is a commit.
- **Amendment notes.** An ADR that changes an earlier one lists the changed items in its `Amends:` line. Each amended item gets one blockquote at its head: `> **Amended by ADR-0NN:** …`. A note from a Proposed ADR says "(Proposed)" until the owner accepts it.
- **Owner decisions.** A decision the owner has not taken is marked as `> **Owner decision (open):** …`, with the options, their tradeoffs and a recommendation. The rest of the ADR is written to hold under the recommendation.
- **Acceptance.** The owner accepts an ADR. Its status line then gains the date, and its open decisions resolve as recorded.
