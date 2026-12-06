# Matrix evidence QC

Run the matrix once per planned seed from a recursive checkout using the matching EGP engine and SDK. Set `$validationProject` to the absolute path of the [prepared validation project](../egp-validation/README.md). Preserve each run directory printed by the runner. Pass the completed summaries from the same source and build configuration to the QC command.

```powershell
$seeds = 1729, 1730
foreach ($seed in $seeds) {
    ./egp-tools/run-test-matrix.ps1 -ProjectPath $validationProject -Seed $seed -Repeat 3
}
$summaries = @('<first-run-directory>/summary.json', '<second-run-directory>/summary.json')
./egp-tools/check-test-matrix.ps1 -SummaryPath $summaries -Seed $seeds -Repeat 3
```

Use the checked-in manifest for the full gate. A scoped check can use a matching manifest via `-ManifestPath` and select modes with `-Mode`. Distinct summaries can cover separate parts of a matrix. Submit each case, mode, seed and iteration once. A base-only run can explicitly allow expected optional skips with `-AllowOptionalSkip glaze,fastnoise2,gpui`. Each skip must record a reason and occur before the network listener opens. An allowed skip counts as a disposition and contributes no assertions or timings.

Version 1 evidence includes the summary version, run ID, seed, terminal status and optional build exit code. Each run row carries its manifest identity, iteration, outcome, wall time and role results. QC checks exact role identity and seed, clean exit, assertion counts, matching fingerprints when present, and a valid UDP port with confirmed rebind after network cases. The strict lifecycle gate additionally requires natural-termination evidence, the `verbose-stringname-v1` policy and matching controller/helper identities; older v1 summaries without those fields do not establish lifecycle acceptance. Keep the source commit, recursive submodule pins, build configuration and any external load setup with the run directories for comparison.

Version 1 records assertion totals and has no structured field for identifying stress assertions or external load. To require exact fixture assertions, use `-StressPass @{ '<case-id>' = @('<exact PASS message without prefix>') }`. The command checks those exact `[PASS] ` lines across the expected roles of every matching run. Preserve the runner's relative case/mode/iteration stdout layout beside the summary when copying evidence. A designated stress case cannot be skipped. Timing output reports sample count, minimum, nearest-rank p50 and p95, and maximum wall time per case and mode. Timing has no machine-dependent pass threshold.

Every role is started with `--verbose`. Complete runtime cleanup banners must appear in its physical logs, and orphan or positive unclaimed StringName diagnostics fail the role even when its assertions and exit code pass. QC independently re-reads all three expected role logs, requires them to be readable, and checks their hashes against the recorded lifecycle evidence; summary flags alone cannot establish a clean exit. Preserve the matching controller/helper closure and original role-log layout with archived evidence. Case assertions, fingerprints and explicit optional-skip rules are unchanged.

The command returns exit code 1 for missing or invalid evidence. Keep summaries and role logs under ignored `.egp-data` or in the run's evidence archive.
