# EGP scenario matrix

Run from the workspace root in PowerShell 7.2 or later with the matching EGP Mono editor and installed addons. Use a [prepared validation project](../egp-validation/README.md). Set `$validationProject` to its absolute path. The matrix uses the staged project's import cache and builds its C# project once.

Matrix cases can bind loopback sockets, including some local-mode cases.
Run the matrix on a separate runner or during a network run scheduled by the
EGP coordinator. `-List` only reads the registry.

~~~powershell
.\egp-tools\run-test-matrix.ps1 -ProjectPath $validationProject
.\egp-tools\run-test-matrix.ps1 -ProjectPath $validationProject -Case physics-api-boundaries,network-impairment -Mode listen,dedicated -Seed 1729 -Repeat 3
.\egp-tools\run-test-matrix.ps1 -List
~~~

| Mode | Processes | Expected evidence |
| --- | --- | --- |
| local | One Godot process | Deterministic fixture assertions |
| listen | One host process and one external Godot client | The host also joins from an in-process client. Both clients verify and acknowledge the host's result. |
| dedicated | One headless host and one external Godot client | The dedicated host has no in-process client. The external client verifies and acknowledges the host's result. |

The runner takes the UDP port from the server after a successful loopback bind. It retries transient Windows file locks within the case deadline and rejects invalid readiness data. It launches only its own processes and checks that a networked case's port can be rebound after cleanup. Automated runs use headless processes. Opening a scene normally runs its Local fixture and leaves the scene open.

Run `res://tests/index/test_level_index.tscn` as the current scene in the staged project's EGP editor to open the development launcher. It reads the same workspace manifest, opens the selected scene, and disables rows for unavailable optional addons. The launcher leaves the configured game entry point in place.

The matrix includes `physics-api-boundaries` for Jolt 2D and 3D and JoltLN state contracts. The JoltLN loopback rollback scenes run under readiness checks `joltln-2d` and `joltln-3d`.

## Scenario registration

Register the stable case ID and exact scene path in `test-matrix.json`. An optional case still needs a scene that explains an unavailable dependency through `context.Skip(reason)`. Missing scenes, unexplained optional skips and skips from required scenes fail the matrix. A networked scene can only skip before the server publishes readiness.

Use `-RequireAddonCoverage` for the full base and all-installed gates. A case for a native addon declares its `extension` resource path. Every installed manifest must map to a selected case, and required manifests must exist. An absent optional addon must report an explicit skip. An installed addon must pass its selected cases.

## Exported test packages

Use a prepared validation copy with the matching SDK feed and the intended addon profile, and the receipts of the build that made the editor, the templates and the addons. Write the export request from those receipts, then export: on Linux for a Linux package, on the Windows server named in the request for a Windows package. The request and its options are described in [xmake/packaging/README.md](xmake/packaging/README.md).

~~~powershell
python egp-tools/xmake/packaging/make_export_request.py write --receipt $fullReceipt --platform windows --mode release `
    --editor $editor --template-debug $templateDebug --template-release $templateRelease --console $console `
    --addons $addons --feed $feed --runtime-packs $runtimePacks --project $testProject --dotnet $dotnet `
    --executable game --expected-host $server --no-focus --out $request
.\egp-tools\export-test-package.ps1 -RequestPath $request -Action execute -WorkPath $work
.\egp-tools\run-test-matrix.ps1 -ProjectPath $testProject -PackagedRuntime "$work\package\game.exe" -RequireAddonCoverage
~~~

The export writes `package\`, `package.zip`, `package-receipt.json` and its logs under `$work`, which must not exist beforehand. `-PackagedRuntime` takes the exported executable (`.exe` on Windows, `.x86_64` on Linux) beside its separate PCK.

The matrix uses the isolated source for scene and addon inventory checks. Each test role runs from the exported directory and loads resources from its PCK. The test export can route an explicit test scene argument and includes a copy of the selected matrix manifest for its launcher. Pass the test scene argument when launching this package. The regular game export uses the production project's Signal Recovery entry scene.

Use the shared transport for fixtures whose result should agree across processes.

~~~csharp
public override void _Ready() =>
    EgpTestHarness.RunReplicated(this, "fixture-id", RunFixture);

private async Task<string> RunFixture(EgpTestContext context)
{
    await context.NextFrame();
    // Exercise the feature and record checks with Check(label, condition) or
    // Require(condition, label). Require stops the case when the condition fails.
    return semanticResult;
}
~~~

Use `context.Seed` for repeatable fixture inputs. Return a stable semantic result based on what the fixture verified. Exclude timestamps, process IDs, Godot instance IDs, RIDs, randomized hashes, and platform-dependent float formatting. The external client connects and sends its hello before running its independent fixture. The listen-local client validates the host result over its own LiteNet connection. The host waits for fixture-backed acknowledgements within the remaining case deadline. Native or gameplay-specific replication assertions belong in the fixture that owns that protocol.

Fixtures that exercise their own networking use `EgpTestHarness.Run(this, id, RunFixture)` with a `Task` callback. A server binds a loopback UDP socket, preferably with port zero, then calls `context.SignalReady(actualBoundPort)`. The external client uses `context.Port`. Use `context.Role` to select `Local`, `ListenServer`, `DedicatedServer`, or `Client`, and `context.PeerCount` for the expected number of clients. A listen scenario creates and verifies an in-process client in addition to the external process. Give each process assertions for its own behavior and close transports even on failure.

## Evidence and exit codes

The runner prints a unique `.egp-data/logs/test-matrix` run directory. `summary.json` records the case, seed, iteration, mode, status, elapsed time, child results and log files. After binding, the server publishes its port through an atomic readiness file and an `EGP_TEST_READY` log record. Each completed process emits one `EGP_TEST_RESULT` record with its role, assertion counts and status.

- Exit 0 means each requested run passed or qualified for an optional skip.
- Exit 1 means at least one run failed, timed out, or failed cleanup.
- Exit 2 means the managed build failed.

Use `-Repeat` with a fixed `-Seed` to check repeatability. Replicated fixtures record a fingerprint of their semantic result. The runner compares fingerprints across roles, modes, and repeats for that seed. Elapsed time is recorded for investigation. Throughput and latency thresholds belong in the fixture that measures them.

Run the [matrix evidence QC](test-matrix-qc.md) against the completed summaries when validating a set of seeds or preparing a release.
