# Native World 0A fixture

`egp-world-headless` runs the native World and Scheduler from a standalone C++23 executable. The root xmake entry point selects this graph when `EGP_NATIVE_WORLD_ONLY=1` and returns before loading the normal product graph. Keep that variable set for configuration, target discovery, build and run.

## Clean build and run

Use a fresh checkout of the committed inputs in each matching native build environment. Run from the integration root, with the repository's pinned xmake 3.1.3 and a C++23 toolchain on `PATH`. A minimal checkout contains the root `xmake.lua`, `egp-tools/xmake/native_world.lua`, `egp-engine/core/egp_world/{world,scheduler}.{h,cpp}`, this fixture's `main.cpp` and any fixture-local headers it includes.

Use a dedicated shell and a fresh output root under `.egp-data` for each run. Run the commands in order and stop at the first failure. Before building, confirm that discovery lists only `egp-world` and `egp-world-headless`. Both targets are opt-in, and building the executable pulls in the static library. For a release run, use `release` in the output root and in `-m release`.

### Windows x64 with MSVC (PowerShell)

```powershell
$env:EGP_NATIVE_WORLD_ONLY = "1"
$out = Join-Path $PWD ".egp-data/0A/windows-x64-debug"
$env:XMAKE_CONFIGDIR = "$out/config"
$env:XMAKE_GLOBALDIR = "$out/global"
xmake f -p windows -a x64 -m debug -o "$out/build" --ccache=n
xmake show -l targets
xmake build -v egp-world-headless
xmake run egp-world-headless
```

### Linux x86_64 (Bash)

```bash
export EGP_NATIVE_WORLD_ONLY=1
out="$PWD/.egp-data/0A/linux-x86_64-debug"
export XMAKE_CONFIGDIR="$out/config"
export XMAKE_GLOBALDIR="$out/global"
xmake f -p linux -a x86_64 -m debug -o "$out/build" --ccache=n
xmake show -l targets
xmake build -v egp-world-headless
xmake run egp-world-headless
```

The verbose build should compile `world.cpp` and `scheduler.cpp` into static `egp-world`, then link it with `main.cpp` into `egp-world-headless`. The graph uses the host C++ and threading runtimes (`MDd` in Windows debug, `MD` in Windows release, and `-pthread` for Linux compilation and linking). Inspect the actual link command and executable imports to verify that dependency boundary. Confirm the effective build directory and executable path before hashing the artifact. The root places binaries at `<builddir>/<platform>/<arch>/<mode>/bin`, with the `.exe` suffix on Windows.

## Expected result

The executable takes no arguments. A passing run exits 0 and prints the following line with no error diagnostics.

```text
native_world: world and scheduler checks passed
```

A failed assertion prints `native_world: <failed check>` to standard error and exits 1. Preserve that diagnostic with the exit status. A configure or build failure, a run with errors, or a missing run leaves this fixture unverified on that host.

The fixture checks translation through a parent, cycle rejection without changes to the snapshot, hash, epoch or journal, and detachment preserving world translation. It exercises slot reuse and generation exhaustion, stale and foreign handles, and invalid in-memory snapshots. An unordered restore preserves the logical state and stable IDs under a fresh epoch, which invalidates old handles. The final snapshot has two root entities, ID 2 at `(2, 3, 0)` and ID 3 at `(0, 0, 0)`.

The scheduler replays the trace with one and two actual worker threads. It checks phase visibility, ordered command application, cycle rejection, equal snapshots and logical hashes, and the same ordered six-event journal. A successful stop joins all started workers. A second stop leaves those counts unchanged, and work submitted after stop is rejected before dispatch. The success line summarizes these assertions. The fixture compares journals and state hashes internally.

Record the root and engine commits, platform, mode and toolchain, commands and exit statuses, diagnostic counts, and the SHA-256 of the executable actually run. Evaluate the fixture on each native host independently.

## Scope

This fixture covers a translation-only World, in-memory restore and scheduler behavior for the tested traces. It runs without the editor, rendering, content loading, database, GDE or the managed host. Native editor and template launch, exclusion of World sources from the legacy build, GPU behavior, disk durability, physics parity and performance require separate verification. See the [0A integration order](../../../Plan/EGP-Technical-Specification.md#8--integration-order-and-release-evidence) for the wider gates.
