# GDE exact-member coverage

The matrix runner executes scenarios. The existing matrix QC verifies the required seeds, modes, repeats, and cleanup. The exact-member gate checks that loaded APIs, source declarations, and installed managed metadata have behavioral evidence. A passing scenario does not automatically verify every API it touches.

From the workspace root, use PowerShell 7.2 or later and ripgrep to generate the inventory into ignored storage. Use a [prepared validation project](../egp-validation/README.md) with the matching EGP build and the addons selected for validation. After import, run the editor with `--headless --path <disposable-project> --dump-extension-api` from that project directory. Use the resulting `extension_api.json` as the ClassDB inventory. The gate and triage resolve canonical fixture scenes in the validation overlay and installed addons in the game project.

```powershell
$qc = '.egp-data/tests/coverage-qc'
New-Item -ItemType Directory -Force $qc | Out-Null
./egp-tools/export-gde-api-inventory.ps1 -OutputPath "$qc/exact-inventory.json"
./egp-tools/check-gde-coverage.ps1 `
    -InventoryPath "$qc/exact-inventory.json" `
    -RuntimeApiPath '<disposable-project>/extension_api.json' `
    -SummaryPath @('<matrix-run>/summary.json') `
    -EvidencePath "$qc/member-evidence.json" `
    -OutputPath "$qc/exact-ledger.json"
```

`supported` is the default profile and includes optional addons. `-Profile base` marks optional rows out of profile. The catalog assigns each module a fixture and records known limits. Required matrix cases need passes in all three modes. Skip results contribute no pass. DuckDB uses its standalone C# fixture. A module source directory or manifest alone does not establish that a native addon loaded.

## Evidence format

Version 1 evidence has a `claims` array. Each claim uses the complete `id` from the generated ledger, `status` of `verified` or `unsupported`, and a specific `reason`. A verified claim also supplies `log` relative to the evidence file, the log's `sha256`, the inventoried file's current `source_sha256`, the exact `[PASS] ` assertion line, and a `completion` line. Use the runner's exact result marker for matrix evidence and the suite's successful footer for standalone evidence. Keep archived stdout in the same relative layout as its summary. A reviewed alternate scenario may be named with `case` when it appears in the module catalog. Supply `fixture` relative to the evidence file and `fixture_sha256` to bind the claim to the reviewed test source. The matrix completion marker must match the recorded summary role, seed, run ID, mode, and assertion count. List unsupported behavior only where the module contract establishes the limitation. Missing evidence remains a gap.

The ledger distinguishes C# source overloads, managed PE members, native registration sites, and ClassDB member signatures. The source and metadata inventories include generated wrappers, installed copies of first-party wrappers, pinned Friflo source, and installed upstream managed libraries. Counts are coverage records and several records can describe the same behavior. Source and assembly hashes detect a stale claim after its input changes. Keep the actual engine, SDK, addon binary, source and build hashes with the run artifacts to establish provenance. The gate cannot infer provenance or test semantics from a text assertion. Native registration sites use diagnostic line numbers, so regenerate and review claims after source moves.

A nonzero exit means coverage is incomplete or evidence is inconsistent. Generated inventories, ledgers and logs stay under ignored `.egp-data`.


Use `-RequireRuntimeBinary` for evidence sets that pin the tested native DLL. Each verified claim must then supply `runtime_binary` relative to its evidence file and `runtime_binary_sha256`. Preserve separate Debug and Release evidence sets. A scratch manifest or editor feature-slot DLL copy should be verified against the native build output. A loaded Release DLL does not establish that an exported Release game works.

Use `-EvidenceManifestPath` to supply reviewed fixture registrations from isolated owner runs. Registrations with the same ID must agree on scene and optional status. An alternate run can supply exact-member proof, but it does not add the fixture to the production matrix. Keep it separate until the matrix owner integrates it.

Run `export-gde-coverage-triage.ps1 -LedgerPath <exact-ledger.json> -OutputPath <triage.json>` to break down gaps by ClassDB surface, native registration declaration, managed source, and installed managed metadata. It also lists installed manifests, registered scene paths, supplemental scenes and native CTest declarations. Those listings are inventory and do not imply runtime behavioral coverage.

## Managed PE evidence

Use `check-gde-managed-pe-evidence.ps1 -AssemblyPath <assembly.dll> -TypeName <qualified-type>` to list exact public method signature blobs and tokens. Its verify mode accepts `-ClaimsPath` and `-OutputPath` for a version 1 claim file.

The claim binds a method and exact PE signature to the assertion fixture hash, runtime log hash, assembly digest, and an `EGP_MANAGED_ASSEMBLY` line emitted before the assertion in that run. The line includes the qualified type, assembly name, MVID, SHA-256, filename and provenance. A clean completion must follow the assertion. Document the source-to-assertion mapping in the claim reason.

Use scope `project-managed` when the wrapper is compiled into the fixture or game assembly. Godot can load these assemblies from a stream and leave `Assembly.Location` empty. The isolated trace then reports the loaded MVID and checks the matching project output with provenance `project-file`. That evidence describes the measured project build. Scope `installed-addon` also requires direct `location` provenance and an identical installed managed addon DLL under the workspace. A project assembly, source declaration, or native DLL cannot substitute for that proof.
