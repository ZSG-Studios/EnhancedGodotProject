# Isolated Windows xmake runs

Use a dedicated WindowsServer host for all Windows builds and headless CPU
tests, including engine/vendor/SDK/addon/template/export/test/guard-helper
compilation and imports/network/package-runtime fixtures. Windows desktop hosts
are GPU-test-only: transfer immutable, hash-verified server-built PE/PDB files,
matching runtime/addons and prebuilt GPU guards. A missing helper must be built
on the server. Keep desktop GPU runs socket-free/NoFocus with strict cleanup.
Local Linux native builds/tests stay on Linux.

Use an explicit strict SSH configuration for the build server and a handed-off
source workspace. Every new stage is a content-addressed physical source snapshot;
the original engine checkout is verified against the earlier handoff manifest
and remains unchanged. Transport hashes establish byte integrity, not Git or
release provenance. The original source receipt remains required for engine
runs. Neither staging nor compilation creates an xmake service.

`windows.py` accepts `inventory`, `stage`, `configure`, `build`, and `collect`.
`bootstrap` is only for the initial pinned, isolated tool setup. Do not repeat
it for an already verified executable. Pass `--remote-workspace`,
`--output-root`, `--profile`, and the inventoried `--remote-python` path.
Generated output, compiler caches/temp files and configuration stay below the
output root's `.egp-data`. Existing download/tool inputs remain in the original
workspace cache. `configure` evaluates actual target directories and fails if
they escape the selected output root.

Profiles have different source guarantees:

| Profile | Captured inputs | Supported build targets |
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
`egp_remote_addon_clearance`. `egp_remote_jobs` defaults to `auto`: native
read-only CIM resolves the remote logical-CPU count, never the caller's count.
Supported explicit counts are 1..32; values above 16 require an actual capable
WindowsServer product type. An unsupported automatic capacity fails rather than
silently clamping it. Existing configurations retain saved overrides; set
`--egp_remote_jobs=auto` to replace an older saved value.

Remote `configure` and `build` forward `--memory-admission` to the matching
controller/resource helper. It verifies a run-local Job Object tree cap and
admits compilers using live host headroom, measured demand and outstanding
reservations. Reserve at least max(2 GiB, 10% of physical RAM), keep links serial,
and avoid nested all-core vendor fanout. Stage the matching controller and helper
together; a scheduler count alone does not enforce memory limits. Inventory,
bootstrap, stage and collect do not acquire build memory admission.

The direct controller also accepts `--memory-admission`, `--engine-tests` for an
explicit isolated editor test variant, and `--link-symbols` for link-only full PDB
output without a source `/Zi` rebuild. These do not qualify tests or GPU execution.
Logs retain resolved capacity, remote wrapper PID, commands, stdout/stderr and
exit status. No automatic chat dispatch, runtime/game launch, live installation
or publication is performed.
