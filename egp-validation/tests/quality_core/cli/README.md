# CORE-MAIN-001 editor help regression

This is a directly invoked Python runner, maintained beside the core quality checks. It needs no engine internal-test registration and launches only the supplied frozen editor's `--headless --help`. Run it on the build host, using exact predecessor/repaired editor artifacts and their producer receipts:

```sh
python3 egp-validation/tests/quality_core/cli/check_editor_help.py --engine /path/to/predecessor/editor --expect predecessor --source /path/to/predecessor/main.cpp --output /path/to/evidence/predecessor-help.json
python3 egp-validation/tests/quality_core/cli/check_editor_help.py --engine /path/to/repaired/editor --expect repaired --source /path/to/repaired/main.cpp --output /path/to/evidence/repaired-help.json
```

The predecessor check establishes the original unsupported help exposure. The repaired check establishes its removal; both require seven retained supported CLI help entries as clean controls. Use `--expect repaired` against the predecessor for an explicit negative control (expected exit 1). Actual product output is retained in JSON. Source hashes are evidence only; the producer receipt must establish the binary/source relationship. No test fabricates engine output or mutates a project, exports data, connects sockets, or exercises EditorNode. A normal frozen-candidate native compile remains required for the parser/call-site change. Unknown arguments follow the existing engine behavior; this patch adds no new rejection policy.

For a small source-bound compiled check before full native integration, generate and run both frozen source variants on the build host:

```sh
python3 egp-validation/tests/quality_core/cli/make_boundary_harness.py --source /frozen/before/main.cpp --expect predecessor --output /evidence/cli-before.cpp
c++ -std=c++17 -O0 /evidence/cli-before.cpp -o /evidence/cli-before
/evidence/cli-before
python3 egp-validation/tests/quality_core/cli/make_boundary_harness.py --source /frozen/after/main.cpp --expect repaired --output /evidence/cli-after.cpp
c++ -std=c++17 -O0 /evidence/cli-after.cpp -o /evidence/cli-after
/evidence/cli-after
```

Keep assertions enabled. The generator extracts actual help lines, the recovery/Android parser branch, and the export-preset call into a C++ harness with minimal string/EditorNode stubs. It asserts predecessor exposure, true parser state and true forwarded Android parameter; successor absence and false state/parameter; both retain release-help, debug/pack call arguments and recovery/unknown-argument controls. This confirms only the extracted boundary: full native CLI/export qualification remains separate. The adjacent generated identity JSON binds it to its source hash.

Use the identical repaired-contract runtime oracle on the compiled harnesses:

```sh
/evidence/cli-before --require-repaired  # expected exit 1: original weakness
/evidence/cli-after --require-repaired   # expected exit 0: repaired contract
```

The default predecessor run returns 0 only after proving its known exposed/true behavior and clean controls. `--require-repaired` adds the same required absent-help/false-parser/false-forwarding condition to either binary and returns 1 on the predecessor. This supplies an actual behavioral negative control independent of source-text matching.
