# ADR-006 — Agent delegation (sub-agents)

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-002 A.6; ADR-003 (`Spawn` family); ADR-005 §3; ADR-010 §1 (a `delegation` capability), §2 (built-in spawn permissions); ADR-011 §1, §2, §5 · **Issue:** #170

## Summary

A parent agent delegates to a child agent by calling a tool. Each child the parent may use becomes one tool on the parent, `delegate_<child>`. The tool exists only when the parent's `delegation_policy` permits the child and the deployment grants `spawn:<child>`. Child runtimes are built once, when the parent is built, from agents the deployment registers. The model never names an agent that was not wired at build time.

The child runs a fresh, bounded turn:

- **Input:** the parent's task text.
- **Identity:** the same end user (turn subject), with the parent agent as the actor.
- **Limits:** its own, nested inside the parent's tool-call timeout.
- **Permissions:** its own grant, never widened by the parent.

Its reply comes back to the parent as untrusted data. Failures come back as structured results, never as exceptions. Depth is enforced. Usage and audit carry one correlation id across the parent and the child. If the parent reads untrusted input, the child is built as untrusted too. As a result, a channel-facing agent can never reach a T3 tool through delegation.

## Context

**What exists is declaration only.**

- **The policy.** `delegation_policy` is a field of `AgentDefinition` (`src/agents_system/agent/spec.py:281`), folded like `memory_policy`. Nothing reads it.
- **The depth limit.** `max_delegation_depth` defaults to 2 (`src/agents_system/harness/loader.py:178`). The graph says it is "not yet read here" (`src/agents_system/agent/graph.py:113-114`).
- **The permission family.** `Spawn` is a T2 family (`src/agents_system/permissions/builtins.py:49`). Its three wire names, `spawn:sales-agent`, `spawn:data-agent` and `spawn:summary-agent` (`builtins.py:152-154`), have no consumer. ADR-010 keeps them registered "until ADR-006 (#170) decides delegation".
- **The reference orchestrator.** It declares those three permissions (`examples/agents/orchestrator/manifest.md:14-16`) and `delegation_policy {allowed: true, permitted_child_roles: [...], max_depth: 2}` (`examples/agents/orchestrator/policy.md:17-23`).
- **The runtime.** No spawn tool and no child-run code exist in `src/`.
- **ADR-002 A.6** records this as "declared, not executable".

**The docs disagree on child permissions.**

- `docs/architecture/permission-model.md:85-94` says the child's set is the child manifest intersected with "the requesting user's current RBAC grants", and that the parent cannot grant beyond its own grants.
- `docs/architecture/delegation-policy.md:71-73` says the child is evaluated "independently against the requesting user's RBAC set", whatever the parent holds.
- #170 says "a child can never exceed its parent".

Per-user RBAC does not exist yet (#15). The grant that exists is the deployment's, per runtime id (`DEPLOY_GRANTS`; ADR-003, resolved decision 5).

**A.6's prerequisites, revisited.** A.6 deferred delegation until A.1 (durable agent identity, #23) and A.2 (per-principal identity, #15) existed. Both have stand-ins now:

- **Which agent.** ADR-004 D5 gives every registered agent a stable, deployer-chosen runtime id.
- **Which end user.** ADR-011 binds a turn subject and a turn actor to every turn (`run_turn(subject=, actor=)`, `graph.py:1467-1478`).

Delegation keys on these two. It does not need #23.

**Runtime facts that shape the design:**

- **Tool calls run one at a time.** `_execute_tools` (`graph.py:617`) opens one `AsyncSession` per tool step and runs that step's calls sequentially; its docstring forbids `asyncio.gather`.
- **Limits nest.** A tool call must fit its turn (`check_effective_limits`, `src/agents_system/execution_limits.py:96-111`). A channel turn must fit the outbox lease, with a 60 s margin (`check_turn_fits_lease`, `execution_limits.py:64-75`).
- **Actor kinds are a closed set:** `channel`, `api`, `operator`, `scheduler` and `library` (`src/agents_system/subject.py:24-25`).
- **Audit events** carry `actor` and `subject` (`src/agents_system/audit/events.py:27-28`), but no agent or parent id.
- **Usage** is written to the ledger once, at turn end, under the runtime id, the subject and the actor (`_record_usage`, `graph.py:1917`).
- **Untrusted data has a primitive.** `UntrustedData` (`src/agents_system/agent/untrusted.py:43`) is rendered with a per-turn random boundary (`render_untrusted_blocks`, `untrusted.py:84`). #259, untrusted blocks for tool output, is open.

**Sequencing.** #170 placed this after the memory MVP and the MCP client. The memory issues (#24, #28) are closed. #169 (MCP client) is open, but delegation does not depend on it. A delegate tool is an ordinary `ToolSpec`; MCP tools would only be more tools a child can hold.

## Decision

### D1 — Delegation is a tool

- **One tool per child.** Each permitted child becomes one tool on the parent, `delegate_<child>`. It requires `spawn:<child>`, a `Spawn` subclass at T2, so Layer 2 revalidates every call (ADR-002 C.10).
- **The name and its permission.** `<child>` is the child's name as the parent's `delegation_policy.permitted_child_roles` lists it. A `spawn:<child>` declared in a manifest is registered as a `Spawn` subclass on load, the way a `run:` permission is registered as a `Run` subclass (ADR-003, "Registry and wire format"). A name that does not form a valid tool name fails at load.
- **The description.** The tool's description is the child's own description, a new typed, bounded field on the definition (`description:` in the frontmatter, `Agent(description=...)`). A child without one cannot be delegated to, and the parent's build fails. Today `AgentDefinition` has no description field.
- **Both sides must allow it.** The parent's `delegation_policy.allowed` and `permitted_child_roles` must name the child, and the deployment must grant `spawn:<child>` to the parent's runtime id. With no policy, or no grant, there is no tool. The default stays "no delegation".
- **Delegating is not escalating.** Escalation to a human stays `send:escalation` (`delegation-policy.md`); a delegate tool never replaces it.

### D2 — Child runtimes are built once, at parent build time

- **The deployment wires each edge.** Each edge is a parent runtime id, a child name and the child's registered runtime id. Served, this is a new `create_app(delegates=...)` argument or a `DELEGATES` variable shaped like `DEPLOY_GRANTS`. In library use, the caller passes the child `Agent` and its grant to the parent's build. These names are illustrative; the implementation issue fixes them.
- **A dedicated runtime per edge.** The parent's build builds one child runtime per edge. It uses the child's definition, the child's deployment grant and the child's limits, with the parent's taint applied (D3).
- **Recursion is bounded.** A child that delegates builds its own children the same way, up to the depth in D5. A cycle fails the build.
- **Fail at build, not mid-turn.** A missing child, an unbuildable child, a child over the depth limit, or limits that do not nest (D5) fail the parent's build with an error naming both agents.
- **Nothing is built later.** No runtime is ever built per call. The model chooses only among the tools that already exist.

### D3 — Child permissions

> **Owner decision (open):** where a child's effective permissions come from. This resolves the conflict between `permission-model.md`, `delegation-policy.md` and #170.
>
> - **Option A — child ⊆ parent.** The child's set is its ceiling ∩ the parent's effective grants. It is simple, and it matches #170's wording. But the parent must then hold every permission any specialist child needs, so the orchestrator ends up as privileged as the union of its children. That defeats specialist children and widens what an injected orchestrator prompt can reach through its own tools.
> - **Option B — the child's own grant.** The child's effective set is the child ceiling ∩ the deployment's grant for the child's runtime id. When #15 adds per-principal grants, the current principal's grants intersect too, which is the "user's RBAC" both docs describe. The parent can never widen the set, and `spawn:<child>` is the only authorization edge between the two agents.
>
> **Recommendation:** Option B. Least privilege holds per agent, a deployer reads each agent's powers from its own grant, and #170's intent ("a child can never exceed" what it was given) holds, because nothing flows from parent to child. The rest of this ADR assumes Option B.

**Taint propagates in both options.**

- **The rule.** If the parent resolves `untrusted_input: true`, the dedicated child runtime is built with `untrusted_input: true`, whatever the child's own definition says.
- **What it blocks.** The build then applies R4 (no T3 permission; ADR-003) and C.11, so a child that holds a T3 permission or `exec:*` fails the parent's build.
- **What it guarantees.** No T3 tool and no `exec:*` is reachable through delegation from a channel-facing agent, at any depth.
- **Text is not taint.** A child built for a trusted parent keeps its own flag. Untrusted input can still reach it as task text, which D4 treats as data.

### D4 — Handoff

- **What the parent sends.** The delegate tool's input is a task string plus optional context items, all bounded: proposed defaults are 4,000 characters for the task, and at most 8 items of 2,000 characters each, all deployment-configurable with hard caps. The child receives them as its user message, never in its system prompt.
- **A fresh conversation.** The child gets no parent history. Its turn is stateless: no `thread_id`, so no checkpointer thread. Its per-user memory, if any, is the child runtime's own, keyed by its runtime id (ADR-011 §3).
- **Identity.**
  - **Subject:** the parent turn's subject propagates unchanged to the child turn.
  - **Actor:** the parent agent, as a new actor kind `agent` with id `<parent runtime id>`. This amends ADR-011 §1, whose closed set gains `agent`.
  - **A child with no subject.** A subject-scoped tool in the child is refused, as it is in any turn without a subject.
- **What comes back.** The child's final reply returns to the parent wrapped as an untrusted-data block with source `delegate:<child>`, rendered with the same boundary as `render_untrusted_blocks`, and never as plain instructions. The block is size-capped (default 8,000 characters). #259 decides the general mechanism for tool output, and the plan lands it first. If it has not landed, the delegate tool wraps its own result with the same rendering, so delegation is never safe only conditionally.
- **What else comes back.** The result also carries `status`, `child`, `delegation_id` and the child's usage.

### D5 — Limits

- **Depth.** `max_delegation_depth` is enforced. It defaults to 2 (ADR-005 §3), counts edges from the root, and takes the tightest value along the chain. It is checked at build (D2), and again at call time from a context variable that carries the depth, as defense in depth.
- **Timeout nesting.**
  - **The rule.** A child's `total_execution_timeout_s` must be less than the parent's `tool_call_timeout_s`, checked at build.
  - **What it means with the defaults.** The platform defaults (10 s per tool call, 60 s per turn; `loader.py:171-174`) do not nest. A delegating parent needs deployment-raised limits (#278), for example 120 s per tool call and 300 s per turn.
  - **Channels.** A channel-facing parent must still fit the lease (`execution_limits.py:64-75`).
- **Child limits.** They are the child's own, capped by the deployment's ceiling for the child's runtime id.
- **Counting.** A delegate call counts as one tool call of the parent. The child's own tool calls count against the child's `max_tool_calls`.

### D6 — Usage, budgets and audit

- **Usage.**
  - **Where it is recorded.** Child usage goes under the child's runtime id, with the same subject, plus three new fields: `delegation_id` (one per delegate call), `parent_runtime_id` and `root_runtime_id`.
  - **What the parent reports.** The parent's `TurnUsage` reports its children's cost in a separate field, so the ledger never counts it twice.
- **Audit.**
  - **Correlation fields.** Parent and child events carry the same `delegation_id`, plus `parent_runtime_id` and `depth`, in nullable columns added by one Alembic migration.
  - **One new event type.** `delegation_completed` records the child, the outcome, the duration and the usage.
  - **Metrics.** A bounded `child` label taken from the build-time edge set, never from model text.

> **Owner decision (open):** which caps a child's spend counts against.
>
> - **Option A — the child's caps only.** Simple, but a user can spend past the root agent's cap through its children.
> - **Option B — the root's caps cover the tree.** The root agent's per-user caps count the whole delegation tree: records whose `runtime_id` or `root_runtime_id` is the root. Each child's own caps also apply.
>
> **Recommendation:** Option B. The user talks to the root agent, and its cap is the one a deployer reasons about.

### D7 — Failure and cancellation

- **Failure is a result.** A child timeout, error, limit trip, budget refusal or build-time-known refusal returns a structured failure result to the parent: `status: failed` and a fixed `reason`, one of `timeout`, `error`, `limit_reached`, `tool_errors`, `budget_refused`, `depth_exceeded` or `refused`. It is never an exception into the parent's graph, and it counts as a tool error toward the parent's `max_tool_errors` (#289).
- **No error text leaks.** The child's exception text never reaches the parent model; it goes to the log and the audit.
- **Cancellation flows down.** The child turn runs inside the delegate connector's `await`. Cancelling the parent's turn, or its tool-call timeout, therefore cancels the child, and the child closes its open tool calls the way a timed-out turn does today.
- **No shared session.** The child opens its own database session through its own `session_provider`; it never receives the parent's per-step session.

### D8 — Tests

- **Offline:**
  - two-agent tests with scripted models: the tool appears only with policy and grant, and the handoff caps, the untrusted wrapping, the subject propagation and the `agent` actor all hold;
  - mechanism-suite cases (`tests/test_mechanism_suite.py`) for each guard: depth exceeded, missing grant, child above its own grant (Option B), an untrusted parent with a T3 child failing the build, timeout nesting failing the build, and a child timeout returning `failed/timeout`;
  - mechanism-suite cases for the D2 and D7 guarantees, each with an observable assertion:
    - a delegation cycle fails the build, naming both agents;
    - cancelling the parent turn, or tripping its tool-call timeout, cancels the child, and the child's open tool calls are closed;
    - a child that raises returns `failed/error`, and its exception text is absent from the parent's model input but present in the log and the audit;
    - a delegate failure counts toward the parent's `max_tool_errors`;
    - the child's database session is its own, never the parent's per-step session.
- **Live:**
  - a `delegation` behavior capability in ADR-010's suite: a fixture parent with two fixture children on the reference backends. The model must pick the right child, give it a self-contained task, report the child's result, and say so when a child failed;
  - a composition scenario, orchestrator → sales-agent, on the reference model through `tests/test_live_eval_composition.py`;
  - the capability, guardrail and composition runs that AGENTS.md requires for a runtime and permission-model change.

## Consequences

- The reference orchestrator works as its manifest has always claimed, and the three `spawn:*` wire names gain a consumer.
- Delegation adds no new trust path. Every child call goes through Layer 1, Layer 2, the child's own grant, its limits and the audit.
- A delegating parent needs raised, nested limits. The defaults do not nest, and the build says so.
- The child's reply is data to the parent, which costs some fluency: a parent model cannot be told what to do by a child.
- Audit and usage gain nullable columns and one migration.
- `delegation-policy.md` and `permission-model.md` are corrected to Option B, or to the owner's choice, when this ADR is accepted.
- Parallel delegation is out of scope here; ADR-014 builds it on these tools.

## Alternatives considered

- **One generic `spawn(role, task)` tool.** Rejected: the model would name the child, the tool's schema would hide which children exist, and a prompt injection could target any role the grant covers. One tool per child keeps the surface visible and grantable per edge.
- **Building children per call.** Rejected: it moves build-time failures into turns and costs a build per call. Runtimes are cached at boot by design (ADR-001, `app.state.runtimes`).
- **Sharing the parent's history with the child.** Rejected: it leaks context across agents with different grants and makes child turns unbounded.
- **Returning the child's reply as plain text.** Rejected: a child that read untrusted data could steer its parent.
- **Waiting for #169 (MCP client).** Rejected: there is no technical dependency.

## Delivery

| Phase | Scope | Proves |
|---|---|---|
| 1 | `spawn:<child>` registration, the `description` field, delegation edges at build, the delegate tool, taint, depth, timeout nesting, handoff caps, the untrusted reply, failure results | Offline and mechanism tests in D8 |
| 2 | Actor kind `agent`; usage and audit correlation fields and their migration; budget accounting per the D6 decision | Ledger and audit integration tests on Postgres |
| 3 | The reference orchestrator wired to `sales-agent`; the live composition scenario; docs EN + ES (`delegation-policy.md`, `permission-model.md`, a new `docs/platform/delegation.md`, the features row) | The live run AGENTS.md requires |

The work items, their issues and their tests are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).
