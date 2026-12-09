# Central Windows and Fedora WSL2 xmake runs

This directory is the maintainers' own remote build client and broker. It is published for reference. The host alias and roots are settings with the maintainers' values as defaults (see [Host and root settings](#host-and-root-settings)); the broker, launcher and server-side helpers are pinned to that deployment and are not a general-purpose service.

New builds use `egp-server xmake --platform windows|linux -- <xmake argv>`
through the qualified default graph, or an explicitly coordinator-qualified frozen
request. The legacy `windows.py configure/build` and `egp-remote-configure/build`
entrypoints fail before any source/output write. The capped `windows_resource.py`
scheduler refuses new init/top/exec launches; read-only finish remains available.
These refusals prevent capped builds, pre-lock input replacement and stale
external-engine source admission. Preserve existing runs and collect them with
their original frozen controllers; no aliases, loaded scripts or releases change.

`run` and `xmake` do not hold an SSH session while a job runs. After launch they poll with one short
connection every 15 seconds and return as soon as the job is terminal. A poll that fails or times out is
retried; after 40 consecutive failures the command stops and the run is collected later with `collect`.

All Windows and Linux builds/headless CPU tests run on the build host (32 logical CPUs).
Windows executes natively on NTFS; Linux uses the separate clean Fedora WSL2
ext4 workspace. Local development/Git stays on the developer workstation; physical Linux GPU
execution stays here and Windows GPU stays on the Windows GPU host. No local build
or headless fallback is permitted. Preserve already launched jobs to safe boundaries.

Git sync pins exact commits and explicit dirty overlays; builds consume immutable
server snapshots and keep separate OS caches/output. The OS manages the shared
Windows/WSL capacity; new launches impose no application admission holds.
Automatic checks/staging never reset source, replace loaded artifacts or reboot.
The current setup/readiness and provisioning owner are recorded in
the configured build-host contract; distro readiness is not implied by this guide.

The Windows GPU host is GPU-test-only: receive immutable, hash-verified server-built
PE/PDB files, matching SDK/addons and their receipts for Vulkan Forward+ execution. Do not
compile, rebuild, bootstrap tools or compile test/guard helpers on the laptop.
Use the existing qualified GPU runner with socket-free/NoFocus and cleanup gates;
a missing helper must be produced on the build host and transferred as an artifact.

Use the existing strict SSH configuration for the build host and an explicitly
handed-off source workspace. Every new stage is a content-addressed physical source snapshot;
the original engine checkout is verified against the earlier handoff manifest
and remains unchanged. Transport hashes establish byte integrity, not Git or
release provenance. The original source receipt remains required for engine
runs. Neither staging nor compilation creates an xmake service.

The retained legacy `windows.py` supports `inventory`, `stage`, and `collect`.
Its `configure` and `build` names remain parser-compatible refusal boundaries.
Mutable staging/bootstrap actions require the build host; the Windows GPU host remains
GPU-only.
`bootstrap` is only for the initial pinned, isolated tool setup. Do not repeat
it for an already verified executable. Pass `--remote-workspace`,
`--output-root`, `--profile`, and the inventoried `--remote-python` path.
Generated output, compiler caches/temp files and configuration stay below the
output root's `.egp-data`. Existing download/tool inputs remain in the original
workspace cache. The profile table describes retained staging metadata and historical
target coverage; new configure/build calls use the qualified dispatcher above.

`update_helper.py` and `wsl-bootstrap-egp.sh` pin .NET SDK 11.0.101 and runtime 11.0.1. Copies of them that were
installed on the build host before that change still pin 11.0.100; replace those copies before the next use.

Profiles have different source guarantees:

| Profile | Captured inputs | Historical target coverage |
| --- | --- | --- |
| `engine` | Engine graph/generators, shared tool/recipe code; existing engine source hash-verified separately | Native engine, contract, generator and vendor object targets |
| `validation` | Shared helpers, Glaze fixtures and exact vendor headers | `egp-test-glaze`, `egp-test-glaze-formats` |
| `root` | All root lane graphs, all first-party module definitions, packaging helpers | Configuration/help and native engine; no implied addon/SDK source or output readiness |
| `base` | Root graph plus explicitly cleared physical addon/vendor source roots | Source staging only until GDE/managed callbacks support the chosen external output root; native engine remains available |

For full addon staging, `--addon-clearance` must name a coordinator-relayed JSON
receipt from an owner safe boundary. It contains `coordinator: "EGP-Coordinator"`,
`safe_boundary: true`, explicit `paths` beneath `egp-gde`, and explicit `targets`.
No clearance is inferred. Git metadata, game assets, generated binaries and
build/cache folders are never captured. The clearance must cover all transitive
vendor and managed inputs; a successful transfer is not build acceptance.

Archives are made from single-read captured bytes and checked against hashes of
those bytes. Concurrent source changes abort capture. ZIP entries, hashes and
file sets are checked before publishing an immutable source profile. Existing
snapshot changes fail without repairing or replacing it. A build pins the
selected snapshot rather than following a mutable source pointer.

The xmake `egp-remote-*` entrypoints forward `egp_remote_output_root`,
`egp_remote_profile`, `egp_remote_target`, `egp_remote_python`, and optional
`egp_remote_addon_clearance`. `egp_remote_jobs` defaults to `auto`: the matching
remote controller resolves the build server's native logical-CPU count (32), subject
to its supported host/capacity checks. An explicit supported count remains an
override. Existing configurations retain saved values; configure
`--egp_remote_jobs=auto` to replace a previous saved job count. Do not use the
caller's CPU count as a proxy for a remote host.

New server builds expose all 32 logical CPUs and OS-available RAM without
application memory caps, synthetic reservations or memory-based compiler
throttling. Report actual OS/WSL ceilings separately. The preserved legacy
helper implementations and historical receipts do not authorize new launches.

Logs retain the resolved job count, remote wrapper PID, command, stdout/stderr
paths and final exit. No automatic chat dispatch, runtime/game launch,
installation, or publication is performed.

## Focused regression entrypoint

Freeze the candidate and run `python -I -B egp-tools/xmake/remote/tests/run_audit_regressions.py --case dispatcher|windows|linux|source|all` on the build host. The runner rejects other hosts. For Fedora `source` or `all`, provide `--predecessor-transport <frozen-original-source_transport.py>`; `--scratch` optionally selects a new assigned source-sync namespace. This checks custody/path/timeout/refusal boundaries and never builds an engine or activates a release. Actual disposable Job/controller probes are retained with the repair evidence and remain required when those boundaries change.

## Deep residual cases

The maintained runner also accepts `--case updater` on native build-host Windows with explicit `--updater-helper`, `--updater-helper-sha256` and a new `--scratch`. The helper must be an immutable ROOT-only derivative bound to that isolated scratch stage; synthetic payloads are never installed. This checks the real worker, errors, reuse and bounded suspension/timeout followed by natural completion. It does not simulate a network timeout.

For the source case, `--source-assembly --scratch <new-cases>` enables real CAS assembly only inside a prepared private mount namespace with a matching isolation marker. The test refuses an unisolated CAS. The frozen namespace harness and before/after isolation evidence are retained under the pipeline deep-pass report. Never bind or replace production CAS globally.

The `updater-client` case requires explicit frozen client/helper paths and SHA256 values (`--updater-client`, `--updater-client-sha256`, `--updater-helper`, `--updater-helper-sha256`) plus a new `--scratch`. It exercises the production caller/helper/worker through an explicit server-local transport adapter; it does not claim a real SSH timeout. The `collect` case requires `--collect-predecessor`, immutable `--collect-artifacts` and a new `--scratch`, with optional `--collect-client`; it reuses raw historical receipts and never submits an old broker job. These explicit-input residual cases are separate from `all`.

The two specific updater residual cases are explicit-input source controls: `updater-control-residual` needs `--updater-helper`, `--updater-helper-sha256` and new `--scratch`; `updater-cache-residual` needs `--residual-predecessor` and new `--scratch`, with optional `--updater-client`. Keep its qualified helper/manifest beside that client. These execute the actual Python APIs with declared transport failures and filesystem controls, not real SSH loss or a newly installed updater worker. Their source-only successor does not replace the approved immutable preview02 client/helper packet or its defaults. Required defaults stay strict; optional cache errors are advisory.

## Host and root settings

The client reads three optional environment variables. Their defaults are the maintainers' build host, so an existing setup needs no change.

| Variable | Default | Meaning |
| --- | --- | --- |
| `EGP_REMOTE_HOST` | `dev-server` | SSH-config alias of the build host. It also selects the default SSH config, `~/.ssh/<host>/ssh_config`, and is the host the legacy staging guard in `windows.py` requires. |
| `EGP_REMOTE_WINDOWS_ROOT` | `C:/DevBuild` | Root of the Windows pipeline, source and output trees. |
| `EGP_REMOTE_LINUX_ROOT` | `/srv/devbuild` | Root of the Linux source and output trees. |

The pinned broker on the server enforces its own roots. A non-default root therefore also needs a broker deployed and pinned for that root.
