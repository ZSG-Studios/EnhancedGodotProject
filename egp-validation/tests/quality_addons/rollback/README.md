# BoxLN exact-tick rollback regression

`RollbackCases.cs` is the authored 35-assertion real Box2D consumer. `run.py`
compiles/runs it against frozen predecessor/successor `BoxLNRollback.cs` with the
same qualified native prefix, SDK11 and fixed common wrapper sources.

Run only through the approved dev-server Fedora broker, with fresh isolated
output. The input directory's `inputs.json` pins the two rollback sources,
unchanged cases, common `GdeObject.cs`/`Box2DRollbackApi.cs`, inherited socket guard,
editor/native receipt/binary hashes, assertion count and expected predecessor
failures. Driver options are shown by static `--help`; product execution refuses
local/non-devbuild output. Source/SDK/native inputs remain unchanged and are
rechecked. This driver does not rebuild native/vendor/engine products.

Acceptance requires the same 35 actual assertions in both modes: predecessor
18 failures/17 controls, successor 35 passes; complete result markers, expected
exits, natural managed cleanup and no unexpected engine diagnostics. Runtime is
under the inherited socket filter; compile/import remain separate server phases.
Sparse labels, exact restore/no-state-change, recapture, out-of-order labels,
branch replay/truncation, reverse rejection, eviction/wrapped storage and pruning
all exercise production code with real snapshots. Broad game/platform/export
acceptance stays separate.
