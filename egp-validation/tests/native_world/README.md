# Native World 0A fixtures

The integration root selects the standalone C++23 graph when `EGP_NATIVE_WORLD_ONLY=1`. It returns before loading the product graph. Keep the variable set for configuration, target discovery, build and run.

## Target availability

| Executable | Availability | Source-defined checks |
| --- | --- | --- |
| `egp-world-headless` | Root `d148d67` pins engine `b1d5ed685` and includes the base graph. | Translation and hierarchy, atomic cycle refusal, stable IDs and stale handles, in-memory restore, exact journals and snapshot/hash agreement with one and two workers, producer failure and scheduler reuse. |
| `egp-world-extended` | Root `2aaa856` pins engine `32d6398fa` and includes the base graph and the original four-suite Extended graph. The five-suite candidate requires a matching root and engine pin. | Type registration, queries, service lifecycle, deterministic World oracles and utility selection. |
| `egp-world-systems` | Requires a later root pin that includes `native_world_systems.lua` and its matching engine and fixture sources. | Nine mandatory suites for components, deltas, documents, fixed-step execution, systems, transforms, commit semantics, storage and ordering. |
| `egp-world-runtime` | Selected by `native_world_runtime.lua`. The five-suite declaration requires a matching pin with the participant inputs. | Runtime, history, component snapshots, presentation and live participant. |
| `egp-world-runtime-tags` | Selected by `native_world_runtime_tags.lua`. The seventeen-suite declaration requires a matching root and engine pin. It lists 28 direct units and 59 declared headers, with 61 reachable headers. The `egp-world` static archive supplies two inherited units, `world.cpp` and `scheduler.cpp`. | Tag startup, restore, checkpoint capture, retirement, restored participant, restored sequence, navigation requests, sequence epochs, sibling sequences, sequence reservations, live sequence capture, capture refusal, authored behavior targets, shared sequence checkpoint images, optional hearing feed, hearing feed ownership and restored hearing. |

At `d148d67`, discovery is expected to list only `egp-world` and `egp-world-headless`. At `2aaa856`, it should also list `egp-world-extended`. A source file or local graph fragment does not make a target available. Treat a missing selected target or source as a failed prerequisite.

## Clean native build and run

Use a fresh checkout of the committed root and matching engine pin in each native build environment. Run from the integration root with the repository's pinned xmake 3.1.3 and a native C++23 toolchain. The base executable links `main.cpp` with the `egp-world` static library built from `world.cpp` and `scheduler.cpp`. The other executables build their own explicitly listed sources. The Extended candidate has six direct units and no archive dependency. It compiles `world.cpp`, `scheduler.cpp`, `type_registry.cpp`, `query.cpp`, `lifecycle.cpp` and `extended.cpp`, and has seven declared and eleven reachable headers.

Use a fresh output root under `.egp-data` for each revision, platform and mode. Set the target name to an executable listed by the selected committed graph. For release, use `release` in both the output path and `-m release`. Stop at the first configuration, discovery, build or run failure.

### Windows x64 with MSVC (PowerShell)

```powershell
$env:EGP_NATIVE_WORLD_ONLY = "1"
$revision = git rev-parse --short HEAD
$out = Join-Path $PWD ".egp-data/0A/$revision/windows-x64-debug"
$env:XMAKE_CONFIGDIR = "$out/config"
$env:XMAKE_GLOBALDIR = "$out/global"
$target = "egp-world-headless"

xmake f -p windows -a x64 -m debug -o "$out/build" --ccache=n
xmake show -l targets
xmake build -v $target
xmake run $target
```

### Linux x86_64 (Bash)

```bash
export EGP_NATIVE_WORLD_ONLY=1
revision="$(git rev-parse --short HEAD)"
out="$PWD/.egp-data/0A/$revision/linux-x86_64-debug"
export XMAKE_CONFIGDIR="$out/config"
export XMAKE_GLOBALDIR="$out/global"
target=egp-world-headless

xmake f -p linux -a x86_64 -m debug -o "$out/build" --ccache=n
xmake show -l targets
xmake build -v "$target"
xmake run "$target"
```

Check verbose compiler and linker output for C++23 and C++ exceptions in both the fixture and scheduler. Linux uses `-pthread` for compilation and executable linkage. The Windows graph sets `MDd` in debug and `MD` in release, with `/Zc:preprocessor`, `/permissive-` and `/utf-8` for MSVC. Confirm the output location and imports before hashing the executable. The root target directory is `<builddir>/<platform>/<arch>/<mode>/bin`, with the `.exe` suffix on Windows.

## Pass and failure criteria

The executables take no arguments. A pass requires a successful configure and build, exit 0, every expected result below, and no error diagnostics. Counts are driver result lines, not counts of individual assertions.

| Executable | Required result lines in order |
| --- | --- |
| `egp-world-headless` | **1** line, `native_world: world and scheduler checks passed`. |
| `egp-world-extended` | **5** `native_world_extended: <suite>: PASS` lines for the candidate, in order `registry`, `query`, `lifecycle`, `oracle`, `utility_selection`. |
| `egp-world-systems` | **9** `native_world_systems: <suite>: PASS` lines, in order `component`, `delta`, `document`, `fixed_step`, `system`, `transform`, `commit`, `storage`, `ordering`. |
| `egp-world-runtime` | **5** `native_world_runtime: <suite>: PASS` lines, in order `runtime`, `history`, `component_snapshot`, `presentation`, `live_participant`. |
| `egp-world-runtime-tags` | **17** `native_world_runtime_tags: <suite>: PASS` lines, in order `runtime_tag_start`, `runtime_tag_restore`, `runtime_tag_capture`, `runtime_tag_retirement`, `restored_participant`, `restored_sequence`, `navigation_request`, `sequence_epoch`, `sequence_sibling`, `sequence_reservations`, `sequence_capture`, `sequence_capture_refusal`, `behavior_target`, `sequence_sharing`, `hearing_feed`, `hearing_feed_owner`, `restored_hearing_combined`. |

The admitted Linux Extended receipt at root `057c321e6221e20d7b5c0dc2ab1304995eb1543f`, engine `e20b5e4aa7502d26fb12b62228346c1a8720287a` and GDE `e1002b81cb30532a1c82578c95a908f4df1e7415` covers exactly four ordered `native_world_extended: <suite>: PASS` lines for `registry`, `query`, `lifecycle`, and `oracle`.

The utility selection fixture checks utility identity in registration metadata, exclusion from the unrelated fixture graph, and reverse rollback on failed startup. Live provider availability requires separate evidence. The five-result candidate still requires a matched native build and run receipt.

A failed base check writes a diagnostic to standard error and exits 1. Each suite driver reports `FAIL` for a false return or `FAIL (unexpected exception)` for a caught exception, continues through the remaining suites, and exits nonzero if any fail. Treat a missing result line, crash, timeout, skipped suite or absent run as unverified on that host.

The base trace ends with two root entities, ID 2 at `(2, 3, 0)` and ID 3 at `(0, 0, 0)`. The scheduler also checks that stop joins all started workers, a second stop is idempotent, and submissions after stop are refused. The base and suite drivers compare state internally. Their result lines do not publish a cross-host state digest.

Record the root and child refs, platform, mode, toolchain, exact commands, exit statuses, diagnostics and SHA-256 of the executable actually run. Record Windows and Linux independently.

## Runtime participant coverage

The fifth suites in the source declarations use the neutral `PhysicsParticipant` interface in `physics_participant.h` and trusted in-memory probes. Their Linux and Windows native results are pending on the paired source revisions.

- **Live runtime.** `live_participant_cases.h` checks tick-zero capture, optional attachment, bounded tick debt, publication before participant commit, and refusal, exception and teardown paths. Its retirement case leaves owner 20 in the retired-ID list, preserves owner 11's component and tag rows, and verifies the surviving World pose in the checkpoint. The graph compiles **19 direct units**, including the driver, `world.cpp`, `scheduler.cpp` and the new `checkpoint.cpp`. It declares 21 headers and uses no World archive.
- **Restored runtime.** `restored_participant_cases.h` starts from a checkpoint at tick 4 and uses one scheduler worker. It checks initial and late attachment, publication before commit, coordinator and worker identity, bind and tick failures, and destruction while the World and clock are still available. The successful routes reach tick 7 with 5 elapsed units retained. The five-suite graph compiles **12 direct units** including the driver, `checkpoint.cpp` and `runtime_restore.cpp`. The `egp-world` archive supplies `world.cpp` and `scheduler.cpp` for 14 effective units. The fragment declares 20 headers plus the archive's two headers.

The ten-suite Runtime Tags graph lists 22 direct units and two inherited archive units. The thirteen-suite graph lists 24 direct units and the same two archive units. Live capture compares uninterrupted and restored sequences after releasing the caller's capture bundle, and the refusal and authored target fixtures check separate failure and binding behavior. The fourteenth suite checks that sibling sequences share an immutable records-and-reservations image while keeping separate continuation state. Fresh receivers with equal record sets and different reserved IDs test exact image matching, including refusal when a matching first row precedes a stale second row. The fourteen-suite sharing graph uses the same 24 direct and two archive units.

The three added hearing suites check optional live feed staging and tick-bound observations, listener and feed ownership across replacement or shutdown, and restored hearing in one combined result. The combined fixture requires the restored fork, retry and isolation, invalid-cursor refusal, failed dispatch, and callback ordering checks. These source-defined cases cover typed observations, with native build and run verification pending on the matched seventeen-suite inputs.

### Historical four-suite evidence

| Executable | Root and engine revisions | Linux receipt scope |
| --- | --- | --- |
| `egp-world-runtime` | Root `39e20a6766262f9624db6de1a423541b1439fdd8`, engine `66870ecf23ed99187cf8e9b15c03a389661262f5` | 16 compiled units, with `runtime`, `history`, `component_snapshot` and `presentation`. |
| `egp-world-runtime-tags` | Root `e8d7468dbbe218e3454a3f50d5931a26cf6bc580`, engine `cf366add6d0588a8b19c8f35ee92408fe42a7229` | 12 direct and 2 archived units, with tag startup, restore, capture and retirement. |

Both historical roots pin GDE `e1002b81cb30532a1c82578c95a908f4df1e7415`. Each receipt applies to its own four-suite input set. The five-suite declarations require a fresh native receipt for each measured target and revision.

## Scope

These standalone fixtures cover their named native, in-memory cases. This document records source-defined expectations. Any unrun target remains unverified, and one executable's receipt does not qualify another. Native editor and template launch, the legacy graph, rendering, disk durability, physics parity and performance require separate verification. See the [0A integration order](../../../Plan/EGP-Technical-Specification.md#8--integration-order-and-release-evidence).
