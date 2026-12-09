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

Use the checked-in manifest for the full gate. A scoped check can use a matching manifest via `-ManifestPath` and select modes with `-Mode`. Distinct summaries can cover separate parts of a matrix. Submit each case, mode, seed and iteration once. A base-only run can explicitly allow expected optional skips with `-AllowOptionalSkip glaze,fastnoise2,gpui`. Each skip must record a reason and occur before the network listener opens. An allowed skip counts as a disposition and contributes no assertions or timings. A case whose manifest entry declares `platforms` with a cited `platformContract` (DuckDB: Windows x64 only) may skip only on a runner-recorded platform outside that list; it needs no `-AllowOptionalSkip` there and must not run on that platform.

Version 1 evidence includes the summary version, run ID, seed, terminal status and optional build exit code. Each run row carries its manifest identity, iteration, outcome, wall time and role results. QC checks exact role identity and seed, clean exit, assertion counts, matching fingerprints when present, and a valid UDP port with confirmed rebind after network cases. A summary may omit process termination fields from older v1 producers. Keep the source commit, recursive submodule pins, build configuration and any external load setup with the run directories for comparison.

Version 1 records assertion totals and has no structured field for identifying stress assertions or external load. To require exact fixture assertions, use `-StressPass @{ '<case-id>' = @('<exact PASS message without prefix>') }`. The command checks those exact `[PASS] ` lines across the expected roles of every matching run. Preserve the runner's relative case/mode/iteration stdout layout beside the summary when copying evidence. A designated stress case cannot be skipped. Timing output reports sample count, minimum, nearest-rank p50 and p95, and maximum wall time per case and mode. Timing has no machine-dependent pass threshold.

The command returns exit code 1 for missing or invalid evidence. Keep summaries and role logs under ignored `.egp-data` or in the run's evidence archive.
