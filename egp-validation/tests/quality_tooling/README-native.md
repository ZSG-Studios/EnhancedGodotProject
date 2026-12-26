# Opt-in native source suite

Run this source-only suite from the **integration Git root of the assigned isolated checkout**, the directory containing `xmake.lua`, `egp-engine/` and `egp-validation/`. Use the approved native Linux x86_64 or Windows x64 environment with its admitted `host.json`. Set the working directory to the same absolute path supplied as `<SOURCE>`. The quality runner also sets its child working directory to `<SOURCE>`.

Use an absolute path to native CPython 3.13 with its standard library and put Git on `PATH`. Use a clean, reviewed root commit and its exact child and nested gitlinks. Keep every live test input in the checkout, including the engine planner, source generators and World graph, the root World drivers and fixtures, and the rendering and continuity inputs. The scroll tests also read baseline Git objects from the root repository at `83e2c76c19d00b7154dda4cd055423f051367cf4` and from `egp-engine` at `ecf906306ff94958aaf7e70481b09f51c37fbf46`. Have the required trees and blobs locally before running. The suite disables Git lazy fetching. A shallow or partial checkout can be missing required objects even when its current files are present. No editor, compiler, xmake, runtime binaries or artifact inputs are required for this source check.

## Verify the checkout and suite identity

At the assigned source root, record the root commit and its engine and GDE gitlinks, then compare them with the physical child commits. Check nested gitlinks and the root and child worktrees before running.

```text
git rev-parse --show-toplevel HEAD HEAD:egp-engine HEAD:egp-gde
git -C egp-engine rev-parse HEAD
git -C egp-gde rev-parse HEAD
git submodule status --recursive
git status --short
git -C egp-engine status --short
git -C egp-gde status --short
```

Use the exact reviewed tuple. An uninitialized or mismatched child, a missing source or baseline object, or changes to the checked inputs leave the run incomplete. The 69-case worktree reference used root `a7bb5219b6f47000a115b6a3df71139321a4f5b5`, engine `036ca9b590e3be49007752a799f91e8659ecc74f` and GDE `e1002b81cb30532a1c82578c95a908f4df1e7415`, plus then-uncommitted inputs. Those commit IDs alone cannot reproduce that worktree run. Use the integration commit containing the matching source suite and reviewed dependencies when repeating it on a clean checkout.

| Scope | Cases | Identity |
| --- | ---: | --- |
| Registered N0 source aggregate | 34 | `test_n0_suite.py` and its explicit `REGISTERED` entries |
| Native source aggregate reference | 69 | `test_native_source_suite.py` and its ten explicit `MODULES` |
| Later additions | Per reviewed pin | Record their actual module and case IDs. Discovery alone does not establish execution. |

The 69-case module counts were World graph 3, driver contracts 5, World receipts 15, shader captures 3, render passes 6, shadow scene 3, scroll continuity 7, native generator 11, native profiles 9 and native core inputs 7. Keep the N0 and native source ID sets disjoint. Use the reviewed case inventory for each successor tuple.

## Create the private run selection

Choose an absolute generated data directory named `.egp-data` admitted by the same host descriptor. Save the following JSON as `<REGISTRY>` under that generated directory. Save it as UTF-8 without a BOM. Use a fresh absolute `<OUTPUT>` directory below `<DATA>`. The ID `native-source-suite` exists only in this one-entry override, separate from the shared registry and the N0 selection.

```json
{
  "schema": 1,
  "entries": [
    {
      "id": "native-source-suite",
      "owner": "EGP-VALIDATION",
      "kind": "source-check",
      "platforms": ["linux", "windows"],
      "argv": ["{python}", "-B", "{source}/egp-validation/tests/quality_tooling/test_native_source_suite.py"],
      "inputs": [
        "xmake.lua",
        "egp-tools/xmake/native_profiles.lua",
        "egp-tools/xmake/dependencies/inventory.json",
        "egp-engine/version.py",
        "egp-engine/core/core_builders.py",
        "egp-engine/xmake/graph.lua",
        "egp-engine/xmake/generate.py",
        "egp-engine/xmake/native_profiles.lua",
        "egp-engine/xmake/native_module_graph.lua",
        "egp-engine/xmake/native_service_profiles.lua",
        "egp-engine/xmake/native_generate.py",
        "egp-engine/xmake/native_core_inputs.py",
        "egp-tools/xmake/native_world_mutations.lua",
        "egp-tools/xmake/native_world_observers.lua",
        "egp-validation/tests/native_world/mutations.cpp",
        "egp-validation/tests/native_world/observers.cpp",
        "egp-validation/tests/native_world/structural_cases.h",
        "egp-validation/tests/native_world/timer_cases.h",
        "egp-validation/tests/native_world/change_stream_cases.h",
        "egp-validation/tests/native_world/scene_operation_cases.h",
        "egp-validation/tests/native_world/read_frame_cases.h",
        "egp-validation/tests/native_world/component_validation_cases.h",
        "egp-validation/tests/host_identity.py",
        "egp-validation/tests/quality_registry.json",
        "egp-validation/tests/quality_tooling/test_native_source_suite.py",
        "egp-validation/tests/quality_tooling/test_n0_suite.py",
        "egp-validation/tests/quality_tooling/test_native_world_graph.py",
        "egp-validation/tests/quality_tooling/test_world_driver_contracts.py",
        "egp-validation/tests/quality_tooling/test_world_receipts.py",
        "egp-validation/tests/quality_tooling/world_receipts.py",
        "egp-validation/tests/quality_tooling/n0_comparison.py",
        "egp-validation/tests/quality_tooling/test_shader_capture_cases.py",
        "egp-validation/tests/quality_tooling/test_render_passes.py",
        "egp-validation/tests/quality_tooling/test_shadow_scene.py",
        "egp-validation/tests/quality_tooling/test_scroll_continuity.py",
        "egp-validation/tests/quality_tooling/test_continuity.py",
        "egp-validation/tests/quality_tooling/test_native_generate.py",
        "egp-validation/tests/quality_tooling/test_native_profiles.py",
        "egp-validation/tests/quality_tooling/test_native_core_inputs.py",
        "egp-validation/tests/continuity/shader-capture-cases.tsv",
        "egp-validation/tests/continuity/shader-producers.tsv",
        "egp-validation/tests/continuity/visual-traces.tsv",
        "egp-validation/tests/continuity/render-passes.tsv",
        "egp-validation/tests/continuity/shadow-cases.tsv",
        "egp-validation/tests/continuity/scroll-interactions.tsv",
        "egp-validation/tests/continuity/fixtures.tsv",
        "egp-validation/tests/continuity/associated.tsv",
        "egp-validation/tests/continuity/replacements.tsv",
        "egp-validation/tests/continuity/quality-map.tsv",
        "egp-validation/tests/rendering/forward_shadow.tscn"
      ],
      "requirements": {"tools": ["python"], "artifacts": []},
      "env": {"GIT_NO_LAZY_FETCH": "1"}
    }
  ]
}
```

The runner hashes the files listed above, the selected interpreter, the executor and the registry override. The reviewed clean Git tuple identifies the remaining dynamically enumerated inputs, including World graph fragments and their sources, engine modules, render sources and fixture project files. Record that tuple with the receipt. The override's hashes alone cannot identify those files or the historical Git objects.

## Execute and check the receipt

Use the following one command from `<SOURCE>`. In Windows PowerShell use the call operator `&` before the quoted interpreter path. All substituted paths are absolute.

```text
"<PYTHON>" -B egp-validation/tests/run_quality_registry.py --source-root "<SOURCE>" --data-root "<DATA>" --host "<HOST_JSON>" --registry "<REGISTRY>" --output "<OUTPUT>" --select native-source-suite
```

Require runner exit 0 and `<OUTPUT>/result.json` with `state=PASS`, `selected=["native-source-suite"]`, `executed=1`, and `failed=0`. The result row must identify the same source-check ID, report a started process and child exit 0, and contain no positive skip count or changed inputs. The one executed item is the aggregate process.

Check `<OUTPUT>/native-source-suite/process.log` for the aggregate summary. For the 69-case reference, require `10/10 modules passed, 69 cases started, 0 module preflight errors`. Compare the fully qualified case IDs in the verbose starts with the reviewed inventory. Require every expected ID exactly once, zero N0 IDs, zero skips, and no missing-path or import diagnostics. The runner can reject a missing declared path before creating a receipt. The child can also report `PREFLIGHT ERROR` and zero starts for a missing module while independent siblings still run. Either outcome leaves the aggregate incomplete.

Keep the receipt and process log with the Python version, full Git tuple, registry override hash and aggregate source hash. The shared quality registry keeps its own identity and selection. This job establishes source regression evidence. World execution, rendering and product acceptance require their own native runs.
