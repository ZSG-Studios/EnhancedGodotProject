# Isolated Windows xmake runs

Use the existing strict SSH configuration and an explicitly handed-off source
workspace. Every new stage is a content-addressed physical source snapshot;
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
`egp_remote_addon_clearance`. Jobs are bounded to one or two. Logs retain the
remote wrapper PID, command, stdout/stderr paths and final exit. No automatic
chat dispatch, runtime/game launch, installation, or publication is performed.
