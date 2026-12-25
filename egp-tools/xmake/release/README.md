# Release staging

The two-platform release staging of EGP: from both platforms' package stages to the eight release assets,
`SHA256SUMS` and `provenance.json`. Standard-library Python only; nothing here uploads or publishes.

`release_stage.py` runs the whole staging as one stage of the build chain, in the Linux build environment, after
both platforms' package stages (see its docstring for the call). It runs, in order: collect, `stage_build.py combine`,
`build_notices.py`, `stage_build.py seal`, `stage_assets.py`, `check_stage.py`, a re-hash of `SHA256SUMS`,
`check_provenance.py` and `check_nupkg_payload.py` for each platform. It prints one line per step, stops at the first
failure, and writes `release-stage.receipt.txt` (source commits, step lines, result, the hashes of the eight assets,
`SHA256SUMS` and `provenance.json`) and, on failure, `release-stage.failed.txt`.

Each platform's own stage runs `stage_build.py platform` in that platform's environment first.

| File | Role |
|---|---|
| `stage_build.py` | `platform`: three assets of one platform from its build receipts; `combine`: export templates and provenance; `seal`: `expected.json` |
| `build_notices.py` | `EGP-0.1.0-THIRD-PARTY-NOTICES.txt` from the assets, with `editor-tooling-licenses.json` and the pinned texts in `upstream-licenses/` |
| `stage_assets.py` | the eight assets against `expected.json`, every member scanned by `check_no_host_paths.py` (with `third-party-allowlist.json`); writes `SHA256SUMS` |
| `check_stage.py` | the staged set against the release plan |
| `check_provenance.py`, `check_nupkg_payload.py` | provenance and SDK package payloads against the cold build receipts |

Symbol files never ship, except the PDB of each native addon's debug DLL in the Windows addon zip
(`addons/<addon>/bin/windows/*.template_debug.x86_64.pdb`); those are still scanned for host paths.

Names that no asset may carry but that do not belong in public source (user and private host names) are passed in
a pattern file, one regular expression per line, kept under `.egp-data`: `--private-patterns` of `release_stage.py`,
`--extra-file` of `stage_assets.py` and `check_no_host_paths.py`.

Tests: `python -B -m unittest test_release_stage -v` from this folder.
