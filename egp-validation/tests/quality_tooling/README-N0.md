# N0 comparison runbook

N0 compares the existing engine and validation paths before retirement. Follow the [audited inputs and registry repairs](../../../Plan/EGP-Embedded-Source-Audit.md). Keep source metadata, native preparation, bounded execution, and runtime or artifact qualification as distinct results.

## Pin the comparison

Use these full commit IDs. The GDE commit is `e1002b81cb30532a1c82578c95a908f4df1e7415` in every row.

| Cohort | Root | Engine | Purpose |
| --- | --- | --- | --- |
| Registry repair | `13b763eea0f7375e96178e5e55d22ebef8dcb117` | `ecf906306ff94958aaf7e70481b09f51c37fbf46` | Native N0 comparison and registry repair evidence |
| Original control | `83e2c76c19d00b7154dda4cd055423f051367cf4` | `ecf906306ff94958aaf7e70481b09f51c37fbf46` | Old registry with two stale physics input references |
| Historical audit control | `f5e32ebb328b015a078003db62228853093e089f` | `b29b57a0ca0872ed631283cea8ef99001a962f20` | Earlier vendor inventory and root gitlink discrepancies |

The repair revision includes the native xmake arguments and G2 regression. Identify the separately reviewed verifier, G5 suite, G2 runner suite, and comparator by file hash or their own containing commit. Their absence from the repair commit is not a missing registry input. For a later source change, name its full tuple explicitly and record which inputs changed before considering any earlier result reusable. In particular, a newer engine gitlink on local main does not change the pinned repair cohort.

## Verify committed source

Use the reviewed [verifier](n0_manifest.py) from the integration workspace root. It needs Python 3, Git with `--no-lazy-fetch`, and the requested commit objects in the correctly rooted local repositories. It reads Git blobs with no checkout conversion or remote fetch. Use the same interpreter and Git versions and the same verifier bytes when comparing full report hashes.

```text
python -B egp-validation/tests/quality_tooling/n0_manifest.py --root 13b763eea0f7375e96178e5e55d22ebef8dcb117 --engine ecf906306ff94958aaf7e70481b09f51c37fbf46 --gde e1002b81cb30532a1c82578c95a908f4df1e7415
```

Substitute the full root and engine IDs from either control row to reproduce that control. The verifier emits one JSON record. Exit 0 means `match` for its committed-source checks. Exit 1 means `incomplete` or `unverified`. Save the report and actual exit code under the assigned generated evidence directory. Inspect `executor`, `selected_children`, `engine_modules`, `library_inventory`, `litenet_transport` and `registry`. An unavailable required local object is an evidence gap. FastSIMD acquisition is recorded as declared-only.

| Cohort | Expected source result | Registry coverage |
| --- | --- | --- |
| Registry repair | Exit 1, `incomplete` from the Opus patch ledger | 238/238 declared references resolve, 46 Linux and 45 Windows rows |
| Original control | Exit 1, `incomplete` from the old registry and Opus patch ledger | 213/215 references resolve, 45 Linux and 44 Windows rows, additive ID absent |
| Historical audit control | Exit 1, `incomplete` from the same old registry and Opus ledger, plus mismatched engine and GDE gitlinks | 213/215 references resolve, 45 Linux and 44 Windows rows, additive ID absent |

The repaired cohort matches all 4,896 engine module inputs. Its `opus` patch ledger compares `doc/opus_update.patch` in Opus `02ba31e11009478dfde4a0604f2e56a8cefd7548` with the declaration in the root inventory. The committed blob hashes to `2b06d9a981b1feeb98348d981c1e326658f842fff9abc0cf6afbd62a916b1f02`. The declaration `dae4b70aec68efdac0a271b39680eddda4ec5530cb647e10d164444a115b5ef0` matches a CRLF rendering. A new commit that corrects the ledger must be supplied explicitly and verified independently. The synthetic positive regression is separate from that source repair.

## Run the bounded source regressions

Use the reviewed files and run from the integration root.

```text
python -B egp-validation/tests/quality_tooling/test_n0_manifest.py -v
python -B egp-validation/tests/quality_tooling/test_n0_runner.py -v
```

Each suite must exit 0 with five test methods and zero skips. [The G5 verifier suite](test_n0_manifest.py) checks a complete control, removal of original and additive IDs, removal of Glaze, a wrong patch digest, and a platform applicability change. [The G2 runner suite](test_n0_runner.py) checks explicit selection in both modes, absent selection, execution and preparation failures, and all four bounded IDs on both platforms. These suites use fixture data or intercepted runner calls. They establish no native host execution.

The native G2 case is [test_registry_n0.py](test_registry_n0.py), registered as `n0-registry-inputs`. It receives explicit `--host` and `--output` from the outer registry. Its outer process must exit 0 with four tests and zero skips. Its missing-input probe stops before producing a receipt. The changed-input probe deliberately yields a synthetic `FAIL` despite child exit 0 and checks that the unrelated row stays `PASS` with its prior hash.

## Prepare and execute on each authorized native host

Use a separate native checkout at the **registry repair** tuple on Linux x86_64 and Windows x64. Confirm physical and recorded child IDs, including required nested checkouts, before preparing. Use the real admitted host descriptor, verified native tools, isolated xmake configuration, and a fresh absolute output below the assigned generated root named `.egp-data`. The platform-wide plan also requires a qualified inputs JSON under the runner's `tools` and `artifacts` schema. Provide matching editor, SDK feed, addon prefix and array-dispose request entries, with file hashes or full directory manifests as applicable. See the [registry requirements](../quality_registry.json) and [runner](../run_quality_registry.py) for exact IDs and fields. Stop on failed admission or missing evidence.

From the admitted source root, print the comma-separated plan selection for `linux` or `windows` using the selected Python.

```text
python -B -c "import json,sys; rows=json.load(open('egp-validation/tests/quality_registry.json',encoding='utf-8'))['entries']; print(','.join(row['id'] for row in rows if sys.argv[1] in row['platforms']))" <PLATFORM>
```

Use the [root xmake wrapper](../../../egp-tools/xmake/validation/quality.lua). In the templates, `<PLATFORM> <ARCH>` are `linux x86_64` or `windows x64`; all path placeholders are absolute. Run both phases in debug mode. Use separate fresh output directories, check both shell exit codes in each phase, and stop on unexpected results.

```text
xmake f -P "<SOURCE>" -p <PLATFORM> -a <ARCH> -m debug --egp_python="<PYTHON>" --egp_generated_root="<DATA>" --egp_quality_host="<HOST_JSON>" --egp_quality_inputs="<INPUTS>" --egp_quality_output="<DATA>/n0-plan" --egp_quality_select="<PLATFORM_IDS>" --egp_quality_plan=y
xmake build -P "<SOURCE>" egp-quality-regressions

xmake f -P "<SOURCE>" -p <PLATFORM> -a <ARCH> -m debug --egp_python="<PYTHON>" --egp_generated_root="<DATA>" --egp_quality_host="<HOST_JSON>" --egp_quality_inputs="<INPUTS>" --egp_quality_output="<DATA>/n0-four" --egp_quality_select="libraries-inventory,build-adapter-flag-argv,build-vendor-patches,n0-registry-inputs" --egp_quality_plan=n
xmake build -P "<SOURCE>" egp-quality-regressions
```

An isolated four-case-only job can omit the artifact manifest. It needs Python, xmake, and the real admitted host. The full plan must emit `n0-plan/result.json` with `PLAN_ONLY`, 46 Linux or 45 Windows matching IDs, zero executed, and zero failures. The bounded execution must emit `n0-four/result.json` with `PASS`, those exact four IDs, four executed, and zero failures. Check `n0-four/n0-registry-inputs/process.log` for G2's four tests without skips. Record actual revisions, tools, selected IDs, exit status, diagnostics, and result hashes. A plan receipt alone establishes preparation only.

Run the [receipt comparator](n0_comparison.py) independently for `plan` and `execute` if both original platform results are available. Its expected JSON contains the full revisions, agreed profile, mode, and per-platform registry digest and selected IDs. Supply original result files and the trusted per-platform identity files recorded at execution, each containing revisions, profile, and the matching `receipt_sha256`. Derive each expected registry digest from that platform's exact admitted registry bytes. The comparator returns exit 1 for missing, mismatched, wrong-mode, or incomplete evidence.

```text
python -B egp-validation/tests/quality_tooling/n0_comparison.py --expected "<EXPECTED_JSON>" --linux-result "<LINUX_RESULT>" --linux-identity "<LINUX_IDENTITY>" --windows-result "<WINDOWS_RESULT>" --windows-identity "<WINDOWS_IDENTITY>"
```

Leave each native platform pending until its actual matched receipts are available. A blocked Windows host, a historical producer, or a result from the changed-source checkout cannot fill the pinned comparison. Product builds, runtime behavior, and artifact qualification have separate evidence requirements.
