# Receipt-bound Mono packaging

`make_export_request.py` writes the identity of one exported game from a finished build's receipts; `export_game.py` exports the game from it on Linux or on a Windows server. A successful export is a package artifact; CPU runtime, lifecycle and GPU acceptance require their own recorded results.

## Requests

```sh
python egp-tools/xmake/packaging/make_export_request.py write \
    --receipt FULL_RECEIPT [--receipt TEMPLATES_RECEIPT ...] --platform linux|windows --mode debug|release \
    --editor EDITOR --template-debug TEMPLATE --template-release TEMPLATE [--console CONSOLE_EXE] \
    [--addon-zip ZIP ...] --addons ADDONS_DIR --feed FEED_DIR --runtime-packs PACKS_DIR \
    --project PROJECT_DIR --dotnet DOTNET [--executable NAME] [--expected-host SERVER] [--no-focus] --out REQUEST_JSON
python egp-tools/xmake/packaging/make_export_request.py check --request REQUEST_JSON
```

- All receipts must name the same source (root, engine and GDE commits) and none may have a result other than `OK`.
- The editor, both templates, the Windows console launcher, every `.nupkg` of the feed, every native library under `addons/*/bin`, and each addon zip with its `.manifest.json` must appear in a receipt's hash lines with the same sha256 and file name. Anything else is refused.
- The dotnet executable, the other addon files, the runtime packs and the project files are hashed as found.
- A Windows request needs `--console` and `--expected-host`, the bare computer name of the Windows server that runs the export.
- The request is written once and never overwritten. The last line printed is `EXPORT REQUEST <path> sha256 <hex>`.

`check` re-hashes every file the request names and prints `EXPORT REQUEST CHECK: OK` or each difference.

### .NET runtime packs

The export publishes a self-contained application, so restore needs the .NET runtime packs for the target: `Microsoft.NETCore.App.Runtime.<rid>` and `Microsoft.AspNetCore.App.Runtime.<rid>` at the runtime baseline (11.0.1), where `<rid>` is `linux-x64` or `win-x64`. Put them in the folder given as `--runtime-packs`; `export_game.py` adds it to the offline NuGet sources beside the build's feed. If a package is missing, the build or export fails with NuGet's NU1101/NU1102 error in its log.

### NoFocus

The project is exported as it is authored. With `--no-focus`, `export_game.py` sets `display/window/size/no_focus=true` in its scratch copy of `project.godot`, for a test package that runs on a shared host. The authored project is not changed; the package receipt records `no_focus`.

## Export

```sh
python egp-tools/xmake/packaging/export_game.py plan --request REQUEST_JSON
python egp-tools/xmake/packaging/export_game.py execute --request REQUEST_JSON --work WORK_DIR
```

The xmake targets `egp-export-plan` and `egp-export-execute` run the same with `--egp_export_request=` and `--egp_export_work=` (absolute paths); `egp-tools/export-test-package.ps1` drives them.

`plan` changes nothing: it re-hashes the inputs, checks the host and prints the names, the template and the addon libraries the export will check. `execute` exports into `WORK_DIR`, which must not exist:

1. re-hashes every input and refuses on any difference;
2. checks the host when it executes (see below);
3. copies the project, the addons (into `addons/`) and both offline feeds, checking each copy's sha256;
4. writes `NuGet.Config` and `export_presets.cfg` with the request's two templates as custom templates, then runs `dotnet --version` and `--list-runtimes` (the .NET 11 contract), `dotnet build -c ExportDebug|ExportRelease`, `editor --headless --import` and `editor --headless --export-<mode>`, each with its own log under `logs/`. A non-zero exit, an `ERROR:` line or an `NU`/`NETSDK`/`MSB`/`CS` error fails the export;
5. checks the package: `<name>.x86_64` or `<name>.exe` byte-equal to the request's template of the mode, `<name>.pck` beside it, `<name>.console.exe` byte-equal to the request's console launcher on Windows, `GodotSharp.dll`, the game assembly and its .NET 11 runtimeconfig, and every library the addons' `.gdextension` files select for this platform and mode with its sha256. License and notice files of the project and the addons are copied under `licenses/`;
6. re-hashes the inputs again, then writes `package.zip` and `package-receipt.json` once.

The receipt is printed as JSON; the last line is `EXPORTED GAME <zip> sha256 <hex> receipt <path>`. On failure the last line is `EXPORT GAME FAILED: <reason>`.

## Windows execution host

A Linux request runs only on Linux. A Windows request runs only on the Windows server it names: `export_game.py` reads the computer name and the NT product type through Windows APIs (`managed/runner_eligibility.py`) when it plans and again when it executes. A desktop (product type 1) is refused; a server (2 or 3) whose name matches is admitted. An SSH alias or an environment variable cannot stand in for the name. The receipt records what was read.

## Process and acceptance boundaries

Export-local settings disable shared compilation and compiler/MSBuild node reuse, including Godot's internal publish, and map the work folder out of shipped assemblies (`PathMap`, deterministic build). They do not change xmake parallelism or resource admission and do not shut down global build servers.

A package receipt records `EXPORTED_RUNTIME_PENDING`. Qualify physical CPU behavior, required addons, natural shutdown, managed cleanup and process absence against that exact package. GPU checks must launch the actual exported executable with matching artifacts; editor rendering is separate evidence. No plan, build, export or unit check alone establishes complete product acceptance.

Run the checks with `python -B -m unittest test_make_export_request test_export_game` in this folder.

## Addon release zips

`package_addons.py` builds the release addon zip of one platform, with both build modes, from the debug and the release addon install prefix:

```sh
python egp-tools/xmake/packaging/package_addons.py --prefix-release RELEASE_PROJECT_DIR --prefix-debug DEBUG_PROJECT_DIR \
    --feed MANAGED_FEED_DIR --platform linux --expect-natives 6 --out EGP-0.1.0-addons-linux-x86_64.zip
```

- Each prefix is an install prefix project directory, the one that contains `addons/`. `--feed` is the managed NuGet feed directory the addons were built from; the notices take package versions, licenses and copyrights from its nuspecs. Nothing is modified.
- The zip holds both native libraries of every addon and one `.gdextension` per addon with a `debug` and a `release` line, so the editor and both exports work from one extraction. The C# libraries that differ between the modes are in `managed/` (release) and `managed/debug/` (debug); the `.References.props` files take the debug ones in `Debug` and `ExportDebug`. `GdeGenerated.cs` is the debug one, which holds every wrapper of the release one (and `BehaviorTreeView`, which release libraries do not register).
- Every other file must be byte equal in the two prefixes, or packaging stops.
- The zip contains `addons/**` without build receipts and internal manifests (`xmake-install-receipt.json`, `xmake-shared-receipt.json`, `friflo-provenance.json`, `*composed-profile.json`) and without symbol files (`.pdb`, `.debug`, `.dbg`, `.snupkg`), except the PDBs beside the Windows debug DLLs. It adds `LICENSES/LGPL-3.0.txt` and `LICENSES/GPL-3.0.txt` from `packaging/licenses/` and a generated `THIRD-PARTY-NOTICES.md`.
- Packaging stops with an error if a prefix's number of native addon libraries differs from `--expect-natives`, if a native is not a build of its prefix's mode, if a bundled third-party managed assembly has no license file in the prefix or no package in the feed, if a Friflo assembly does not match its `friflo-provenance.json`, or if a pinned license text has changed. The K4os.Compression.LZ4 license text is installed by the GDE build (`gde-litenet/licenses/`) and must be present in the prefix.
- Members are sorted and carry a fixed timestamp and mode, so the same inputs give the same zip. An existing `--out` file is never overwritten. On success the script prints a JSON summary with the zip's sha256, entry count and native libraries.

The texts under `packaging/licenses/` are checked by sha256 and marked `-text`; replace them only with the exact upstream files and update the hashes in `package_addons.py` in the same change. Run the checks with `python -B -m unittest test_package_addons` in this directory.
