# Canonical project completeness

Run `./egp-tools/check-gde-project-completeness.ps1` from the workspace to check the canonical `egp-project` scenes, attached scripts, direct scene dependencies, installed native manifests, and base managed fixture mappings. The structure result covers files and registration.

For runtime evidence, pass `-Context editor` or `-Context export`, the completed `-SummaryPath` list, required `-Seed` list, and `-FrozenInputs` checksum inventory captured from the tested source. Keep a base profile's explicit `-AllowOptionalSkip` list limited to addons absent from that profile. The checker verifies launched roles via matrix QC and checks that every recorded installed addon has passing rows. An addon case may skip only in an allowed absent profile. The frozen source check covers the registered fixtures and supporting test source. Manual index, editor, expected-error and benchmark files have separate contexts.

For export evidence, supply `-PackageHashes` and `-ExportNativeHashes` from the packaging run. The gate verifies the executable, PCK, Release native libraries and any dependencies included in the native inventory. `-OutputPath` writes structured results, ideally under `.egp-data`.

Editor-only fixtures, deliberate native errors, native CTest targets, manual desktop and benchmark scenes require their own evidence. A passing headless export does not verify those contexts or exact per-member coverage. Keep test routing and probe artifacts outside the gameplay publication allowlist.
