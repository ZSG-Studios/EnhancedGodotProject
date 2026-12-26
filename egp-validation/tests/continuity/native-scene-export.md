# Native scene export continuity

**Case** `r0-successor.export-native-scene` · **Gates** R5–R6 · **Status** local scene contract only, successor proof pending.

The input is the locally authored [scene](../../addon-scene-export-check/main.tscn) selected by [project.godot](../../addon-scene-export-check/project.godot). The baseline is root `83e2c76c19d00b7154dda4cd055423f051367cf4`, engine `ecf906306`, GDE `e1002b81c`. The scene has no script, external resource declaration or authored task children. Use the native equivalent of the same two-node graph and embedded resource references in an explicit fixture entry. The replacements below define test data roles. Their eventual public type and field names remain to be chosen.

| Authored record | Exact local expectation | Allowable typed replacement |
| --- | --- | --- |
| `project.godot:4–6` | Project name `AddonSceneExportCheck`. Default entry `res://main.tscn`. | Fixture and entry IDs in the explicit target manifest select precisely this graph. Preserve the mapping to the named source. |
| `main.tscn:8` | A single root scene node named `Game`, type `Node`. | Native scene root, retaining name and root identity. |
| `main.tscn:10–11` | Direct child `Player`, type `BTPlayer`, parent `.`. Its `behavior_tree` property references subresource `tree`. | Native behavior player role on the direct child, with a typed reference to the fixture's tree. |
| `main.tscn:5–6` | Embedded `BehaviorTree` with local ID `tree`. Its `root_task` references the `seq` object. | Native tree record with a resolved, nonnull typed root-task reference to the same local sequence record. |
| `main.tscn:3` | Embedded `BTSequence` with local ID `seq`. No children or overrides are authored. | Native sequence task with an empty authored child list and no fixture-specific overrides. |

## Inputs and evidence

Retain the original scene, descriptor, preset and harness identities. Their baseline Git blobs are `670d8c515048cb8c95933b35776c53e95aad39b5`, `5103cd27ff085896145ac0a2d1e9fc8082ab224f`, `0828678c701cf9ddabd99f83987a853e9fb73224` and `1141d56be64d2f99492e03d8cda5a146454ae5ab` respectively. The preset documents Linux x86_64 and Windows Desktop x86_64. The original matrix covers debug and release on each host. The successor consumes a trusted native scene and explicit target manifest from the same fixture revision. Preserve input digests before and after processing, the target and entry IDs, the local output identity, and the ordered structure/property assertions. Keep runtime logs tied to the exact output and target. Keep the original scene byte-for-byte intact.

For the future local runtime check, load the emitted entry through the native runtime's own scene interface and materialize it. Record the observed root and child names and roles, parent link, resource roles and reference identities. Assert that following Player's tree resolves to the authored tree and following that tree's root task resolves to the empty sequence. Fail on wrong entry or type, missing node, misplaced child, unresolved or substituted reference, extra authored children, source drift, load diagnostics, or unsuccessful exit. Measure the authored or serialized graph separately from any runtime-created internal children. Retain runtime structural observations for both intended modes on each qualified target.

The original `run.py:32–39,60–76,89–91` checks zero stage exit status, reported error lines, unchanged source scene and a bounded headless startup. It has no direct loaded-graph assertion or observed service result. Even a clean process start leaves node types and references unproven. This fixture specifies no task execution result, default behavior-player configuration, mask of internal runtime children, or visual output. The replacement role names and IDs, native emitter entrypoint, local runtime inspection hook and per-target evidence are pending. A structural probe is one piece of R5–R6 evidence and does not establish legacy retirement.
