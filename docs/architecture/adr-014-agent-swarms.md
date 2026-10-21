# ADR-014 — Agent swarms

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-005 §9 (admission and pool sizing count child turns); ADR-011 §5 (budget reservation before fan-out) · **Depends on:** ADR-006 · **Issue:** none yet

## Summary

A swarm is bounded parallel fan-out inside one orchestrator turn: when the orchestrator's model asks for several ADR-006 delegate calls in one step, they run at the same time. That is all it is.

- **Topology.** The children form a star around the orchestrator. They do not talk to each other, and nothing runs once the turn ends.
- **Caps.** Three caps bound a swarm: children per step, children per turn, and a process-wide child semaphore.
- **Admission.** Child turns run inside the parent's admission slot, so a swarm cannot deadlock the server.
- **Budget.** It is reserved before the fan-out and settled as each child ends, so parallel children cannot overshoot a user's cap.
- **Results.** Each child's result returns as untrusted data, and the orchestrator model aggregates them, reporting partial failures.

The kit provides the harness, the caps and the prompt rules. It does not train an orchestrator.

## Context

**The stance on record.** "No always-on swarm by default" (`docs/architecture/agent-platform.md:69`). This ADR keeps it: a swarm exists only inside a turn that asked for one.

**Tool calls are sequential today.** `_execute_tools` (`src/agents_system/agent/graph.py:617`) opens one `AsyncSession` per tool step and runs that step's calls in a loop. Its docstring states why: "a shared AsyncSession must not be used concurrently (no asyncio.gather here)". Several delegate calls in one step would therefore run one after the other.

**What a fan-out runs into:**

- **Admission.** The server admits at most `max_concurrent_turns` turns (default 10, `src/agents_system/config.py:267`; `TurnAdmissionLimiter`, `src/agents_system/services/admission.py:50`).
- **Pool sizing.** The settings validator requires `database_pool_size + database_max_overflow >= max_concurrent_turns + 2` (`config.py:514-522`).
- **Budgets.** Per-user caps are checked before each model call (ADR-011 §5), but usage is written to the ledger only at turn end (`_record_usage`, `graph.py:1917`). Children running in parallel cannot see each other's spend.
- **No model-call limiter.** Nothing limits the rate of model calls; a fan-out multiplies them.
- **Audit and usage** have no delegation correlation until ADR-006 D6 lands.

**Trained versus prompted orchestration.** Some open-weight models are trained to orchestrate large swarms; one public example drives up to about 100 sub-agents. That skill comes from training. A library that serves any model can supply only bounded mechanics and explicit prompt rules, and must stay safe when a generic model fans out badly.

## Decision

### D1 — Definition

- **What a swarm is.** One orchestrator turn issues several delegate calls (ADR-006 D1) in one model step, and they run concurrently.
- **Star topology in v1.** Children do not talk to each other, share no memory, and see no other child's task. A child that delegates further does so under ADR-006's depth limit, and its own fan-out counts against the same caps (D3).
- **No always-on swarm.** Children live for one delegate call. Nothing persists between turns except what ADR-006 records.

### D2 — Parallel delegate calls

- **A new `ToolSpec` flag.** `ToolSpec` gains `concurrency_safe: bool = False`. A tool sets it only when its connector does not use the step's shared session. The interceptor passes such a connector no shared session.
- **Delegate tools set it.** Each child opens its own session (ADR-006 D7), so ADR-006's delegate tools set `concurrency_safe=True`.
- **The tool step splits in two.** `_execute_tools` runs the concurrency-safe calls of a step concurrently in a task group, bounded by D3. It runs every other call sequentially on the shared session, as today.
- **Each call keeps its own guards.** Each concurrent call keeps its own `asyncio.timeout(tool_call_timeout_s)` and its own audit and metrics.
- **A failing child never cancels its siblings.** Each child's task catches its own exceptions and returns them as its `failed` result (ADR-006 D7), so no exception reaches the task group. Only the turn timeout, or the parent's cancellation, cancels every child.
- **Ordering.** Results are appended in the order the model emitted the calls, whatever order they finish in, so the transcript is deterministic.
- **Counting.** Each delegate call counts as one tool call against `max_tool_calls`. Each failure counts toward `max_tool_errors`.
- **Cancellation.** A turn timeout cancels every child still running. Each one closes as ADR-006 D7 describes.

### D3 — Caps

| Cap | Scope | Proposed default | Over the cap |
|---|---|---|---|
| `max_parallel_children` | One model step | 4 | Calls past the cap are not run; each gets a structured `refused/over_parallel_cap` result, so the model can call again in its next step |
| `max_children_per_turn` | One root turn, all depths | 8 | `refused/over_turn_cap` |
| `max_concurrent_children` | The process | 8 | A child waits for a slot, inside its own tool-call timeout |

- **Where they live.** The first two are execution limits: the definition may tighten them and the deployment sets their ceiling, like the limits of #278. The third is a server setting next to `max_concurrent_turns`.
- **Hard caps.** All three have hard caps in code.
- **No slot is held while waiting.** A child that waits on its own delegate calls releases its `max_concurrent_children` slot for the wait, and takes a slot again before its next model step, inside its tool-call timeout. While it waits it holds neither a slot nor its step's shared session. Only running children hold slots, so nested fan-out cannot fill the semaphore with children that wait for slots. This is D4's rule for admission slots, one level down.

### D4 — Admission

- **No new turn slot.** Child turns run inside the parent's admission slot and take no `TurnAdmissionLimiter` slot. Otherwise ten parents waiting on children would hold all ten slots and deadlock.
- **What bounds them instead.** The process-wide child semaphore of D3.
- **Pool sizing.** The pool validator becomes `pool_size + max_overflow >= max_concurrent_turns + max_concurrent_children + 2`, because each running child may hold a session while its parent's step holds one. A child that waits on its own children holds no session (D3), so the count holds at every depth.
- **Server only.** Library use has no limiter and no validator. There, only the D3 caps apply.

### D5 — Budget

- **Reserve before fan-out.** When the root turn's subject has caps (ADR-011 §5), the fan-out reserves an estimate per child.
  - **The estimate.** A deployment-configured `child_reservation_usd`, or a token estimate, per child.
  - **The ceiling.** Reservations are capped by the remaining per-user budget.
- **Partial admission.** Only as many children run as the remaining budget covers. The rest return `refused/budget_reserved`.
- **Settle at child end.** Each child's actual usage replaces its reservation when it ends, success or failure, and timed-out turns keep their lower bound.
- **Settlement survives cancellation.** The settle write is shielded from cancellation, so a child cancelled by the turn timeout (D2) still settles.
- **Reservations expire.** Each reservation carries an expiry: the root turn's `total_execution_timeout_s` plus a margin. A reservation still open past its expiry, left by a crash, a failed settle or a lost session, counts as usage at its estimate in the period it was made. It ages out with the cap's daily or monthly period instead of lowering the user's budget for good.
- **What the ledger gains.** `reserve` and `settle` operations, and the cap check counts open reservations.
- **Why.** This closes the overshoot that a ledger written only at turn end leaves open.
- **Which caps.** They follow ADR-006 D6's decision. Under its recommendation, the root's caps cover the whole tree.

### D6 — Aggregation

- **Results are data.** Each child's result returns as its own untrusted-data block (ADR-006 D4), and the orchestrator model aggregates them in its next step.
- **Partial results are allowed.** Each child reports `ok` or `failed` with its reason. The orchestrator's prompt rules (D9) require it to say which parts failed rather than paper over them, which the existing tool-error recovery capability already tests for single tools.
- **No platform merging.** The platform never merges child outputs itself; merging is the model's task.

### D7 — Observability

- **The swarm id.** `swarm_id` is the id of one parent step's delegation group. Every child of the step carries it next to its `delegation_id` in usage, audit and turn logs.
- **Metrics.** Bounded labels only, with `child` taken from the build-time edge set:
  - a histogram of children per step;
  - a counter of child outcomes by reason;
  - a gauge of child-semaphore waiters;
  - the time children spend waiting for a slot.

### D8 — First use case

> **Owner decision (open):** which use case is the reference scenario. The use case sets the orchestrator's prompt rules and the live scenario, so it should be chosen before implementation starts.
>
> - **Parallel report generation over `data-agent`.** The orchestrator splits a multi-part business question into independent report queries, runs them in parallel and combines the answers. It runs on today's reference backends, and its result is checkable against fixed data.
> - **Multi-source research.** Several children each research one source, then the orchestrator compares. It needs a web-fetch tool, which ADR-013 D5 defers, so it cannot be the first.
> - **Parallel file review.** Children each review files of a workspace and report findings. It needs ADR-013 and, for untrusted callers, ADR-012.
>
> **Recommendation:** parallel report generation over `data-agent`. It needs nothing that is not already built or planned before Wave 5, and it is deterministic to grade.

### D9 — Model guidance

- **A generic model needs explicit rules.** The orchestrator's prompt states them:
  - fan out only for independent subtasks;
  - never exceed the caps;
  - give each child a self-contained task;
  - aggregate only what children returned;
  - name every failed part.
- **Where the rules live.** In the reference orchestrator's `role.md`, so an adopter copies them with the agent. The base contract does not change.
- **Out of scope.** Training-dependent orchestration of large swarms.

## Consequences

- Fan-out is bounded three ways, admitted without deadlock and paid for before it runs.
- `ToolSpec` gains one flag. Every existing tool keeps today's sequential behavior.
- Pool sizing must grow with `max_concurrent_children`, and boot fails if it does not.
- The ledger gains reservations, which per-user budgets can also use for long single turns later.
- A badly fanning model gets refusals it can read, not silent drops.

## Alternatives considered

- **Peer-to-peer children, or a shared blackboard.** Rejected for v1. Every child-to-child channel is a new path for injected instructions, and a star keeps the orchestrator as the one aggregation point.
- **Child turns taking server admission slots.** Rejected: parents holding slots while waiting on children deadlock once all slots are taken.
- **A dedicated `swarm(tasks=[...])` tool.** Rejected: it duplicates ADR-006's per-child tools and grants, and hides which children run.
- **Checking budgets only at child end.** Rejected: N children each see the same remaining budget and overshoot it together.
- **Running every tool call of a step concurrently.** Rejected: the per-step `AsyncSession` must not be shared concurrently. Only connectors that do not use it can run in parallel.

## Delivery

| Phase | Scope | Proves |
|---|---|---|
| 1 | `concurrency_safe`, the split tool step, D3's caps and refusals, ordered results, cancellation | Offline tests with scripted children that sleep and fail, where the siblings of a failing child still complete; mechanism-suite cases per cap |
| 2 | Admission inside the parent's slot, the child semaphore, the pool validator, budget reservation and settlement | Concurrency tests, including nested fan-out with the child semaphore full, which completes without a timeout; ledger integration tests on Postgres, where a cancelled child settles and an orphaned reservation expires into its own period; `tests/test_live_load_phase3.py` |
| 3 | `swarm_id`, metrics, the reference use case (D8), the orchestrator's prompt rules, docs EN + ES | The live composition scenario of the chosen use case |

The work items are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).
