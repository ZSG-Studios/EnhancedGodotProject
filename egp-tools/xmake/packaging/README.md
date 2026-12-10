# Receipt-bound Mono packaging

`export.py` plans and exports isolated Linux and Windows Mono consumers. A successful export is a package artifact; CPU runtime, lifecycle and GPU acceptance require their own recorded results.

## Requests and execution

Prepare a complete schema-1 request with:

- `target_platform`, absolute isolated `data_root` ending in `.egp-data`, and a prepared `project` with its target `mode` and exact file hashes.
- Physical editor, genuine tools-disabled mode-matching template, matching SDK receipt and .NET executable identities. Windows targets also require the matching console launcher.
- `compatibility_receipt` and its complete physical source/API/glue/SDK/native-probe evidence. Optional `compatibility_transport` must map the required evidence without changing its identities.
- Mode/platform-matching `native_receipts`, redistribution `licenses`, and an exact offline `nuget_feed`/`nuget_files` manifest, including required runtime packs.

Each artifact descriptor supplies its absolute `path` and `sha256`; preserve additional profile/source fields required by the verifier. Keep prepared projects separate from generated caches. Project settings must declare the Mono assembly. A template version label or exit zero cannot replace the matching producer and compatibility receipts.

### .NET runtime packs

The export publishes a self-contained application, so restore needs the .NET runtime packs for the target: `Microsoft.NETCore.App.Runtime.<rid>` and `Microsoft.AspNetCore.App.Runtime.<rid>` at the runtime baseline (11.0.1), where `<rid>` is `linux-x64` or `win-x64`. EGP does not ship Microsoft's packs. Download them from nuget.org, or copy them from a machine that has restored them, and supply them offline in one of two ways:

- add the `.nupkg` files to `nuget_feed` and list them in `nuget_files`; or
- keep them in a separate directory and list it in `additional_nuget_feeds`:

```json
"additional_nuget_feeds": [
  {
    "path": "ABSOLUTE_RUNTIME_PACK_DIRECTORY",
    "files": [
      {"path": "microsoft.netcore.app.runtime.linux-x64.11.0.1.nupkg", "sha256": "PACK_SHA256"},
      {"path": "microsoft.aspnetcore.app.runtime.linux-x64.11.0.1.nupkg", "sha256": "PACK_SHA256"}
    ]
  }
]
```

Each additional feed follows the same rules as `nuget_feed`: an absolute directory, every `.nupkg` in it listed with its hash, and no file name repeated across feeds. If a package is missing from every feed, the export stops with an error that names the missing package ids.

### NoFocus

`export.py` exports the project as it is authored; `project.godot` does not need `display/window/size/no_focus`.

A test harness whose package will run on a shared host, where its window must not take keyboard focus, adds `"no_focus": true` to the `project` object of its request:

```json
"project": {"root": "ABSOLUTE_PROJECT_DIRECTORY", "mode": "release", "no_focus": true, "files": [...]}
```

`export.py` then sets `display/window/size/no_focus=true` in its scratch copy of `project.godot` before the build and export, so the exported package carries it. The authored project is not changed, and the plan and the package receipt record `no_focus`. Leave the field out for a game you ship.

Replace `REQUEST_JSON` with the actual request file:

```sh
python egp-tools/xmake/packaging/export.py plan --request REQUEST_JSON
python egp-tools/xmake/packaging/export.py execute --request REQUEST_JSON
```

Execution captures a fresh project/feed under `.egp-data/tests/exported-packages/<request-identity>`, imports headlessly and exports using the genuine target template. Source, package, notice, native mapping and managed-payload checks remain mandatory. Keep failed requests, outputs and logs immutable; use a new request/output identity for a corrected attempt.

## Windows execution host

Windows editor import/export runs only on an explicitly admitted native Windows Server. Add these fields to the complete request:

```json
{
  "target_platform": "windows",
  "editor": {"platform": "windows"},
  "execution_host": {
    "platform": "windows",
    "expected_host": "ACTUAL_NATIVE_COMPUTER_NAME"
  }
}
```

This fragment omits the mandatory artifact/proof fields. Replace the placeholder with the observed bare native computer name. Admission checks the actual native name and server product type; an SSH alias, environment claim or desktop declaration is insufficient. Linux retains its existing native/cross-export route. Windows desktops receive sealed server-built artifacts for separately qualified GPU checks.

## Debug editor import for a Release target

For native Windows or Linux x86_64 Release exports (editor and target on the same platform), an optional fragment binds a complete independently valid Debug export request:

```json
"editor_import_request": {
  "path": "ABSOLUTE_DEBUG_REQUEST_JSON",
  "sha256": "DEBUG_REQUEST_SHA256"
}
```

Both full strict plans must pass against compatible editor, source, API, SDK, callback and toolchain identities. Distinct managed mode receipts remain separate. The outer prepared project, managed source, template and native target remain genuinely Release; Debug managed/project content is not copied.

The composition adds only producer-bound genuine Debug native imports for the Debug editor. Descriptor configuration and path sets must agree; library selection and both modes' first-matching dependency selections must preserve their original bindings. Ambiguous selectors, conflicting dependencies or missing evidence fail. Descriptors use explicit UTF8 bytes.

Release mappings remain intact. Debug-only inputs are excluded from export; leaked generic or mode-named Debug dependencies are rejected. Release libraries must appear at package-root basenames, and dependencies at their declared target-directory/basename, with exact hashes. Byte-equal shared dependencies are permitted only at qualified Release destinations. No composition field means the ordinary route is unchanged.

## Process and acceptance boundaries

Export-local settings disable shared compilation and compiler/MSBuild node reuse, including Godot's internal publish. They do not change xmake parallelism or resource admission and do not shut down global build servers. Actual process/Job drain must still be verified by the execution owner.

A package receipt initially records `EXPORTED_RUNTIME_PENDING`. Qualify physical CPU behavior, required addons, natural shutdown, managed cleanup and process absence against that exact package. GPU checks must launch the actual exported executable with matching artifacts; editor rendering is separate evidence. Retain authored skips and explicit unsupported-platform limits. No plan, build, export or unit check alone establishes complete product acceptance.

## Addon release zips

`package_addons.py` builds the release addon zip for one platform and mode from an addon install prefix:

```sh
python egp-tools/xmake/packaging/package_addons.py --prefix INSTALL_PROJECT_DIR --feed MANAGED_FEED_DIR \
    --platform linux --mode release --expect-natives 8 --out EGP-0.1.0-addons-linux-x86_64-release.zip
```

- `--prefix` is the install prefix project directory, the one that contains `addons/`. `--feed` is the managed NuGet feed directory the addons were built from; the notices take package versions, licenses and copyrights from its nuspecs. Neither is modified.
- The zip contains `addons/**` without build receipts and internal manifests (`xmake-install-receipt.json`, `xmake-shared-receipt.json`, `friflo-provenance.json`, `*composed-profile.json`) and without symbol files (`.pdb`, `.debug`, `.dbg`, `.snupkg`). It adds `LICENSES/LGPL-3.0.txt` and `LICENSES/GPL-3.0.txt` from `packaging/licenses/` and a generated `THIRD-PARTY-NOTICES.md`.
- Packaging stops with an error if the number of native addon libraries differs from `--expect-natives`, if a native is not a build of the requested mode, if a bundled third-party managed assembly has no license file in the prefix or no package in the feed, if a Friflo assembly does not match `friflo-provenance.json`, or if a pinned license text has changed. The K4os.Compression.LZ4 license text is installed by the GDE build (`gde-litenet/licenses/`) and must be present in the prefix.
- Members are sorted and carry a fixed timestamp and mode, so the same inputs give the same zip. An existing `--out` file is never overwritten. On success the script prints a JSON summary with the zip's sha256, entry count and native libraries.

The texts under `packaging/licenses/` are checked by sha256 and marked `-text`; replace them only with the exact upstream files and update the hashes in `package_addons.py` in the same change. Run the checks with `python -B -m unittest test_package_addons` in this directory.
