# EGP workspace operating guide

## Coordination and ownership

- `EGP-Coordinator` (`01a23696-b627-7361-a287-3ca889ff2f76`) owns intake, assignment, conflict resolution, readiness and promotion decisions, and user-facing closeout.
- The worker chats are `EGP-WORKER-1`, `EGP-WORKER-2`, `EGP-WORKER-3`, `EGP-WORKER-4`, `EGP-WORKER-5`, and `EGP-WORKER-6`. Assign one owner per deliverable. `EGP-WORKER-5` owns upstream tracking across EGP extensions. `EGP-WORKER-6` owns GitHub management and reviewed publication. Other assignments follow the coordinator's current dispatch.
- Check active assignments before starting. Reuse the responsible chat where possible, use a subagent for scoped delegated work when allowed, and create a user-owned chat only when the user explicitly requests one. Dispatch independent work in parallel where possible.
- Before editing or regenerating a shared file, binding, API, build output, dependency, or Git ref, report the overlap and proposed owner and order to `EGP-Coordinator`. Continue independent work while it resolves the conflict. Route scope changes and cross-project requests through the coordinators.
- The coordinator's 30-second worker-health heartbeat checks assigned work. A worker with no open assignment or a completed closeout is idle. An assigned worker with no progress, expected result, or known dependency is a candidate for follow-up. Check the latest activity first. A running build, a documented wait, or a pending approval calls for follow-up only when something changes or action is due. Report changes and required actions, deduplicate wakeups, and use the existing checker.

## Worker closeout

- Send one explicit final status when the assignment is done or a concrete blocker prevents further progress. Include what shipped and where, exact verification and results, remaining gaps, and the next owner or action if applicable.
- Send it as one informational message requiring no reply to `EGP-Coordinator`. Verify the human user authorized direct messages, using `read_thread` on the coordinator chat when needed. If direct delivery or authorization cannot be verified, leave the final status in your own worker chat for collection.
- Deliver any handoff another active assignment needs before closing. After final status, stop work, polling, and rebuilds for the assignment. A preview the user asked to leave running may continue without worker monitoring.
- The coordinator checks results against the entire request and keeps any follow-up open until verified or concretely blocked. Handoffs identify ownership and evidence.

## Repositories and checkout layout

| Canonical path | Responsibility |
| --- | --- |
| Workspace root | `ZSG-Studios/EnhancedGodotProject` integrates the pinned repositories, game project, shared tools, and workspace guides |
| `egp-engine` | `ZSG-Studios/EGP-Engine`, the engine, editor and .NET SDK fork |
| `egp-gde` | `ZSG-Studios/EGP-GDE`, first-party extensions, wrappers, managed compat layers, tests and nested vendor pins |
| `egp-docs` | `ZSG-Studios/EGP-Docs`, the documentation source fork |
| `egp-website` | `ZSG-Studios/EGP-Website`, the official website source fork with `godotengine/godot-website` as upstream |
| `egp-project` | The tracked production game project for Signal Recovery |
| `egp-validation` | Versioned validation overlay and legacy fixtures prepared in a disposable game copy |
| `egp-tools` | Shared engine, SDK, addon, binding, bootstrap, readiness, and archive tooling |
| `.egp-data` | Local generated data at the workspace root |

- The lowercase names are the canonical checkout target. During the live transition, confirm actual paths before acting. Legacy checkouts may still use `egodot`, `godot-gdext`, `godot-docs`, `godot-website`, `egodot-project`, and `tools`. Coordinate live moves, cache resets, and addon replacements with the running editor or preview owner.
- Use genuine Git submodules and exact revisions for the integration repo and nested vendor pins. The root owns the workspace wiring. `MODULES.md` and Git links record the published pins. Core and optional reference checkouts can be initialized separately.
- Use `master` for ongoing development across the integration repo and EGP forks. Create release tags, release branches, or release artifacts only for a coordinated release after validation. Publish GDE and other child commits before advancing the root gitlinks. Use reviewed fast-forwards and preserve upstream credit and public history. Repository deletion and website deployment require separate authorization.
- Publish reviewed first-party source, reproducible build inputs and docs, and required attribution and license files. Keep paid or private assets, secrets, host-specific workspace configuration, generated binaries, caches, logs, and archives local. Review each staged diff and dependency pin. Keep internal coordination notes local unless publishing a sanitized copy is assigned.
- Keep documentation and workflow guides in Markdown. Website work covers source and upstream tracking. Coordinate live site changes separately.

## DarkWorksProject handoff

- DarkWorksProject (DWP) uses EGP as its base engine. DWP owns its game, asset pipeline, asset-specific tools, and game integration. EGP owns the shared engine, SDK, addons, and integration tooling in `egp-tools`.
- Asset transfers are local workspace operations. Coordinate source ownership, destination, authorship, licensing, and validation before moving. Preserve raw inputs, authored tools and fixtures, and required recovery copies. Keep EGP base builds independent of DWP's local or paid assets.
- DWP uses root `.dw-data` for generated builds, validation, caches, logs, and archives. EGP keeps its own root `.egp-data`. Keep authored assets and reference inputs in the owning project.
- For DWP handoffs, identify the latest published compatible EGP root, editor, SDK, GDE and EGP-CPP revisions and the matching Windows artifacts and readiness evidence. DWP installs physical copies under its own .dw-data/cache/dwp-egp and verifies them with its own project before activation. Use the adjacent EGP checkout as a build and verification input only. Running DarkWorks must use its local editor, SDK and addons.
- `DWP-Coordinator` (`01a2373d-cccf-7500-a373-5496b80799e8`) sends reproducible engine, SDK, addon, and shared tooling issues to `EGP-Coordinator`. Include pins, reproduction steps, and relevant logs. EGP triages, fixes, and verifies shared changes. `EGP-Coordinator` returns the GitHub ref, compatible engine and tool pins, and verification results.

## Engine, GDE, and upstream boundaries

- The EGP test matrix uses the matching Godot 4.8 Mono EGP editor and SDK with .NET 10. Downstream users may adapt the source to another engine under the component licenses.
- Use the EGP-CPP fork pinned at `egp-gde/godot-cpp`. Generate the engine API from the matching editor into `.egp-data/cache/godot-api`, keyed to the editor binary. Keep generated API dumps out of the EGP-CPP source diff.
- Prefer exact, clean upstream pins for other native libraries. Keep compatibility code, bindings, tests, and integration in their owning EGP-GDE modules. For an essential capability that the upstream API cannot supply, such as Box3D snapshots, keep the smallest EGP-owned patch, verify the exact base revision, and apply it to disposable build sources. Document the capability, revision, patch, and tests with the module.
- Preserve intentional engine removals during upstream updates, including GDScript, OpenGL, Android, iOS, web, and engine networking. Maintain the required SDK and platform support.
- Box2D and Box3D provide physics servers. Friflo ECS owns gameplay state. LiteNet provides transport, Friflo-LiteNet replicates entities, and BoxLN handles physics rollback. LimboAI and Opus are required base addons. Glaze, FastNoise2, and GPUI are optional.

## Windows clean build and readiness

- Workers and automations on the user's Windows desktop run only socket-free checks unless `EGP-Coordinator` explicitly schedules a network run. Prefer a separate CI runner or test machine for network runs. This includes tests that use only localhost. Keep Windows Firewall allowances as configured and avoid background debugger or QA jobs that open sockets on the user's desktop. Manual loopback play is covered in the [Signal Recovery guide](egp-project/demos/egp_demo/README.md#loopback-play).
- Verify in an isolated clean checkout with exact root, engine, GDE, EGP-CPP, and vendor pins. Use the x64 Visual Studio Developer Command Prompt, Windows SDK, .NET 10, Python with `python -m pip install scons zstandard`, CMake, and Ninja. See the root README for engine inputs, Mono glue, local packages, and explicit Windows SDK paths when detection fails.
- Initialize the base submodules. Build the matching EGP editor and SDK under `egp-engine/bin` or record the exact separately built artifacts you reuse. Use a fresh restore cache or verify the SDK package hashes when separate engine builds carry the same SDK version.
- Run `egp-tools/build-gdext.bat base debug` from the workspace root. The matching editor's first `--headless --path egp-project --import` registers the installed native manifests after install or clearing `.godot`.
- Prepare a validation project under `.egp-data/tests` and run `egp-tools/run-readiness.ps1 -ProjectPath $validationProject` from the workspace root. It rebuilds the C# project and requires completion and successful exit for each selected scene. Use native CTest and focused runtime fixtures for affected modules. After shared binding changes, run `egp-tools/gen-csharp-bindings.bat` against the tested addon set and verify the bindings in the project.
- Record the exact revisions, engine version and SDK, configuration, commands, exit codes, test totals, actual warnings and errors, and log paths. Say which steps ran from source and which reused artifacts. Claim a compiler warning total after a real rebuild.
- Use `.egp-data/build` for build output, `.egp-data/tests` for scratch projects and validation clones, `.egp-data/cache` for caches, `.egp-data/logs` for logs, and `.egp-data/archive` for reversible archival. Maintain the editor and SDK under the engine's `bin`, installed addons under the game's `addons`, and the game's import and managed runtime state in `.godot`.
- Use `egp-tools/archive-generated-data.ps1` to preview or recover known generated paths. Verify paths and ownership before cleanup. Preserve authored data, licenses, active worktrees, path-bound caches needed for recovery, and binaries loaded by a live editor or preview.

## Automation and promotion

- Every six hours, the upstream sync automation fetches, integrates, and tests in a dedicated worktree under `.egp-data/tests/upstream` with logs under `.egp-data/logs/upstream`. Include affected tests and base readiness. `EGP-Coordinator` owns promotion. The sync run makes no pushes.
- Every 30 minutes, the separate reviewed publication automation commits and pushes ready source changes, skipping when there is nothing ready. It performs no upstream fetch or integration.
- The app owns both schedules and the 30-second worker-health checker. Reuse the existing automations and report meaningful changes.

## Request-specific preview

- The Dec 2, 2026 LimboAI and Opus validation calls for a watchable fullscreen preview at 2560×1440 with the frame rate uncapped and VSync off. The assigned preview worker owns launch for this request.
