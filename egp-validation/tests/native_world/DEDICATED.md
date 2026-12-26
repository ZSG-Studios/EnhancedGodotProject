# Native dedicated World diagnostic

`egp-world-dedicated` is a finite console diagnostic. One invocation uses the real document draft, Standalone and WorldRuntime to run a small in-memory simulation with one worker and again with two workers. It takes no arguments.

## Build and run on each native host

Use a fresh checkout of the committed integration root and its recorded child revisions, the repository's pinned xmake, and a native C++23 toolchain. Before running these commands, the root's `EGP_NATIVE_WORLD_ONLY=1` branch must include `egp-tools/xmake/native_world_dedicated.lua`, and the engine revision must contain all of its sources. Check the actual source and discovery output. A graph file in the working tree alone does not make the target available.

Run from the integration root, in the matching native build environment. Use a fresh output directory for each revision and host. Keep the profile enabled through configure, discovery, build and run. Each shell block stops on a failed command or a missing target.

### Windows x64 with MSVC (PowerShell)

```powershell
$env:EGP_NATIVE_WORLD_ONLY = "1"
$revision = git rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw "Cannot identify root revision" }
$out = Join-Path $PWD ".egp-data/N1/dedicated/$revision/windows-x64-debug"
$env:XMAKE_CONFIGDIR = "$out/config"
$env:XMAKE_GLOBALDIR = "$out/global"

xmake f -p windows -a x64 -m debug -o "$out/build" --ccache=n
if ($LASTEXITCODE -ne 0) { throw "Dedicated configuration failed" }
$targets = xmake show -l targets
if ($LASTEXITCODE -ne 0 -or ($targets -join "`n") -notmatch '(?<![\w-])egp-world-dedicated(?![\w-])') {
    throw "Dedicated target discovery failed"
}
xmake build -v egp-world-dedicated
if ($LASTEXITCODE -ne 0) { throw "Dedicated build failed" }
xmake run egp-world-dedicated
if ($LASTEXITCODE -ne 0) { throw "Dedicated run failed" }
```

### Linux x86_64 (Bash)

```bash
set -e
export EGP_NATIVE_WORLD_ONLY=1
revision="$(git rev-parse HEAD)"
out="$PWD/.egp-data/N1/dedicated/$revision/linux-x86_64-debug"
export XMAKE_CONFIGDIR="$out/config"
export XMAKE_GLOBALDIR="$out/global"

xmake f -p linux -a x86_64 -m debug -o "$out/build" --ccache=n
targets="$(xmake show -l targets)"
printf '%s\n' "$targets" | grep -E '(^|[^[:alnum:]_-])egp-world-dedicated([^[:alnum:]_-]|$)'
xmake build -v egp-world-dedicated
xmake run egp-world-dedicated
```

For a release check, use `release` in both the output directory name and the `-m` argument.

## Expected behavior

The draft seeds root 1 at `(2, 0, 0)` and child 2 at local `(0, 3, 0)`. Each run detaches, reattaches, and detaches the child again while preserving its world position `(2, 3, 0)`. The first advance of 35 duration units schedules three ticks and completes two, leaving one outstanding and a remainder of five. Advancing by zero drains the third tick and preserves that remainder. The journal must contain two creates followed by the three reparents in order.

The two publish jobs must each observe all three snapshots from real worker threads. The one-worker run must report the same worker in both observation slots. The two-worker run must report distinct workers. The attached and detached hashes must differ, each corresponding hash must match across worker counts, and stop must clear the live World and outcome and reject further advance.

Require exactly one success line from the program on stdout, no stderr diagnostics, and exit 0. For the reviewed source, this line is derived from the two expected snapshots and the logical hash encoding:

```text
egp_dedicated: PASS workers=1,2 ticks=3 events=5 attached_hash=16180205643963960364 detached_hash=14307358645761527389
```

Record stdout and stderr separately from xmake's own output. Compare both printed logical hashes across Windows and Linux at matching source revisions. Confirm the executable path from the verbose link step and record its SHA-256 and dynamic imports. Capture the root and child revisions, platform, mode, toolchain, commands and statuses. A receipt from another World target does not qualify this executable.

## Failure signals

| Program exit | Stderr |
| --- | --- |
| 1 | `egp_dedicated: FAIL workers=<1 or 2> stage=<stage>`. Stages are `scene`, `start`, `initial-batch`, `batch-limit`, `drain`, `outcome`, `workers`, and `shutdown`. Both worker runs are attempted after an ordinary check failure. |
| 2 | `egp_dedicated: FAIL stage=worker-parity`. Both runs reached their outcomes, but at least one corresponding hash differed. |
| 3 | `egp_dedicated: FAIL stage=unexpected-exception`. An exception escaped a run. |

The table gives executable exit codes. If the xmake wrapper reports only a generic failure, use its stderr and capture the program's native exit from the same linked executable for exact diagnosis. Abort verification on a failed build, unresolved input, timeout, crash or missing diagnostic.

## Dependencies and limits

The graph compiles `dedicated_main.cpp` plus `standalone`, `documents`, `world_runtime`, `world`, `scheduler`, `fixed_step`, `lifecycle`, `system_graph`, `type_registry`, and `component_store`. Check C++23 and exception support in verbose output. Expect Windows `MDd` in debug or `MD` in release, with the graph's MSVC flags, and Linux `-pthread` for compile and link. The source graph uses the host C/C++ and thread runtime and has no product target or package dependency.

This qualifies only the finite, in-memory native diagnostic on the host where it ran. Editor launch, rendering, managed or GDE startup, network service, storage durability, and long-running performance require separate evidence.
