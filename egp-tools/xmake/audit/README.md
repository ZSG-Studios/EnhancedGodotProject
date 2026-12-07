# Independent migration audit

Run from the workspace root with Python 3 (standard library only):

```sh
python3 egp-tools/xmake/audit/audit.py --out .egp-data/logs/xmake-migration/EGP-WORKER-8/current.json --gate
PYTHONDONTWRITEBYTECODE=1 python3 egp-tools/xmake/audit/test_audit.py
```

Inventory exits 0 when a snapshot is saved. `--gate` exits 1 while acceptance
is open. A complete evidence set can yield `READY_FOR_REVIEW`; this is never
an automatic claim that all build systems have been replaced. Lua expressions
and helper reachability need evaluated graph and command evidence. The tool
does not execute Lua, compile sources, restore packages or modify vendor files.
Generated output paths must resolve under `.egp-data`, including symlinks.
The gate also rejects root `build`, `.build_cache` or `.xmake` remnants. It
preserves them: coordinator must verify producers/active use and archive only at
an owner-approved safe boundary. Each scratch harness needs explicit builddir,
dependir and configdir; target/object directories alone do not relocate the
compiler cache. Use a fresh lane configuration when correcting cached builddir.

The JSON includes byte hashes/modes of build entrypoints, first-party source
hashes, legacy reference locations, owning lanes, literal target/source/dependency
expressions and missing contract lanes. EGP-CPP is first-party. Explicit vendor
directories retain native build systems; directory classification alone does
not certify pin provenance. Managed SDK `.props`, `.targets` and project files
are retained product metadata requiring review of custom build orchestration.
Python source generators are allowed; calling SCons to run generators is not.
Lexical execution candidates are review leads, including multiline commands.
Absence of a lexical match is never proof that a helper cannot invoke a build tool.

Use `--baseline PATH` for added/removed/changed byte receipts. Use
`--compile-commands PATH` for actual scheduled source coverage; platform/optional
sources and isolated copies require explicit configuration/source mapping.
Compilation database presence does not prove successful compilation. All source
files are inventoried because missing or selectively omitted units must remain
visible to independent review.

Add `--expected-sources PATH` with an independently reviewed JSON array of
`source`, `required_defines` and `forbidden_defines`. Missing/unexpected source
files and mismatched Mono/precision/platform definitions are gate findings.
Use absolute paths to map isolated copies explicitly; the tool never guesses
that a copy has identical inputs. Dependency expressions and missing literal
dependencies are recorded; dynamic declarations require an evaluated graph.

`--receipts PATH` reads an array of command receipts. Each has `check`, `command`
(argv array), `exit`, `expected_exit`, `configuration` (platform, architecture,
mode, compiler, graphics driver and Mono), `log` (`path`, `sha256`), and nonempty
`inputs` and `artifacts` arrays of the same hash receipts. Input/log/artifact
hashes are rechecked against actual files; a pass string is not trusted. The
deliberate failure check must exit nonzero and match its expected exit.
All positive required checks must exit zero even if a receipt labels a failure
as expected. Pointer files and symlink/current/latest aliases are rejected as
authoritative evidence; capture the immutable artifact/receipt paths and hashes.
Repeated source entries in a compilation database retain independent ABI variants
(for example JPEG 8-bit and 12-bit) rather than overwriting one another.

Required check names are `linux-clean-native`, `linux-incremental-native`,
`linux-glue-sdk`, `linux-addons`, `native-fixtures`, `windows-native-sdk`,
`failure-propagation`, `generator-input-invalidation`,
`platform-mode-mono-graphics-abi`, `isolated-source-build` and
`prior-artifact-managed-interface`. Logs must establish the intended semantics:
no-op incremental and changed generator input are different checks. Preserve
the original failure, exact configuration and expected/observed outcome.
Compare exported interfaces and managed packages with prior qualified artifacts;
identical native binary hashes are not required. Missing prerequisites are
reported as missing checks and remain open.

Run heavy independent consumers within the assigned build owner’s resource budget.
`egp-help` tests root loading only; it cannot certify engine/SDK/addon replacement.
Windows and Linux use Vulkan; Windows desktop checks remain socket-free. GPU/game/package gates
are separate. No live project addon installation or automatic cleanup occurs.

Capture prior or migrated artifact interfaces without launching the editor:

```sh
python3 egp-tools/xmake/audit/interfaces.py --editor PATH --packages NUPKG_DIRECTORY --out .egp-data/logs/xmake-migration/EGP-WORKER-8/interfaces.json
```

Add `--previous BASELINE_JSON` to compare exported ELF symbols, loader dependencies,
package entries/nuspecs and documented API members. Package/file hashes are receipts,
not a requirement for byte-identical native outputs. XML documentation is not CLR
metadata ABI verification; actual managed consumer builds remain necessary.
