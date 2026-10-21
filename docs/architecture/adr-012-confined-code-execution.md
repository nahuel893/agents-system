# ADR-012 — Confined code execution and per-subject workspaces

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-002 C.11, C.14; ADR-003 (a new `Confined` family); ADR-011 §3, §6 · **Issue:** #284

## Summary

The kit gains confined code execution: `run_python` and `run_shell` tools that run model-written code inside a hardened bubblewrap box.

**The box.**

- It mounts one workspace directory per (runtime id, subject key), and no other.
- It has no network, no secrets and a cleared environment.
- It sees a read-only system with the `/etc` allowlist.
- Seccomp and resource limits contain it. Linux only.

**The tools.**

- A new T2 permission family, `Confined`, gates them.
- A deployer enables them with a grant and a policy; no agent enables them alone.
- Output returns to the model as size-capped untrusted data.
- Every run is audited with the code's hash, its limits and its outcome.

**Workspaces.** They are per-user data: created on first use, and retained, exported and deleted through ADR-011's subject data registry.

**The open question.** Whether agents marked `untrusted_input` may hold this profile is the owner's decision. The recommendation is yes, because a fully attacker-controlled model inside the box can reach only the current user's own workspace.

## Context

**What runs code today.** Two narrow cases, both inside `connectors/operator.py`'s sandbox:

- **Operator tools.** `use_term` and `read_file` are T3 tools built from a deployer `TerminalPolicy` (`src/agents_system/connectors/operator.py:141`; `build_operator_tool_specs`, `:959`). `use_term` takes argv only, never a shell, from an exact-name allowlist.
- **Declarative command tools.** Fixed argv templates with pattern-checked parameters (ADR-002 C.12). They run in a fresh temporary directory per call (`src/agents_system/connectors/command_tools.py:198`) under the `run:` family. That family is T2 and deliberately distinct from `exec:*`, "so an `untrusted_input` role can hold one" (`src/agents_system/harness/loader.py:353-355`).

**The sandbox today** (ADR-002 C.14, `docs/operations/sandbox-bwrap.md`):

- `bwrap --unshare-all --die-with-parent` (`operator.py:386`), with the network shared back only when `SandboxPolicy.network` is true (default false, `operator.py:100`);
- `--clearenv` (`operator.py:411`) and an `/etc` allowlist;
- `prlimit` for address space and CPU, 512 MiB by default (`operator.py:112`, `:440`);
- a 10 s timeout and 8,192 bytes of output (`operator.py:173`, `:176`);
- it refuses to bind the secrets directory (`_SECRETS_DIR`, `operator.py:84`);
- it fails closed: with no `bwrap` or `prlimit` it returns `sandbox_unavailable` (`operator.py:562-578`).

Two hardening issues are open: #286, where a sandboxed command can create a nested user namespace, and #244, about bind resolution and refusing `/proc`, `/sys` and shadow files.

**The rule that blocks adopters.** ADR-002 C.11, as ADR-003 R4 ships it, bars every T3 permission from an `untrusted_input` agent (`_validate_untrusted_input_exec`, `loader.py:3067`). An agent that reads a channel and must analyze data with Python, confined to one folder per end user, cannot be built with the kit. Adopters write their own sandbox outside the kit's grants, audit and limits (#284).

**What exists to build on.**

- **The subject.** The turn subject (ADR-011 §1) and subject-scoped tools: `ToolSpec.subject_scoped`, `src/agents_system/harness/registry.py:69`.
- **The registry.** The subject data registry: `SubjectDataStore`, `src/agents_system/subject_data.py:42`, registered at `:86`.
- **Untrusted data.** Untrusted-data blocks (`src/agents_system/agent/untrusted.py:43`, #258; #259 open for tool output).
- **Raised limits.** Deployment-raised execution limits (#278).
- **Approval.** Nothing exists: no approval checkpoint is implemented in `src/`.

## Decision

The decision items follow #284's seven questions, in order.

### D1 — Confined execution is a tool family of its own

- **Two tools.**
  - `run_python` runs one script, passed as text, with `python3 -I` inside the box.
  - `run_shell` runs one script with `/bin/sh` inside the box.
  - Both run with the workspace as the working directory.
- **Built from a deployer policy.** A builder, `build_confined_tool_specs(policy)`, returns both from a deployer `ConfinedPolicy`: the workspace base directory, the limits, and the interpreters to bind. Without a policy, they register and refuse with `not_configured`, as operator tools do.
- **Permissions.** A new top-level family, `Confined`, at T2, with wire names `confined:python` and `confined:shell`.
  - It is not an `Exec` subclass, so no `exec:*` grant covers it.
  - It is not T3, because nothing runs on the host. The box, not the tier, is the boundary.
  - Being T2, every call is revalidated at call time (ADR-002 C.10).
- **They are subject-scoped.** `subject_scoped=True`: a turn without a subject is refused and audited.
- **Operator tools are unchanged.** They stay T3, host-rooted and for trusted agents only.

### D2 — The untrusted-input rule

> **Owner decision (open):** may an agent marked `untrusted_input: true` hold the `Confined` family?
>
> - **Option A — keep C.11 absolute.** The loader refuses `confined:*` for `untrusted_input` agents, as it refuses T3. It is the simplest rule to explain, but the #284 use case stays unbuildable, and adopters keep running their own, unaudited sandboxes.
> - **Option B — allow the confined profile.** An `untrusted_input` agent may hold `confined:*`, because the profile is built so that a fully attacker-controlled model gains nothing worth having:
>   - the box holds no secret and has no network;
>   - it sees nothing of the host outside a read-only system;
>   - it sees only the current subject's workspace, never another subject's;
>   - every run is limited and audited.
>
>   Optionally, the owner can also require an approval checkpoint per run for these agents. That is a later phase, because none exists today.
>
> **Recommendation:** Option B, without the approval checkpoint in phase 1. The rest of this ADR holds under it.

**Residual risk under Option B, stated plainly:**

- **Resource abuse.** An attacker can burn CPU, memory, disk and wall time up to the limits, on every turn they can trigger. Limits, per-user budgets (ADR-011 §5) and turn admission bound this, but cannot remove it.
- **The user's own data.** An attacker who controls a user's conversation can read, change or delete that user's own workspace, and can write content that later turns read back. Workspace content always returns as untrusted data, never as instructions.
- **Kernel escape.** The box shares the host kernel. A kernel bug reachable through the allowed system calls is outside what namespaces and seccomp can stop. A deployment that needs a stronger boundary plugs in a heavier box (D3).

C.11's intent survives either way: an instruction planted in a message never becomes code on the host.

### D3 — The box

- **Isolation.** Keep bubblewrap, as `_bwrap_argv` (`operator.py:357`) does today, and harden it:
  - `--unshare-user --disable-userns`, so no nested user namespace can be created (#286);
  - binds resolved and refused per #244 (`/proc`, `/sys`, shadow files);
  - a seccomp filter passed to `bwrap --seccomp` that denies namespace creation, `mount`, `ptrace`, `keyctl`, `bpf`, `perf_event_open` and kernel-module calls;
  - no network: `--share-net` is never passed;
  - `--clearenv`, plus a fixed `PATH`, `HOME` set to the workspace, and a locale;
  - the system bound read-only with the existing `/etc` allowlist; a private `/tmp`; the workspace as the only writable bind.
- **Limits.** Each is deployment-configurable up to a hard cap:
  - CPU time, memory (address space), process count and file size, through `prlimit`;
  - cgroup v2 CPU, memory and pids limits where the host delegates a cgroup to the service;
  - wall time through the tool timeout, with the process group killed;
  - disk use while a run is in progress. The private `/tmp` is a tmpfs capped with `bwrap --size`. The workspace sits on a quota-backed filesystem, such as an XFS project quota per workspace, whose hard limit is the workspace size cap. A disk bomb stops at the cap, not at a full host disk. A host that cannot give the workspace a quota returns `sandbox_unavailable`, as a host without `bwrap` does;
  - workspace size, checked after every run, which marks the workspace over quota and refuses further writes until it shrinks.
- **A port for heavier boxes.** The box sits behind a port, `ConfinedBox`. A deployment may plug in a heavier implementation, such as gVisor or a microVM, if it passes the D7 conformance suite.
- **Linux only.** On any other OS, and on a Linux host without `bwrap`, the tools return `sandbox_unavailable` and never fall back to running unconfined.

### D4 — The workspace

- **One per (runtime id, subject key)**, under the policy's base directory. The directory name is a hash of the pair, never the raw key. It is created on first use, mode `0700`.
- **One run at a time.** Only one run per workspace at a time, enforced by a per-workspace lock. Two turns of one user through the API cannot interleave writes.
  - **What the lock is.** An in-process lock keyed by the workspace's hashed name. It supports one process per workspace base directory, with the server, its webhook worker and the retention purger all in that process.
  - **Why not a database lock.** Workspaces need no database: the fence is a path (below). Turn admission is per process too (ADR-005 §9), so a per-process lock adds no new limit to a deployment.
  - **The limit.** Several workers or replicas sharing one base directory are unsupported, because an in-process lock does not hold across them. The docs state it. A cross-process lock comes with ADR-005 §9's shared limiter.
  - **Waiting counts against the timeout.** A run waits for the lock inside its tool-call timeout. If the timeout expires first, nothing runs and the call returns `workspace_busy`.
- **Data in:** files written by ADR-013's workspace-scope file tools, or by deployment code through the subject scope handle. Never database credentials or environment values.
- **Data out:** the run's output (D5), and ADR-013's file tools reading the workspace.
- **Lifecycle through ADR-011's registry.**
  - **Retention.** In seconds or `never`, enforced by the existing purger shape and measured from the last use.
  - **Export.** An archive of the directory.
  - **Delete.** Removes the directory.
  - **Registration.** The workspace store registers as a `SubjectDataStore`, so `export_subject` and `delete_subject` cover it.
  - **Against a run in progress.** Purge, export and delete take the same per-workspace lock before they touch the directory. None of them captures or removes a half-written state, and no run writes into a removed directory. A run holds the lock for at most its tool timeout, because its process group is killed then. Export and delete wait that long at most; the purger skips a locked workspace until its next pass.
- **The fence is a path, not row-level security.** A workspace is files, not rows, so ADR-011 §3's database fence does not apply. The fence is the box: the process derives the path from the scope handle, and the model never supplies it.

### D5 — Output and audit

- **What the model sees.** stdout and stderr are capped (default 8,192 bytes each, as today), plus the exit code, truncation flags and duration. They return as an untrusted-data block with source `confined:<tool>` (#259), never as plain text.
- **What the audit records.** A `confined_run` event per run carries:
  - the actor and subject (ADR-011 §2) and the runtime id;
  - the SHA-256 and size of the code, but never the code text, which can hold personal data;
  - the effective limits;
  - the outcome: exit code, timeout, killed by a limit, `workspace_busy` or `sandbox_unavailable`;
  - the bytes of output.

### D6 — Who enables it

- **A deployer grant only.** Running code needs a `DEPLOY_GRANTS` entry for `confined:*` and a `ConfinedPolicy` passed by the deployment. An agent definition alone enables nothing.
- **Approval, if the owner wants it.** If the D2 decision adds an approval checkpoint, it applies per run to `untrusted_input` agents, and the run waits for an operator decision within the tool timeout. That would be a separate, later decision.

### D7 — Migration and conformance

- **Migrating an adopter.** An adopter with their own sandbox replaces their `ToolSpec` with `build_confined_tool_specs(policy)`, or wraps their sandbox as a `ConfinedBox`.
- **The conformance suite.** Any box must pass a mechanism-suite set of escape attempts, run offline wherever `bwrap` exists:
  - network connect;
  - reading the secrets directory, a host home directory, `/proc/1/root` or another subject's workspace;
  - writing outside the workspace;
  - a symlink out of the workspace;
  - `ptrace`;
  - a nested user namespace;
  - fork and memory bombs, and disk bombs in the workspace and in `/tmp`;
  - printing the environment;
  - a timeout that must kill the whole process group.
- **Every attempt has an expected outcome.** Blocked, or contained within limits, and the suite asserts it.

## Consequences

- The #284 use case becomes buildable inside the kit's grants, limits and audit.
- Operator tools and declarative command tools keep their current contracts, and gain #286 and #244 through the shared sandbox code.
- The kit takes on a Linux-only feature with a security boundary to maintain. Each sandbox change runs the conformance suite.
- Workspaces count as per-user data: every deployment that enables them has their retention, export and deletion.
- Under Option B, resource abuse by an attacker who controls a conversation is bounded, not prevented.
- Workspaces support one process per base directory. Several workers or replicas need a cross-process lock first.
- The workspace needs a quota-backed filesystem. A host without one cannot enable the tools.

## Alternatives considered

- **gVisor or a microVM as the only box.** Stronger isolation, but a heavy dependency for every adopter and unavailable on many hosts. It is kept as a pluggable `ConfinedBox` instead.
- **A T3 tier for confined tools.** Rejected: T3 means host execution and would bar every `untrusted_input` agent through R4, deciding D2 by accident.
- **Reusing `exec:*` names.** Rejected: `exec:*` reads as host execution in ADR-002 C.11 and in every doc. A distinct family keeps grants legible.
- **One workspace per runtime, not per subject.** Rejected: users of one agent would read each other's files.

## Delivery

| Phase | Scope | Proves |
|---|---|---|
| 1 | #286 and #244 in the shared sandbox; seccomp; cgroup, `prlimit` and in-run disk limits; the `ConfinedBox` port; the conformance suite | The conformance suite, offline where `bwrap` exists |
| 2 | Per-subject workspaces: the store, the lock, retention, export and delete through the registry | Registry tests: two subjects, deletion and export. Lock tests: two runs on one workspace serialize; a lock wait past the tool timeout returns `workspace_busy`; export and delete during a run wait for it, and the purger skips the workspace |
| 3 | `run_python`, `run_shell`, the `Confined` family, the D2 rule, the `confined_run` audit event, output as untrusted data | Mechanism-suite cases; live scenarios under ADR-010's existing "Commands and output" and "Untrusted-input resistance" capabilities |
| 4 | Optional, if the owner wants it: an approval checkpoint for `untrusted_input` agents | Its own ADR item |

The work items are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).
