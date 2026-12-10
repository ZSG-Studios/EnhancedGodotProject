# C# glue checks

A headless C# project that checks GodotSharp's hand-written glue where it needs a running engine.
Each check prints `EGP_GLUE PASS <name>` or `EGP_GLUE FAIL <name>: <reason>`, and the run ends with
`EGP_GLUE checks=<n> failed=<m>`. The scene quits with exit code 1 when a check failed.

| Checks | What they hold |
|---|---|
| `md5-*`, `sha1-*` | `Md5Text`, `Md5Buffer`, `Sha1Text` and `Sha1Buffer`, computed by the engine's `HashingContext`, give the published digests of `""`, `"abc"` and the "quick brown fox" sentence |
| `casecmp-ordinal-*`, `nocasecmp-ordinal-*` | `CasecmpTo` and `NocasecmpTo` compare ordinally, like the engine's `casecmp_to` and `nocasecmp_to`: `"a".CasecmpTo("B")` is `1`, and `"i".NocasecmpTo("I")` is `0` under the Turkish culture too. Each runs under `en-US` and `tr-TR`. Under invariant globalization only the invariant culture exists; the run prints the culture it used and the expected results are the same |
| `array-typed-*`, `dictionary-typed-*` | `Array<T>` and `Dictionary<TKey, TValue>` are `IDisposable`. Disposing one disposes the untyped collection it wraps, whether it was built from that collection or converted to it, and a second `Dispose` is harmless. A `Variant` that holds the same native collection still reads it afterwards |
| `dictionary-derived-dispose` | A class derived from `Dictionary<TKey, TValue>` gets `Dispose(true)` through its override |

```text
python -B egp-validation/csharp-glue/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --output <new folder> --host <host.json> [--repeats 1]
```

`run.py` builds the project offline against the feed, imports it once and runs the scene `--repeats`
times. The import must exit 0 with no ERROR line. Each run gets one clean-exit row and one row per
check. A clean exit is no ERROR line and exit code 0, or exit code 1 when a check failed (that check
fails on its own row). The summary ends with `<passed> of <total> passed` and `CSHARP_GLUE PASS` or
`FAIL`. `test_run.py` tests the verdicts without an editor.

Gate `R6-csharp-glue` (`gates/registry.json`) runs `run.py` on Linux and Windows, in debug and
release. Its expected count is 21: the import, the clean exit and 19 checks.
