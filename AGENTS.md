# Agent and contributor guide for EnhancedGodotProject

EnhancedGodotProject (EGP) is a Godot 4.8 Mono fork for .NET 11. It supports Windows x64 and Linux x86_64 with Vulkan and the Forward+ renderer only. NRI and all other graphical backends are removed. This file gives the technical rules for anyone, human or AI agent, changing the source. Start with [README.md](README.md) for the build commands and [CONTRIBUTING.md](CONTRIBUTING.md) for how to submit a change.

Use one shared Vulkan RenderingDevice/core for all platforms. Platform adapters own surface extensions and native window lifecycle only; do not duplicate devices, rendering, shaders or resource logic by platform. Forward+ is the sole graphical renderer; retire Mobile and all fallbacks to it. Only Linux and Windows are supported; macOS and its KosmicKrisp tooling are removed.

Slang integration will compile to SPIR-V after the new Vulkan baseline passes its actual Linux/Windows gates. Macro/config/source checks do not establish graphics runtime acceptance.

## Team coordination

EGP · MAIN is the coordinator. Keep MAIN available for the user. MAIN owns scope, active goals, routing, assignment records, blocker resolution, evidence review and acceptance. MAIN may update coordination rules and the live queue. Read the local team guide at `.egp-data/Gantril/AGENTS.md`, the roster at `.egp-data/Gantril/docs/team/Sessions.md` and the live queue at `.egp-data/Gantril/docs/team/Queue.md` when present. Archived plans and assignments grant no authority.

### Execution boundary

- Use one chat by default. Only delegate when requested for the current task. If a new request needs execution and delegation is not authorized, clarify routing before proceeding. Once authorized, keep the same division of work through diagnosis, implementation, testing, corrections and verification for that task.
- MAIN must not run builds, tests, benchmarks, container commands, long-running shell jobs, product edits, patches or integration commits. This includes smoke checks, reruns and final acceptance tests. Only the user's explicit instruction for MAIN to execute a specific step overrides this boundary. MAIN can read short worker handoffs, inspect targeted diffs and receipts, and verify project and revision identity.
- Assign execution, integration and final verification to existing EGP helpers. Apply the Daybreak rule below first. Use General for remaining routine work and record why Advanced is needed for other complex work. Keep EGP-WEB-DOCS work in EGP-W-D · MAIN. Never send engine tasks to the website team.
- **Daybreak only for safety and cybersecurity.** Before every assignment or retry, MAIN checks what the task actually does, including code, scripts, dependencies, reviews, tests and operations. Assign any security-sensitive or uncertain part explicitly to EGP · Daybreak 1 or EGP · Daybreak 2. Record the risk and owner in the queue. General and Advanced must never take that work, even when Daybreak is busy.
- This includes security fixes, authentication, secrets, permissions, firewall rules, remote execution and code that validates untrusted network data or controls access. Split out clearly independent routine work. Keep the whole task with Daybreak if the sensitive part cannot be isolated. If neither Daybreak chat is available, keep it queued.
- If a risk or safety flag appears mid-task, stop the affected work immediately and record a short, redacted blocker for MAIN. Never retry a denied action in another chat or rephrase it to bypass a safeguard. Only Daybreak may assess permitted next steps. All safety restrictions, task-specific delegation, messaging and approval requirements still apply.
- Verify the live project, thread ID, role and actual Git root before work. Override stale working directories explicitly. Do not recreate an obsolete checkout. Give each worker a goal, permitted files or output, exact inputs, acceptance check and stop condition. One writer per file, artifact or environment. Serialize heavy jobs. Assign an existing run by identity when handing over. Never launch a duplicate.
- Record ownership before dispatch and confirm pickup in the worker chat. Update the live queue when revisions, owners, status, failures or blockers change. Keep an explicitly requested goal current. When the user asks MAIN to continue driving helpers, route each remaining in-scope fix or retest to a named helper as soon as its prerequisites clear. No unrelated queue refill, schedules or monitoring.
- Workers report revisions, commands, exit status, artifact hashes, counts, diagnostics and remaining gaps. MAIN checks evidence against the assigned inputs. Return failures to a worker with the observed error. Do not take over execution if a worker stalls. Reassign or tell the user what is blocked. No pass from stale, partial, interrupted or mismatched evidence.

### Active engine rewrite

The user authorized MAIN and EGP · Warden to coordinate the existing EGP helpers continuously for the whole approved Plan, including worker assignments, checks and actionable idle nudges. Use the current [master plan](Plan/EGP-Master-Plan.md), [integration order](Plan/EGP-Technical-Specification.md#8--integration-order-and-release-evidence), [source audit](Plan/EGP-Embedded-Source-Audit.md), [shader plan](Plan/EGP-Shader-Packs.md) and [coverage register](Plan/EGP-Roadmap-Coverage.md). Apply subsequent user decisions. Technical proposals and historical claims are not execution evidence. Treat the product description above as the comparison build. Keep the baseline branch fixed in the root and all children. Use local main for assigned work. Do not publish, merge, alter external services or replace a running editor or its loaded artifacts under this authorization.

- MAIN owns the goal, scope, assignment queue and acceptance. Keep the approved swarm supplied with distinct useful work in parallel, including independent verification and next-stage preparation while a prerequisite runs. Use the existing General, Advanced and Daybreak chats. Preserve the Daybreak restrictions. Verify real pickup by thread ID, revision and latest turn. Only one writer per file, environment or artifact. Only one heavy workload at a time. Reserve the exact platform, input commit, isolated output and verification before launch.
- During active execution EGP · Warden checks MAIN and every rostered engine helper about once per minute through live Codex status, records the actual check time, interval, owner and exception in the private team record, and nudges a genuinely idle owner of an unfinished ready assignment or idle MAIN for dispatch. Recheck before sending. Deduplicate by assignment and observed state. Never interrupt active work, resend a denial, fill a blocked slot with duplicate work or wake a completed job without new scope. No scheduled automation. Obey user pauses and stop requests. Routine handoffs stay in the worker thread and shared records.
- On completion, failure, change of inputs or blocker, MAIN reads the worker result, records the new state, invalidates affected evidence and dispatches the highest-priority independent next action. If waiting, name the missing prerequisite and the owner. Do not leave ready work idle. Authorization is specific to the active EGP rewrite. No messaging of web chats or external recipients.
- Start with N0/R0 reconciliation and S0 inventory. The native 0A World must run independently of the managed host, GDE and rendering. Validate each replacement before retiring its prior consumer. Preserve current editor behavior and run old and new simulations separately. Do not use private host paths, credentials, caches, logs or lab evidence as source inputs for public commits.
- Record requirement ID, plan reference, owner, revision and dependency identity, target, reproducible command, expected and observed results, diagnostics, hashes and evidence path. Distinguish implemented, verified, failed, blocked and superseded. An independent reviewer checks the evidence. A missing run, a skipped case or a stale artifact cannot satisfy a gate. Never call the plan complete until all required functional, negative, performance, launch and 1.0 checks are proven and all required reviews are recorded. Report optional research separately. Long tests and outside actions keep their existing approval limits.

## Repository layout

The integration root records exact child commits. `egp-engine` owns the engine/editor/Mono SDK, `egp-gde` owns first-party addons and EGP-CPP integration, `egp-tools` owns shared build/validation/packaging helpers, `egp-project` owns its consumer, and `egp-validation` owns isolated fixtures. Documentation and website sources are separate child repositories. Read technical guides in the subtree you change.

## Build and generated data

Use the root `xmake.lua` entrypoint and explicit targets documented in README.md. First-party orchestration uses xmake. Retained third-party CMake/Ninja/native build files are vendor backends; required .NET `.csproj`, `.props`, `.targets` and package metadata remain product inputs. Preserve exact source/package pins; upgrades are separately reviewed changes.

Keep all generated builds, caches, API/glue, logs and scratch consumers under the owning project's `.egp-data`. Keep sources separate from outputs and use isolated platform/mode configuration directories. Never overwrite an artifact loaded by a running editor or another consumer. Keep the editor, SDK, API and addons you build against matched to one another; do not install into a live game by default.

## Development loop and tooling

Edit and commit source on the workstation only. Committed work reaches the build environments by Git; all building, testing and validation happens there, one environment per platform. Never edit inside a build environment and never carry files around Git.

When a fix or an upstream sync changes a build input (engine, addons, build driver, pins or child commits), stop every running build on both platforms and rebuild from the new commit; results of a stopped build count for nothing. Changes to test tooling or documents alone do not stop a build.

Read results through short, filtered views: stage markers, distinct error lines, receipt summaries, one line per gate. Do not read a whole build log, receipt folder or status file into an agent's context; if a view is missing, add one to the tooling instead of running a one-off command. Every build or test script has one entry point, writes one line per result and a short failure file, and marks a failed or interrupted stage explicitly. Maintainers' local helpers for this loop live under `.egp-data` and are not public source.

## Supported technical scope

Linux x86_64 and Windows x64 use Vulkan as the sole graphical backend. macOS is unsupported and its platform, build and packaging paths are removed. Native D3D12, native Metal, OpenGL and NRI rendering paths are excluded. Preserve intentional removal of GDScript, OpenGL, Android, iOS, web and core engine networking unless a separately reviewed feature change restores them. The dummy driver supports headless fixtures and servers.

Jolt Physics owns both 2D and 3D physics. Keep LiteNet transport and LiteEntitySystem replication separate from the engine. JoltLN connects Jolt spaces to network prediction, rollback and replay. Preserve Friflo ECS gameplay contracts. Retire Box2D, Box3D and BoxLN dependencies while preserving compatibility for existing project settings. Prefer exact upstream dependency pins and minimal first-party integration changes. EGP-CPP bindings use the API generated by the matching editor, not an unrelated prebuilt API.

## Verification and safe execution

Implement small changes and run their nearest decisive compile/consumer checks. Reuse unchanged compatible evidence; do not repeat clean builds or broad matrices without changed inputs, a failure or an unresolved required gate. Record exact source/configuration/dependency identity, commands, exit status and physical artifact hashes. Compile, headless, GPU and packaged results establish separate scopes; do not claim a runtime pass from exit0 with ERROR diagnostics.

Build Windows targets with the native Windows x64 toolchain and Linux targets on Linux; do not cross-build one through the other's filesystem. Physical GPU checks consume already built, hash-identified artifacts and should not open network sockets or take window focus. A build output has one writer at a time; do not replace files another running process has loaded.

GitHub Actions are disabled for this source publication. The one workflow intended to run is the upstream-sync workflow in EGP-Engine (see [UPSTREAM-SYNC.md](UPSTREAM-SYNC.md)), and only after a maintainer enables Actions for that repository. Do not enable or dispatch workflows yourself, and do not deploy the website as a side effect of a build or source push. Local xmake validation, as described in [README.md](README.md#build-and-validation-pipeline), remains the verification path.

## Source review and attribution

AI tools may write code and open pull requests under [AI-POLICY.md](AI-POLICY.md). Every AI-assisted commit must be a useful fix or feature with no churn, must disclose the assistance (for example a `Co-Authored-By` trailer), and must be reviewed line by line by a human maintainer before merge. Upstream Godot syncs follow [UPSTREAM-SYNC.md](UPSTREAM-SYNC.md): commit sync within 24 hours, and releases 1–2 weeks behind Godot releases. Public contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

Preserve upstream authorship, copyright, licenses and required notices. Review exact child refs, additions/deletions, modes and line endings. Publish child commits before advancing integration gitlinks; never invent ancestry or substitute SHA256 artifact hashes for Git commit IDs. Missing source files require explicit disposition rather than automatic deletion.

Keep generated binaries/packages/caches/logs, credentials, SSH or private host configuration and paid/private assets out of public source. Optional dependency availability does not establish redistribution rights. Website deployment and live-project activation require their own explicit scope.

## Keep editors open
Reuse the matching running editor and hot reload changes, including major edits. Do not open duplicate editors or close them between checks, on handoff or for cleanup. Launch only when a live check is necessary, no matching session exists and the task permits it.
Use the project's CLI and supported live reload tools. Verify the affected behavior and diagnose stale state with targeted refresh or reconnection first.
Restart only on explicit request or when a specific verified blocker requires it and the task authorizes it. Explain the reason first. Protect unsaved work and other sessions.
