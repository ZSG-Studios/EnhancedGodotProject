# EGP · What carries forward from the older plans

Draft 11 · 26 December 2026 · Planning and source traceability

[Master plan](EGP-Master-Plan.md) · [Technical specification](EGP-Technical-Specification.md) · [Source audit](EGP-Embedded-Source-Audit.md) · [Shader plan](EGP-Shader-Packs.md)

## 1 · Findings and limits

The old chapter list left several behaviors unspecified. The most consequential gaps concerned the trust boundary for editor tools, replay touching live physics, permissions surviving delayed actions and the ability to restore a world after an interrupted change.

| Restored or clarified | Where to look | Decisive example |
|---|---|---|
| Creator experience | Technical §§2, 9 | An independent armor addon modifies damage using only the requested right. Each creator language gets the same allowed and denied cases. |
| Wasm execution | Master §§2, 20, technical §§2, 8 and source audit §8 | Reproduce the accepted EGP-Wasm v2 controls. Keep the LAB-05 seven-language measurements separate from the LAB-06 eight-language target and each EGP build. |
| Editor and Git | Master §§10, 17 and technical §10 | Create and share a native C++ inspector, approve a local copy in Project Settings, merge a nested prefab edit and run on a clean machine without the inspector. No execution on clone. |
| Fixed gameplay API | Technical §§1–2, 10 and source audit §5 | Compare the stock operation IDs, schemas, import permissions and runtime loads with and without a trusted authoring tool. Reject tool dependencies in distributed content. |
| Prediction and resync | Technical §6 | Reconcile a shot from a moving platform without stepping live physics. Join during a deletion. A player without a controller still receives current state. |
| Authority and recovery | Technical §§3, 5 | Revoke an actor’s rights while a timer waits. Restore a committed pickup after losing the reply. No stale access or double credit. |
| Listen-host succession | Master §11 and technical §§5–6 | Verify closure, planned handoff, automatic recovery and seamless migration. Use peer or self-hosted coordination, consent, scoped transfers and one active writer. Test a partition and stale host return. |
| Guest access and local overrides | Master §§5, 11 and technical §§4, 6 | Discover a guest-enabled server with a verified listing, suspend optional incompatible locals for that session and restore on leave. Reject mandatory conflicts. |
| Independent export | Master §§5, 16 and technical §4 | Run without the launcher or Steam, reuse an authorized compatible release, reject an unrelated app grant and protect private records. |
| Authoring and play | Technical §§3, 10–11 | Preserve references when a prefab changes. Keep pointer and controller focus on the correct panel. A visible cell cannot admit a player before it is simulation-ready. |
| Release and compatibility | Master §§6, 12, 17 and technical §12 | Qualify actual hardware minimums, verify package and project upgrades, clean exports and current guides. Old timing estimates do not become new thresholds. |
| First build and removal checks | Source audit §§2–3, 7, 10–11 and technical §8 | Reconcile the pins, registry and old staging paths. Trace all 45 validation entries to new evidence or explicit retirement. Prove a minimal World can restore without a database, renderer or installed SDK. |
| Portable sessions | Master §§4–5, technical §§4–6 and shader §§1–4 | Join a shared session with different Windows, Linux and private server files. Reject a shared collision mismatch. Keep client shaders accessible without disclosing server code. |
| Update and recovery | Master §§4–5 and technical §§4–5 | Interrupt activation on both sides of publication. Preserve acknowledged writes and prevent double activation. Test a followed server profile edited into an independent copy. |
| Physics load | Master §12 and source audit §10 | Maintain the active count through freeze and undo. Record the same yard on a separate graphical client and dedicated server. A retired demo workload cannot qualify the yard. |

**Decision order.** The latest EGP decisions and master plan govern. Keep a useful behavior even when its implementation was superseded. A carried-forward test describes work to do. Only the master launch checklist sets the release boundary. The old release schedule, vendor choices, code examples, team instructions and claims of test success do not transfer automatically.

**What remains unproven.** Reproduce the selected root and child revisions from [source audit §§2 and 11](EGP-Embedded-Source-Audit.md) in an integrated baseline with valid test inputs. Qualify the three priority guest toolchains and every additional advertised language, the native editor boundary, the UI conversion, listen-host continuity, the storage design, all retained shader producers and release packaging on the selected OS matrix. Measure the 128-builder server and both native 1440p client workloads independently. None of the following tables certifies runtime behavior.

**Source limits.** The review used the retired `01 - EGP Main Plan and Team Links.md` and `02 - Gantril Full Engine Roadmap v26.md`. The live Gantril plan named by the index was absent. The reviewed v26 had 8,487 lines and SHA-256 `38509B2B045A5C0F2A0C17E668CF9E7C0CA950D5129BF239DE0C1AA2921116BF`. The December 5 original was unavailable as a separate file. Section 3 covers the 48 items preserved in v26’s own table. Coverage is limited to the material available during the review. Recheck any newly recovered revision against this register.

**How to read the tables.** Numbers in the first column are source line numbers. Several related passages may share a row. Destination numbers are sections in the four linked documents. **Keep** preserves the behavior, **Adapt** retains it with a changed implementation or scope, **Replace** rejects an old approach, **Later** keeps an optional candidate and **Evidence** preserves a reference or investigation lead. No status means the engine has passed a test.

## 2 · Gantril v26 by section

This index assigns all 26 chapters and 188 subordinate headings once. The document title is excluded. Entries are grouped by the behavior they describe. The 40 decision rows and 32 old open questions get a second, separate check in §4.

### Chapters 1–6

| v26 lines | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 22, 28 | 1 · Product | Adapt | Master §§1, 2, 7 | Build the custom world inside EGP. Retain rendering and editor services. Games and addons use Wasmtime. Trusted native editor tools stay separate. |
| 73, 80 | 1 · Limits and exclusions | Adapt | Master §§12, 17 · Technical §12 | Publish measured limits. Distinguish 2D UI from a new 2D game stack. No legacy importer or native gameplay. |
| 89 | 2 · Usability | Adapt | Technical §§9, 11 · Master §12 | Bring back the ten tasks and addon panel, first use, editor latency, errors and guide checks. The builder yard remains the performance proof. |
| 133 | 3 · Hardware | Adapt | Master §§12, 17 · Technical §12 | Windows 11 and Linux x64. Set feature floors from evidence. Separate minimum hardware, headless and the target machine. |
| 174, 176 | 4 · Build internally | Keep | Master §§13, 19, 21 | Own world storage, identity, scheduling and replication. Track attribution for borrowed code. |
| 194, 211, 221 | 4 · Adopt or trial | Adapt | Master §19 · Audit §8 | The current selection and qualification register replaces historical vendor choices and trial durations. |
| 261, 263 | 5 · Scene model | Keep | Master §13 · Technical §3 | One ECS identity per gameplay node. Separate world data, hierarchy and cell membership. |
| 282, 284, 408, 514 | 5 · Handlers and systems | Adapt | Master §15 · Technical §§2, 9 | Typed handlers and batched queries. Check attach, move, push and disable as distinct actions. Recheck at commit. |
| 605, 611, 628 | 5 · Fields and changes | Keep | Master §13 · Technical §3 | Track stable field IDs, sparse membership and independent dirty cursors. One reader cannot consume another’s changes. |
| 647, 670 | 5 · Identity and instances | Keep | Technical §§3, 10 | Separate asset, instance, runtime and network identities. Test nested edits, unloaded references and cross-file undo. |
| 746 | 5 · Fixed tick | Keep | Master §13 · Technical §3 | One advance of live physics per tick, deterministic barriers, immutable views and bounded asynchronous delivery. |
| 764, 795, 805, 813 | 5 · Guest languages | Adapt | Master §20 · Technical §§2, 3 | One catalog and ABI, external compilers, private guest memory and schema-visible persistence. Prioritize managed C#, C++ and Luau. Reject implicit startup and native guest caches. |
| 840 | 5 · C# quick mode | Replace | Master §20 · Technical §2 | Preview uses Mono inside Wasm. No host CLR execution. Editor tooling cannot become a gameplay fast path. |
| 849, 859 | 5 · Boundary and parity | Keep | Technical §§2, 9 | Validate immutable batches and language behavior, including numerical errors, rights and replay. |
| 872, 891 | 5 · Reload and debugging | Adapt | Master §5 · Technical §§10, 12 | Reload in editor development only. Use isolated previews, source maps and stale-generation rejection. Restart released sessions. |
| 901, 925 | 5 · Jobs and async work | Adapt | Master §13 · Technical §§2, 3 | Bound host work, extra guest instances, cancellation and results. No guest-owned threads or stale effects. |
| 1010, 1094 | 5 · Saves and crashes | Keep | Master §22 · Technical §§5, 12 | Prove receipts, journals, checkpoints and restore. Preserve every acknowledged write. |
| 1102 | 5 · World records and events | Keep | Technical §§2, 3, 6 | Typed records, authorized search and audited deferred actions. A timer cannot preserve a revoked grant. |
| 1240, 1242 | 6 · Conventions | Adapt | Technical §3 | Test axes, units, matrices, scale, precision and orientation across tools, physics and shaders. |
| 1262, 1289, 1293 | 6 · Modules and interfaces | Adapt | Master §2 · Technical §§1, 2, 10 | Separate native service tables, guest messages and editor SDK. No runtime API changes through tools. |
| 1307, 1341, 1354 | 6 · Calls and memory | Adapt | Technical §2 | Bounded batches, immutable views and explicit ownership. Do not freeze the old call count or share unrelated private memory. |
| 1374, 1388, 1403 | 6 · Validation and limits | Keep | Master §15 · Technical §2 | Bind caller and identifiers at the broker. Cap compile, guest and host work separately. Reproduce past denials on real builds. |
| 1424, 1443 | 6 · Clocks and events | Keep | Technical §§3, 6 | Separate simulation, deadlines, display and audio. Record the actual event delivery tick. |
| 1455, 1462, 1468 | 6 · Math and bulk work | Adapt | Master §19 · Technical §§3, 11 | Qualify allocation and native batches on measured workloads. Compare the guest catalog. Preserve game policy in Wasm. |

### Chapters 7–10

| v26 lines | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 1493, 1510, 1534 | 7 · Frame and renderer | Adapt | Master §§13, 19 · Shaders §5 · Technical §11 | Retained Vulkan renderer, immutable snapshots, native frames and recorded visible results. |
| 1624, 1824 | 7 · Geometry and pipelines | Adapt | Shaders §§2, 3, 4 · Technical §11 | Direct Slang, typed resources and stable parameters. Measure residency and first-use stalls. No silent substitute. |
| 1903 | 7 · Additional graphics | Later | Technical §11 · Master §12 | Require visual benefit, device coverage and cost evidence before adding new effects. |
| 1945 | 7 · Upscaling | Replace | Master §12 · Shaders §5 | Exclude upscaling and frame generation throughout EGP. Reduced resolution cannot qualify. |
| 1967, 1976, 1990 | 7 · Color, textures and UI | Adapt | Master §14 · Technical §11 · Shaders §5 | Test color management, streaming and compositing on Vulkan. Additional tone mapping and HDR remain trials. |
| 2011, 2022 | 7 · Testing and lighting | Adapt | Technical §11 · Shaders §5 | Verify geometry, depth, motion, shadows and settings. Separate world weather from display effects. |
| 2138, 2174, 2191, 2207, 2220 | 7 · Managed renderer bridge | Replace | Master §20 · Technical §§1, 11 · Shaders §4 | Retain snapshot lifetime, checked resources and GPU completion rules in native C++. Drop the managed bridge. |
| 2243, 2329, 2377 | 7 · Borealis and licenses | Replace | Master §19 · Audit §9 · Shaders §5 · Technical §12 | No Borealis import. Keep provenance, shader inventories, resize and frame comparisons. |
| 2469, 2471, 2496, 2539 | 8 · UI design | Adapt | Master §14 · Technical §11 | Code and optional markup share native keyed elements. Compare the GPUI-inspired candidate against actual work. |
| 2597, 2620, 2626, 2664 | 8 · UI features and gates | Adapt | Master §§14, 17 · Technical §§7, 9 | Verify authorized UI behavior, inventory, panels and the whole editor on EGP UI. |
| 2694, 2879 | 8 · Panel flow and text | Keep | Technical §§7, 11 | Restore input on close. Verify plural forms, RTL, IME, selection, navigation and accessibility. |
| 2976, 3054, 3099 | 8 · UI host and windows | Adapt | Master §14 · Technical §§7, 11 · Shaders §5 | Reuse qualified text and input services. Batch changes, retain stable state and test scaling on multiple displays. |
| 3196, 3298, 3468 | 8 · World UI and focus | Keep | Master §14 · Technical §11 | Resolve hits on the displayed frame. Test occlusion, modal capture, virtual rows and gamepad return. Markup is inert. |
| 3498 | 8 · UI source rights | Keep | Master §19 · Technical §12 | Inventory each reused asset, dependency and port. Inspiration does not select a library. |
| 3539, 3541, 3667, 3674 | 9 · Physical authority | Adapt | Master §14 · Technical §§6, 11 | Jolt owns live dynamics. Keep obstacles authoritative. Give presentation proxies and debris clear lifetimes. |
| 3691, 3709, 3714, 3723 | 9 · Devices and solvers | Adapt | Master §5 · Technical §11 · Shaders §3 | Device and shader checks govern visual effects. No second gameplay solver or unrestricted GPU access. |
| 3742, 3764, 3809 | 9 · Advanced effects | Later | Master §14 · Technical §11 | Keep construction, vehicles and bounded collapse tests. Large destruction, SDF and advanced fluids remain separate. |
| 3834, 3836, 3844, 3868 | 10 · Protocol and delivery | Adapt | Master §§9, 21 · Technical §6 | GameNetworkingSockets and custom ECS state. Generate per-component audiences, acknowledged deltas and fair pacing. |
| 3882, 3897, 3904 | 10 · Prediction and hits | Keep | Technical §§6, 9 | Replay in an isolated space. Match speculative spawns. Query past hits only on the server. |
| 3912, 3933 | 10 · Joining and hosting | Adapt | Master §§11, 16 · Technical §6 | Developers control guest access and host departure policy. Verify the listing separately. Test outages and all four succession options. |
| 3966, 3974, 3978 | 10 · Replay and capacity | Adapt | Master §12 · Technical §§6, 8 | Trace divergence. Require the full 128-builder 60 Hz workload. Treat 256 players as exploratory. |
| 3995, 4024 | 10 · Worlds and players | Keep | Technical §§3, 5, 6 | Persist identity separately from connections and characters. Recover the world and clear obsolete leases. |
| 4200, 4385 | 10 · Sessions and messages | Adapt | Master §11 · Technical §6 | Separate client join state from server facts. Bound and expire targeted messages. Replicate durable state separately. |
| 4529 | 10 · Cloud and achievements | Later | Master §18 | Separate future providers. Sharing an identity does not share saves across games. |

### Chapters 11–15

| v26 lines | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 4648, 4650 | 11 · Animation | Adapt | Master §19 · Technical §11 | Drive the retained mixer from ECS data. Test root motion, interruption, late join and authoritative hit windows. |
| 5004, 5042 | 11 · Audio | Adapt | Master §§11, 23 · Technical §11 | Use native buses, spatial controls, device recovery, Opus and local English speech. Other languages qualify separately. |
| 5150, 5172, 5231 | 11 · Navigation and AI | Adapt | Master §14 · Technical §11 | Native ECS navigation, sensing, trees and state machines. Wasm decisions. Test path invalidation and cancellation. Retire LimboAI. |
| 5375, 5377, 5393, 5419 | 12 · Assets and cooking | Keep | Master §10 · Technical §§3, 12 | Retain identity on moves and reimports. Refuse ambiguous remaps. Validate cache inputs. |
| 5433, 5487 | 12 · Streaming | Adapt | Technical §§2, 3 | Bound asynchronous requests. Keep always-resident dependencies. Separate camera visibility from simulation readiness. |
| 5611 | 12 · OpenUSD | Later | Master §§6, 18 | Exclude U1–U4 from both public launch and 1.0. Revisit only for a specific layered authoring or interchange workflow. |
| 5630, 5641 | 12 · Curves and splines | Keep | Technical §§3, 11 | Define stable keys, interpolation, sampling and endpoints for curves, gradients and splines. |
| 5709 | 13 · Open-world tools | Later | Technical §11 | Retain terrain editing, splines, persistent hand edits, procedural placement and cell-size comparisons as later workloads. |
| 5742 | 13 · Player building | Adapt | Master §14 · Technical §6 | Carry collaborative tools, connected ownership, stability, permission-safe duplication and conflicting undo into Sandbox. |
| 5759, 5821, 5895 | 14 · Gameplay and input | Adapt | Master §14 · Technical §11 | Use replaceable Wasm providers over native services. Cover first and third person, focus, rebinding and interaction. |
| 5902, 6181 | 14 · Picking and use | Keep | Technical §11 | Use the shown frame for picking and server rules for authority. Keep tags private and prompts consistent with bindings. |
| 6236, 6238, 6252, 6322, 6333 | 15 · Editor workflow | Keep | Master §§10, 14 · Technical §10 | Create a level, select, snap, inspect, preview, undo, save and export. Preserve docks and debugging during UI migration. |
| 6365 | 15 · Editor extensions | Adapt | Master §10 · Technical §10 · Audit §5 | Create, discover, enable and disable project tools. Require local approval for each native C++ installation. Reject project auto-loading and prove unchanged gameplay APIs. |
| 6389 | 15 · Agent tooling | Later | Master §18 | No launch requirement. No automation receives project trust, publication rights or a code execution exception. |
| 6405, 6423 | 15 · CLI and history | Adapt | Master §17 · Technical §§10, 12 | Share validation headlessly. Explain only recorded causes. Keep destructive actions outside ordinary document undo. |
| 6462 | 15 · Git | Keep | Master §§10, 17 · Technical §10 | Require local and remote workflows before public launch. Test stable-ID merges, conflicts, dirty work, recovery and optional LFS. |
| 6495 | 15 · Versions and launcher | Keep | Technical §12 · Master §16 | Side-by-side versions, explicit upgrades, verified installs, offline reuse, repair and affected-project warnings. |
| 6510, 6563 | 15 · Prefabs and viewport | Keep | Technical §10 | Edit in context, apply selected overrides, unpack, revert, preserve placement, navigate with gizmos and undo across files. |
| 6625, 6708 | 15 · Connections and code | Adapt | Technical §§9, 10 | Wire typed actions as data. Generate diagnostics and support external editing without native gameplay hooks. |

### Chapters 16–20

| v26 lines | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 6738, 6750, 6806 | 16 · API and package | Adapt | Master §§2, 3 · Technical §§2, 4 | One manifest model, guest ABI and explicit rights. Keep separate executable, data and shader admission within one delivery. |
| 6846, 6887 | 16 · Cross-game reuse | Keep | Master §§4, 8 · Technical §§2, 9 | Require working providers. Test code, service and content packages, optional parts and unsupported combinations. |
| 6902, 6920 | 16 · Conflict and policy | Adapt | Master §§4, 16 | Profiles resolve order and a single winner. Warn on unsupported preferences. Enforce technical permissions and server restrictions. |
| 6951, 7058, 7147, 7163 | 16 · Examples and limits | Adapt | Master §§6, 15 · Technical §9 | Move reuse early. Prove sensor, alarm, mode, authorization and refusal cases. No assumption every addon fits every game. |
| 7174, 7176, 7319, 7330 | 17 · Diagnostics and privacy | Keep | Master §15 · Technical §§2, 12 | Keep broker checks, local reports, opt-in disclosure and privacy filtering. Attribute guest faults. |
| 7351, 7401 | 17 · Logs and debug drawing | Keep | Technical §12 | Typed controls, rate limits, scope and expiry. Remove privileged debugging from released sessions. |
| 7444, 7446, 7489, 7511 | 18 · Repositories and builds | Adapt | Master §§17, 20 · Technical §1 | Use xmake, separate projects and external guest compilers. No managed host, retired renderer bridge or required CUDA. |
| 7515, 7559, 7588 | 18 · Licensing and identity | Adapt | Master §§3, 16 · Technical §12 | Preserve product IDs, OS-specific artifacts, manifest integrity, license boundaries and native target qualification. |
| 7668, 7686 | 18 · Libraries and delivery | Adapt | Master §§5, 16, 19 · Technical §§4, 12 | Guest dependencies fit the sandbox. Ship locally first. Keep standalone builds independent of Steam and the launcher. Qualify Workshop, exact pins and safe updates. |
| 7726, 7774, 7792 | 19 · Milestones and estimates | Replace | Master §§6, 17 · Technical §8 | Use steps 0–6 with N, R and S evidence. Discard historical schedules, staffing and downgrade assumptions. |
| 7869, 7896, 7900 | 19 · Initial and scale tests | Adapt | Master §§13, 14 · Technical §§8, 11 | Start with N0. Keep large-world and costly physics trials distinct from the launch yard. |
| 7918 | 20 · Sample world | Adapt | Master §6 · Technical §§9, 11 | Yard, course and puzzle room first. Retain the larger sample for later. |

### Chapters 21–26

| v26 lines | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 7939, 7949, 7956, 7960 | 21 · Evidence and regression | Keep | Master §12 · Technical §§8, 12 | Short repeatable traces, the arena and deliberately failing checks. A stale build or skipped test cannot pass. |
| 7981, 7985, 7997 | 21 · Quality and work | Adapt | Technical §12 · Master §1 | Review C++ ownership, failure and concurrency. Do not inherit personal routines, staffing or agent rules. |
| 8012 | 22 · Risks | Adapt | Master §17 · Audit §§2, 8 · Technical §8 | Tie toolchain, compatibility, isolation, rendering, recovery, service cost and load risks to concrete checks. |
| 8055 | 23 · Older open questions | Adapt | Master §§1, 7, 17, 18 | Use the latest decisions. Tests resolve engineering details. Escalate changes to scope, compatibility, cost or release boundaries. |
| 8096 | 24 · December 5 lineage | Evidence | Master §18 | The next table covers all inherited rows. It cannot establish the unavailable original contained nothing else. |
| 8153 | 25 · Review history | Evidence | Master §18 · Audit §2 | Retain dated evidence and failed cases. Never apply an old pass to the new host. |
| 8201, 8207, 8218, 8247, 8275 | 26 · Modules and style | Adapt | Master §§1, 13 · Technical §§1, 12 | Preserve public names, enforce one owner and document interfaces. Current repository guidance controls naming and layout. |
| 8283, 8318 | 26 · Commit and review | Evidence | Master §1 · Technical §12 | Keep traceability and review. Archived branch policy grants no permission to commit or publish. |
| 8330, 8360, 8383 | 26 · API and upgrades | Keep | Master §§6, 17 · Technical §12 | Version experimental and stable operations. Require dry migration, compatibility fixtures and rollback before removing consumers. |
| 8423, 8437, 8448, 8481 | 26 · Upkeep | Adapt | Audit §7 · Technical §12 | Check generated drift, pins, upstream changes, duplicate services and retirement evidence. Identify unmeasured benefits. |

## 3 · Earlier December 5 requirements

The names below come from the lineage table in v26, lines 8102–8149. Use the disposition in this table when the archived library name differs from the current decision.

| v26 §24 line | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 8102 | Godot-style scenes, nested instances, stable IDs | Adapt | Master §13 · Technical §10 | Nested EGP scenes and stable IDs. No Godot loader. |
| 8103 | Friflo ECS | Replace | Master §§13, 21 | Custom native ECS. EnTT is a reference. |
| 8104 | Stable C ABI, generated bindings | Keep | Master §2 · Technical §2 | Private C tables and generated guest C ABI stay distinct. |
| 8105 | C#, C++ | Adapt | Master §20 | C++ compiles to Wasm. Managed C# assemblies run through .NET 11 or newer inside Wasm. C++ also authors trusted editor tools under T10. |
| 8106 | A third, scripted language | Adapt | Master §2 | Restore Luau with its Wasm interpreter in a private Wasmtime store. |
| 8107 | .NET required in every game | Replace | Master §20 | No managed host or managed renderer. Use external compilation and a pinned guest-only runtime for C#. |
| 8108 | Rust GPUI for all UI | Adapt | Master §14 | Evaluate a native C++ UI inspired by GPUI. Keep markup optional. |
| 8109 | Windows and Linux x64 only | Adapt | Master §17 · Technical §12 | Modern Windows 11 x64 and Linux x64, measured minimums. |
| 8110 | No CUDA | Keep | Master §17 · Technical §11 | No dependency on CUDA. |
| 8111 | D3D12 and Vulkan through NRI | Replace | Master §19 | Use the retained native Vulkan renderer. No NRI or Borealis. |
| 8112 | Slang | Keep | Shaders §§1, 3 | Direct Slang to validated SPIR-V for both engine and community content. |
| 8113 | SDL3, Taskflow, mimalloc | Adapt | Master §19 | Reuse qualified windowing. Compare scheduler and allocator options before taking on more dependencies. |
| 8114 | Eigen | Later | Master §19 | No current workload requires Eigen. |
| 8115 | AgX | Later | Technical §11 | Evaluate tone mapping with reference images and measured cost. |
| 8116 | SDL_image, KTX2, libktx, Basis | Adapt | Master §19 | Retain qualifying KTX/Basis paths with isolated parsers. No default SDL_image addition. |
| 8117 | PhysX 5 CPU | Replace | Master §§14, 19 | Jolt with ECS body and constraint adapters. |
| 8118 | PhysX GPU port to Slang | Replace | Master §14 · Technical §11 | No GPU port of the gameplay solver. Separate cosmetic effects. |
| 8119 | PhysX articulations, CPU and GPU | Adapt | Master §14 · Technical §11 | Ragdolls and motors first. Additional articulation only for a named need. |
| 8120 | SDF collision | Later | Technical §11 | Qualify a distance-field workload separately. |
| 8121 | Direct access to physics data on the GPU | Replace | Shaders §4 · Technical §6 | No raw physics buffers. Only asynchronous, bounded reads of the requester’s approved outputs. |
| 8122 | Cloth, soft bodies, particles, fluids | Adapt | Technical §11 | Authoritative CPU effects where needed. Advanced visual simulations remain trials. |
| 8123 | Blast | Later | Master §19 | Authored fracture pieces first. |
| 8124 | Flow | Later | Master §19 | No selected advanced fluid dependency. |
| 8125 | LimboAI port | Replace | Master §14 · Audit §4 | Remove LimboAI. Native ECS behavior execution with game-specific Wasm decisions. |
| 8126 | ozz-animation | Later | Master §19 | Retain the existing animation mixer first. |
| 8127 | Amplitude Audio | Later | Master §19 | Keep existing audio services and Opus first. |
| 8128 | All five Recast modules | Adapt | Master §19 · Technical §11 | Qualify the navigation and avoidance services actually used. No blanket module requirement. |
| 8129 | Full OpenUSD | Later | Master §18 | No current dependency. Revisit only for a concrete production need. |
| 8130 | USD or engine format as the main scene file | Keep | Master §13 · Technical §3 | The EGP document remains authoritative. |
| 8131 | fastgltf, ufbx, meshoptimizer, xatlas | Adapt | Master §19 | Retain qualified glTF, ufbx, meshoptimizer and xatlas code. Avoid a second glTF parser by default. |
| 8132 | FastNoise2 | Keep | Master §19 · Audit §5 | Use the chosen versioned generator. Reject old seed assumptions. |
| 8133 | BLAKE3, Glaze, LZ4, DuckDB | Adapt | Master §§19, 22 | BLAKE3, Glaze and DuckDB have distinct owners. Do not require LZ4 by inheritance. Qualify actual compression inputs. |
| 8134 | LiteNetLib | Replace | Master §21 | GameNetworkingSockets owns transport. LiteNetLib is a comparison input. |
| 8135 | LiteEntitySystem | Replace | Master §21 | Build the EGP protocol. Preserve provenance on any reused ideas or code. |
| 8136 | spdlog, Tracy, Crashpad, doctest | Adapt | Master §19 · Technical §12 | Native logs, Tracy in development and doctest. No second logger. Crashpad only if justified. |
| 8137 | Fixed tick, clocks, event rules | Keep | Technical §3 | One live fixed step, ordered events, separate time domains. |
| 8138 | Separate play world, undoable edits | Keep | Technical §10 | Separate preview process and undoable document transactions. |
| 8139 | Import, cache, streaming and version rules | Keep | Technical §§3, 4 | Isolated cooking, validation, profile-aware cache and ordered cell activation. |
| 8140 | Editor tools and extensions | Adapt | Master §10 · Technical §10 | Share C++ tools directly online. Install local folders or archives. Keep project metadata inert and omit tools from exports. |
| 8141 | Editing animation graphs, behavior trees and state machines in the editor | Adapt | Master §14 · Technical §11 | Author gameplay graph logic through code and typed data. Inspect running transitions read-only. No visual shader authoring. |
| 8142 | Animation retargeting | Later | Technical §11 | Require a concrete retargeting workload. |
| 8143 | Saves and migration | Keep | Master §22 · Technical §5 | Versioned state, transaction receipts, migration and exact recovery. |
| 8144 | Server authority, prediction, correction | Keep | Technical §6 | Server decides. Client replays only in its own isolated correction space. |
| 8145 | Arena test scene, regression list, evidence rules | Keep | Technical §§8, 9 | Archive failures as fixtures with reproducible short traces. |
| 8146 | Editor, player and server packages | Adapt | Technical §§1, 12 | Separate editor, player, dedicated, launcher, workers, SDK and online services. |
| 8147 | Encryption and login left open | Adapt | Master §11 · Technical §6 | Verify transport security and identity independently. Steam first for verified online identity. Developers may permit public guests. Separate offline, LAN and guest principals. |
| 8148 | 2D, VR, video, stores, translation | Adapt | Master §16 · Audit §6 · Technical §11 | 2D UI, localization and Workshop are in scope. Inventory other 2D, VR and media users before changing their targets. |
| 8149 | WORK-LOG board | Evidence | Master §1 · Technical §8 | Retain evidence and decision history. Current project guidance controls work tracking. |

## 4 · Original decisions and unresolved questions

Lines 32–71 contain v26’s original decisions. Lines 8061–8092 list questions that were still open in that version. Related rows share a resolution. An engineering trial here is a proposed method, not another product requirement.

| v26 lines | Decision area | Destination | Resolution |
| --- | --- | --- | --- |
| 32, 44, 62, 8092 | Renderer and look | Master §§5, 12 · Shaders §2 · Technical §11 | Keep stylized and realistic art possible on the existing Vulkan renderer. Slang is open to addons through asset admission. No old ray-tracing tier is mandatory. |
| 33, 34, 68, 8064, 8065 | Platforms and reference hardware | Master §§12, 17 · Technical §12 | Qualify actual CPU and Vulkan requirements. Record the exact server model and OS before a qualifying run. Do not infer a purchase or a server CPU model. |
| 35, 47, 48, 49, 8089 | Language and dependencies | Master §§2, 19, 20 | First-party host code is C++. Third-party dependencies retain their languages. No managed host files. External compiler redistribution needs its own review. |
| 36, 40, 42, 50, 58 | Creator scope | Master §§2, 8, 14 | Separate projects. One gameplay interface across the eight-language comparison, three priority SDKs, official replaceable packages and native primitives. |
| 37, 39, 52, 8068, 8069 | Editor and UI | Master §14 · Technical §§10, 11 | Dockable native UI. Code-first logic, data-only layouts and event connections. Test Wayland window commands and missing-glyph policy with real fonts. |
| 38, 8077 | Development extensions | Master §10 · Technical §10 | Require integrated Git and explicitly trusted native C++ tools inside the editor. No automatic project activation or runtime API extension. |
| 41, 8070, 8073 | Mods, actions and joining | Master §§4, 5 · Technical §11 | Default open policy, opt-in optional features, scoped input actions, visible conflicts and automatic sync only after checks. |
| 43, 8076, 8085 | Iteration | Master §20 · Technical §9 | Measure save-to-first-result on the real Wasm pipeline. No managed or native gameplay shortcut. |
| 45, 8083 | Web access | Master §§5, 19 · Audit §5 | Use a qualified first-party transfer service for authorized platform work. No general guest web access at launch. |
| 46, 66, 67, 8072, 8088 | Identity and rights | Master §18 · Technical §12 | EGP is the product. Gantril identifies the archive. No renderer licensing outreach, new public repository, trademark conclusion or publication follows. |
| 51, 60 | World architecture | Master §13 · Technical §§3, 5 | Own long-lived world data and stable identities. Accelerate routine lifecycle checks and recover acknowledged operations. |
| 53, 8082 | 1.0 | Master §§6, 18 · Technical §12 | Full public release may precede 1.0. Require proven stable APIs and migrations for 1.0. Exclude full OpenUSD and historical advanced effects from both gates. |
| 54, 71, 8061, 8062, 8063, 8066 | Scope and operations | Master §§1, 18 | Current guidance supersedes private budgets, team estimates and account arrangements. Assign release owners and key recovery before publication. No spending authority. |
| 55, 56, 8087 | Physics | Master §14 · Technical §§6, 11 | Server CPU owns gameplay. Isolate client replay. Optional visual effects never determine authoritative outcomes. |
| 57, 59, 63, 69, 8071, 8084 | Networking | Master §§11, 12, 16, 21 | Custom EGP protocol over GameNetworkingSockets. Verify transport and identities separately. Steam first online, EGP directory, Workshop before launch. Preserve eligible offline play. |
| 61, 8067 | Sample and playable views | Master §6 · Technical §11 | Co-op yard, vehicle course and puzzle room first. Support camera switching. Retain the larger sample as a later test. |
| 64, 65, 8074 | Library and memory choices | Master §19 · Technical §2 | No required CUDA. Qualify dependency lock and per-instance memory, including C# background instances and aggregate pressure. |
| 70, 8078 | Diagnostics and anti-cheat | Master §15 · Technical §12 | Keep crash reports local by default, use selective disclosure and server validation. No native anti-cheat payload in a game. |
| 8075, 8079, 8080 | Distribution and signing | Master §§16, 17 · Shaders §1 | Gameplay source optional, shader source required. Verify signed artifacts. Provider accounts, keys, signing identity and any fees are release operations, never assumed. |
| 8081, 8086 | Version promises | Master §6 · Technical §12 | Stable public guest API, separate private and editor interfaces, prior-minor target before 1.0 and major-line compatibility afterward. |
| 8090, 8091 | Weather, water and traversal | Master §14 · Technical §11 | Provide environment and path primitives. Select water simulation and automatic jump-link generation only against an identified game need. |

## 5 · The integrated EGP fork proposal

The 32 subsystem rows came from the retired team draft `egp-plan.md`. Replace a gameplay responsibility only after consumers and tests have moved. A retained editor caller prevents wholesale deletion of its supporting system. The source audit specifies removal receipts.

| Fork draft line | Topic | Disposition | Destination | Current requirement or reason |
| --- | --- | --- | --- | --- |
| 56 | Objects, classes, properties, signals | Keep | Master §2 · Audit §5 | Internal editor and presentation callers remain. No object pointer crosses into gameplay. |
| 57 | Main loop | Replace | Master §13 | Retain platform pumping. Give EGP sole gameplay clock ownership. |
| 58 | Nodes and the scene tree | Adapt | Master §13 · Audit §3 | Use ECS for the game. Retain supporting nodes only while an editor or display service needs them. |
| 59 | Scene files and prefabs | Replace | Technical §§3, 10 | New EGP scenes and prefabs, no legacy importer. |
| 60 | Loading files, packs, resources | Adapt | Master §3 · Audit §5 | Use namespaced verified packages, isolated parsing and engine-owned storage. |
| 61 | Scripts and C# | Replace | Master §20 | Remove host scripting and native Mono after parity. Preserve managed C# inside the Wasm guest. |
| 62 | Native extensions | Replace | Master §10 · Audit §5 · Technical §10 | Retire project GDExtension. A new editor-only tool manager never reaches gameplay. |
| 63 | 3D physics | Adapt | Master §14 · Audit §4 | Jolt backs ECS. Prove one step owner and isolated prediction. |
| 64 | 3D navigation | Adapt | Master §14 · Technical §11 | Reuse qualified navigation and avoidance behind native ECS services. |
| 65 | Animation | Adapt | Master §19 · Technical §11 | Retain mixer and resources. Move decisions, pose scheduling and typed state to the new world. |
| 66 | Renderer | Keep | Master §19 · Shaders §5 | Retain the renderer, port required shader producers and batch snapshot inputs. |
| 67 | Meshes, materials, shader language | Adapt | Shaders §§1, 2, 3 | Stable shader assets and material contracts. Direct Slang only. |
| 68 | Particles, decals, fog, sky, probes | Adapt | Technical §11 · Shaders §5 | Check each retained effect and bound resources and visibility. |
| 69 | Controls and themes | Replace | Master §14 · Technical §7 | Keep Controls operational until equivalent EGP workloads pass. Complete all editor surfaces before launch. |
| 70 | Text and fonts | Adapt | Master §19 · Technical §11 | Qualify shaping, fallback, accessibility and localization before replacing existing text services. |
| 71 | Windows and input devices | Keep | Technical §11 · Master §19 | Retain platform services, test focus, displays and resizing with EGP UI. |
| 72 | Named input actions | Adapt | Master §8 · Technical §11 | Bind actions by context and owner. Resolve conflicts and route exactly once. |
| 73 | Sound | Adapt | Master §23 · Technical §11 | Retain mixing, integrate voice, captions and local speech. Check devices and privacy. |
| 74 | Networking | Replace | Master §21 · Technical §6 | New transport and ECS protocol. Keep independent debugger or HTTP users until migrated. |
| 75 | Threads | Adapt | Master §§13, 19 | Coordinate work under a measured shared CPU budget. Preserve required affinity. |
| 76 | Tile maps, 2D navigation, 2D physics | Evidence | Audit §6 · Master §19 | Check actual 2D and physics consumers independently. No blanket removal from a 3D priority. |
| 77 | 2D game nodes | Evidence | Master §14 · Audit §6 | Separate 2D gameplay nodes from UI, canvas and tool dependencies. |
| 78 | VR | Evidence | Audit §6 | Review XR consumers before any inclusion or deletion decision. |
| 79 | Webcams, video files | Evidence | Audit §6 | Inventory device and codec dependencies by profile. Preserve used editor behavior. |
| 80 | Visual shader editor | Replace | Audit §9 · Shaders §5 | Retire visual shader authoring, aliases and automatic conversion. Use Slang source. |
| 81 | Baked light maps | Adapt | Audit §6 · Shaders §5 | Port required lightmapping tools. Preserve editor/template distinctions. |
| 82 | CSG shapes and grid maps | Evidence | Audit §§5, 6 | Check CSG, grid and import callers before trimming. No assumed functional substitute. |
| 83 | Editor frame | Adapt | Master §14 · Technical §10 | Keep functionality. Move all surfaces to EGP UI and document commands. |
| 84 | Import | Adapt | Master §19 · Technical §3 | Isolate parsers, preserve asset IDs, validate materials, animation and physics data. |
| 85 | Export | Replace | Audit §7 · Technical §12 | Clean template manifests, independent validation and no editor dependencies. |
| 86 | Debugger and profilers | Adapt | Master §17 · Technical §12 | Preserve diagnostics, add Wasm-aware tracing and protect private data. |
| 87 | Asset store, update notice, news | Replace | Master §§10, 16 · Audit §5 | EGP updater and Workshop at launch. Share native editor tools online directly. Later add an EGP content page for sharing and sales. Retire the old installer and public feeds. |

## 6 · API review and creator exercises

The 37 finding IDs are local to `api-review.md` and refer to an earlier API draft. The table resolves the conflicting assumptions in the current design. A passing implementation still needs the corresponding tests.

| Finding | Review line | Destination | Rule or regression case |
| --- | --- | --- | --- |
| `api 0` | 9 | Master §20 · Technical §10 | No CLR quick mode. A separately trusted C++ tool is a development privilege only. |
| `api 1` | 16 | Master §15 · Technical §2 | Separate a handler rejection from an observer failure after commit. |
| `api 2` | 25 | Technical §2 | Discard the complete uncommitted batch on a trap, never a partially approved prefix. |
| `api 3` | 35 | Technical §3 | VM-local values may cache projections. Authoritative state must survive a fresh instance. |
| `api 4` | 43 | Technical §§2, 9 | Own-object use, attach and read are different rights. Test each withheld. |
| `api 5` | 50 | Technical §2 | Generate a typed guard and verify invocation. A plain method cannot silently replace it. |
| `api 6` | 58 | Technical §2 | Copy or seal mutable bytes before validation. Restore host-owned fields from trusted metadata. |
| `api 7` | 67 | Technical §2 | Apply call, tick and outstanding-resource limits. No cumulative time cap on the lifetime of a server. |
| `api 8` | 74 | Master §20 · Technical §9 | Run guest examples and tests through the production broker. Managed unit tests cannot certify them. |
| `api 9` | 83 | Master §15 · Technical §2 | Include Luau in first-gate isolation checks and targeted regressions. No native VM shortcut. |
| `api 10` | 91 | Technical §2 | Measure per-instance and background memory before freezing any budget. |
| `api 11` | 100 | Master §20 | The renderer has no CLR dependency. Only the external C# toolchain needs its own build environment. |
| `addons 0` | 115 | Master §15 · Technical §9 | Stock templates declare only working providers. The blank mode inherits no Sandbox behavior. |
| `addons 1` | 123 | Technical §§2, 8 | Require separate OS containment and a watchdog for runtime and compiler work. |
| `addons 2` | 134 | Technical §§2, 8 | Verify the three priority languages and each additional supported SDK on both launch operating systems at the first applicable step. |
| `addons 3` | 145 | Technical §§3, 9 | A durable timer preserves the audit cause, never the player’s former permission. |
| `addons 4` | 153 | Master §§6, 18 | Replace obsolete milestone totals and capacity guesses with measured evidence. |
| `addons 5` | 163 | Technical §§2, 9 | Test a real refusal through each generated Check binding. |
| `addons 6` | 171 | Master §§4, 15 · Technical §2 | Distinguish general mod availability from an explicitly empty list of exported contracts. |
| `addons 7` | 180 | Master §9 · Technical §6 | Luau uses the same opt-in eligibility and correction requirements. |
| `addons 8` | 188 | Technical §§2, 9 | Include own-use rights for tools and prompt components in the relevant required or optional part. |
| `addons 9` | 211 | Master §15 · Technical §9 | Publish each example in C++, managed C# and Luau first. Require parity for additional supported languages. |
| `rest 0` | 276 | Master §20 · Technical §12 | Separate external creator compiler installation from the host and player requirements. |
| `rest 1` | 283 | Technical §§6, 9 | A predicted fighter may request a shot. Only the server can query protected history. |
| `rest 2` | 290 | Technical §§6, 9 | Keep authoritative shot queries out of every predicted handler, regardless of language. |
| `rest 3` | 297 | Technical §§2, 9 | Distinguish using Health on one’s own creature from reading its fields or another target’s fields. |
| `rest 4` | 304 | Technical §6 | Generate server-visible session policy facts separately from the client menu. |
| `rest 5` | 311 | Master §20 | Exclude the legacy managed drawing requirement from tools, renderer and exports. |
| `rest 6` | 318 | Master §15 · Technical §2 | Use one guard signature in generated code, samples and provider conformance tests. |
| `rest 7` | 325 | Master §§5, 16 | Automatically acquire eligible missing packages. Never bypass lock, validation, pin or availability rules. |
| `rest 8` | 332 | Technical §11 | Batch authorized changes across a package’s panels. Do not expose native per-panel pointers. |
| `rest 9` | 339 | Master §6 · Technical §9 | Install the contract providers used by an example before claiming that example works. |
| `rest 10` | 346 | Technical §2 | Use one ordered shape and ray batch contract, including explicit misses. |
| `rest 11` | 353 | Master §10 · Technical §10 | State the editor-only native trust exception. No quick gameplay, package hooks or runtime API changes. |
| `rest 12` | 360 | Technical §9 | Require a declared player attachment and separate input and aim permissions for the weapon addon. |
| `rest 13` | 367 | Technical §2 | Use the generated cancellation operation. Reject late completions and obsolete example symbols. |
| `rest 14` | 374 | Master §9 · Technical §§6, 9 | Cross-language tests cover both valid prediction and declined server-only behavior. |

### Sample lineage

The source is `.egp-data/Gantril/docs/samples/ten-tasks.md`. Its two-language fragments are uncompiled drafts. Use the behavior and negative cases in technical §9 in every supported SDK language. The extra example is counted separately from the original ten.

| Archive line | Sample intent | Exercise in technical §9 |
| --- | --- | --- |
| 31 | Hurt whatever touches me | C01 |
| 66 | Health, dying, and armor from an addon | C02 |
| 186 | Move and jump | C03 |
| 330 | Respawn after five seconds | C04 |
| 423 | Pick something up | C05 |
| 502 | A door you open with E | C06 |
| 636 | A gun | C07 |
| 735 | An enemy with a behavior tree | C08 |
| 858 | Keep five wolves alive in an area | C09 |
| 914 | Health bar, save and load | C10 |
| 986 | An addon's own data, saved and synced, with a panel | C11 |

## 7 · Supporting drafts and historical regressions

These 60 Markdown files under `.egp-data/Gantril/docs/team/drafts/` are grouped by use. This is a relevance inventory. Diagnostics, experimental patches and old results are leads for new tests. They do not establish defects or passes in a new build. Team queue files, archived agent instructions and reference source trees do not set product requirements.

| Drafts relative to the team drafts folder | Destination | How to use the material |
| --- | --- | --- |
| `api-and-addons.md`, `api-review.md`, `passages.md`, `sandbox-security.md` | Master §15 · Technical §§2, 9 | Keep generated calls, operation rights, transaction failure, isolated workers and negative cases. Replace stale function names, sample grants and quick modes. |
| `egp-plan.md`, `egp.md` | Master §13 · Audit §§3, 5 | Integrate the world into the fork, preserving shared services. Check callers, layout, build targets, settings, upgrade paths and selective upstream fixes. |
| `decided-edits.md`, `version-4.9-list.md` | Master §17 · Technical §12 | Carry Windows 11 and Linux targeting plus identity and notice checks. Do not inherit old version constants or publish historical release numbers. |
| `ui-port.md` | Master §14 · Technical §§7, 11 | Evaluate the native UI candidate with matched workloads. Keep focus, scalable text, themes, surface input, licensing and performance checks. |
| `bench-round2.md` | Technical §§2, 9 | Reproduce language comparisons on current artifacts. Separate warm compilation, host call volume, VM time, batching and additional instance memory. |
| `borealis-build.md`, `borealis-coverage.md`, `borealis-edits.md`, `borealis-passages.md`, `borealis.md`, `chapter-7.md`, `facepunch-message.md` | Master §19 · Shaders §5 · Technical §11 | Supersede the managed renderer and any proposed outreach. Retain relevant image, pipeline, device, cost and source-rights questions only. |
| `build-errors-linux.md`, `compile-check-1.md`, `compile-check-2.md`, `compile-check-3.md`, `first-build.md`, `first-run-linux.md`, `tests-linux.md`, `tests-windows.md`, `warnings-linux.md` | Audit §2 · Technical §§1, 8 | Use compile, launch, diagnostics and warning records as investigation leads. Check each OS separately. An unrun or prepared test is not a pass. |
| `lost-halves-engine.md`, `lost-halves-rest.md`, `lost-patches.md`, `lost-settings/addons/README.md`, `lost-settings/engine/README.md` | Audit §§5, 7 · Technical §12 | After a switch check stale settings, help, unused switches, duplicate registrations, compile flags, link options and missing modules on both targets. |
| `sync-check-2.md`, `sync-check.md`, `xmake.md` | Master §§1, 17 · Audit §7 | Use scoped upstream diffs, retain xmake and verify module, pin, binding and documentation changes together. No wholesale upstream sync. |
| `relay-speed.md`, `container-fixes/README-build-section.md` | Technical §§1, 12 | Treat remote compilation and containers as historical infrastructure. Keep reproducibility and resource accounting. No required remote build service. |
| `doctest-exit-errors.md`, `validation-list.md`, `gate-drivers/README.md`, `quality-checks/README.md`, `tool-tests/README.md` | Technical §§8, 12 | Check nonzero failures and expected errors, process exit, missing input, timeouts, stale caches, sanitizer availability and platform-specific executable assumptions. |
| `addon-packaging/README.md`, `addon-packaging/review.md`, `bootstrap-message/README.md`, `host-paths/README.md`, `project-copies/README.md`, `r8-export/README.md`, `r8-export/results-linux-041540.md`, `r8-export/results-linux-055927.md` | Master §17 · Audit §7 · Technical §12 | Reject stale copies, wrong-platform builds and hidden host paths. Preserve actionable bootstrap errors, user files and verified template matching. Do not restore managed ZIP distribution. |
| `jolt-2d-tests/README.md`, `jolt-2d-tests/t-ar8.md`, `jolt-jobs/README.md`, `jolt-steps-leak/README.md` | Master §13 · Technical §§5, 11 | Check job saturation, teardown and sleeping bodies against an uninterrupted control. A historical 2D fixture is not proof of a 3D defect. |
| `network-reset/predicted-missing.md`, `network-reset/README.md`, `network-reset/resync.md`, `network-reset/review.md`, `network-reset/second-fault.md` | Technical §6 | Reproduce an absent predicted entity, reset with outstanding references, late deltas, empty controller input, acknowledgements and rapid ID reuse on custom netcode. |
| `swapchain-resize/README.md` | Shaders §5 · Technical §11 | Test actual presentation, resize and old-resource retirement. Do not require one particular historical swapchain implementation. |
| `text-hit-test/README.md` | Technical §11 | Define displayed hit results for clusters, soft hyphens and justified text. Separate incorrect expectations from renderer failures. |

## 8 · Earlier game framework and delivery plans

These contributions come from the separate, local-only `Framework` reference directory. The README identifies the framework chapters. Use them as test cases for the platform. No prior game, venue, economic rule or asset set is required for EGP.

| Framework chapter | Transfer into EGP | Acceptance |
|---|---|---|
| 00 · Editor and first build | Master §17, technical §§8–10 | Run the same scenario with a clean SDK and a packaged build. Keep editor and runtime results separate. |
| 01 · Assemblies and code provenance | Master §§2, 20–21, technical §§1, 12 | Inspect exact client and server outputs for undeclared code, leaked private dependencies and notices. Allow managed IL only as declared guest data. Distinguish it from native host libraries and verify the role-specific Wasm lock. |
| 02 · Admission and private views | Technical §6 | Verify identity per session and filter before serialization. Revoke stale views and queued private updates after a role change. |
| 03 · Transactions and recovery | Technical §5 | Lose a reply after commit, retry and recover the same result once. Reject a changed payload under the same operation ID. |
| 04 · World bindings and packs | Technical §§3, 6, 10 | Validate stable map bindings, ownership, missing or duplicate targets, collision readiness, version locks and restored references. |
| 05 · Networking and capacity | Master §12, technical §6 | Measure the real process mix, per-recipient bytes, saturation, resync, server costs and client costs against the new yard target. Use the former Signal Recovery traffic patterns for regression coverage only. |
| 06 · Integrated realm and venue | Master §§6, 14, technical §§5–6 | Use an integrated build, share, revoke, disconnect, save and return sequence. The server owns scarce resources even when UI and effects lag. |
| 07 · Operate, upgrade and restore | Master §11, technical §§5, 12 | Rehearse a package change, rollback and isolated restore with the exact eligible lock and durable generation. |

**Related delivery checks.** The capability guide, desktop matrix, first-session, joined-play, capacity, visual quality, operations and release notes inform paired native clients, accessible controls, device loss, route consistency, matched camera and quality comparisons, release integrity and failure recovery. Apply the same functional checks to a walk-up interaction and a UI interaction. Do not carry over old Mono, Friflo, LiteNet, BoxLN, LimboAI, Direct3D, Metal, upscaling or game-specific licensing and hosting decisions. The current manual and website sources are identified separately in source audit §2.

## 9 · Where the historical review stops

1. **Integrate before implementation.** Use root `f5e32ebb`, engine `b29b57a0` and comparison GDE `e1002b81` from [source audit §2](EGP-Embedded-Source-Audit.md). The selected comparison inputs still differ from the root’s recorded children. Correct the three input lists in [source audit §11](EGP-Embedded-Source-Audit.md) in the isolated integration revision. Verify the combined build and retain the baseline.
2. **Decide through trials.** Pin the actual launch toolchains, scheduler, hardware minimums, server processor, drivers and speech models from measured evidence. Check editor SDK compatibility, optional Git LFS capability, asset import, grants and old-case regressions. No engine test is recorded as passed here.
3. **Keep outside public launch.** Defer experimental larger worlds, automatic traversal authoring, paid distribution, cloud saves and agent workflows. Full OpenUSD and the old advanced-effects program are unnecessary for launch and 1.0. Keep the current Slang, UI and maximum-quality requirements in force.
4. **Maintain the record.** If a new historical source appears, compare its differences to the current decision and the linked acceptance case. If an older case is rejected, retain the reason. Never count a replacement merely because its name appears in a manifest.
