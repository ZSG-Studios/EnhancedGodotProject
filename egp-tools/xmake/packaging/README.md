# Receipt-bound Mono packaging

`export.py` plans and exports isolated Linux and Windows Mono consumers. A successful export is a package artifact; CPU runtime, lifecycle and GPU acceptance require their own recorded results.

## Requests and execution

Prepare a complete schema-1 request with:

- `target_platform`, absolute isolated `data_root` ending in `.egp-data`, and a prepared `project` with its target `mode` and exact file hashes.
- Physical editor, genuine tools-disabled mode-matching template, matching SDK receipt and .NET executable identities. Windows targets also require the matching console launcher.
- `compatibility_receipt` and its complete physical source/API/glue/SDK/native-probe evidence. Optional `compatibility_transport` must map the required evidence without changing its identities.
- Mode/platform-matching `native_receipts`, redistribution `licenses`, and an exact offline `nuget_feed`/`nuget_files` manifest, including required runtime packs.

Each artifact descriptor supplies its absolute `path` and `sha256`; preserve additional profile/source fields required by the verifier. Keep prepared projects separate from generated caches. Project settings must declare the Mono assembly and NoFocus. A template version label or exit zero cannot replace the matching producer and compatibility receipts.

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
