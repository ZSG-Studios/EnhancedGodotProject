# C# glue checks

A headless C# project that checks GodotSharp's hand-written glue where it needs a running engine.
Each check prints `EGP_GLUE PASS <name>` or `EGP_GLUE FAIL <name>: <reason>`, and the run ends with
`EGP_GLUE checks=<n> failed=<m>`. The scene quits with exit code 1 when a check failed.

| Checks | What they hold |
|---|---|
| `md5-*`, `sha1-*` | `Md5Text`, `Md5Buffer`, `Sha1Text` and `Sha1Buffer`, computed by the engine's `HashingContext`, give the published digests of `""`, `"abc"` and the "quick brown fox" sentence |
| `casecmp-engine-*`, `nocasecmp-engine-*` | `CasecmpTo` and `NocasecmpTo` give the engine's `casecmp_to` and `nocasecmp_to` results: by code point (`"a".CasecmpTo("B")` is `1`, and U+10000 sorts after U+FFFD), with the engine's case table (`i`, `ı` and `I`, `ſ` and `S`, a Deseret pair). Each runs under `en-US` and `tr-TR` |
| `compareto-culture-*` | The obsolete `CompareTo` keeps the current culture's comparison (`"a"` before `"B"`), under each culture |
| `array-typed-*`, `dictionary-typed-*` | `Array<T>` and `Dictionary<TKey, TValue>` are `IDisposable`. Disposing one disposes the untyped collection it wraps, whether it was built from that collection or converted to it, and a second `Dispose` is harmless. A `Variant` that holds the same native collection still reads it afterwards |
| `dictionary-derived-dispose` | A class derived from `Dictionary<TKey, TValue>` gets `Dispose(true)` through its override |

```text
python -B egp-validation/csharp-glue/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --output <new folder> --host <host.json> [--repeats 1]
```

`run.py` builds the project offline against the feed, imports it once and runs the scene `--repeats`
times. The import must exit 0 with no ERROR line. Each run gets one clean-exit row and one row per
check. The summary ends with `<passed> of <total> passed` and `CSHARP_GLUE PASS` or
`FAIL`. `test_run.py` tests the verdicts without an editor.

Gate `R6-csharp-glue` (`gates/registry.json`) runs `run.py` on Linux and Windows, in debug and
release. Its expected count is 23: the import, the clean exit and 21 checks. A culture the runtime cannot provide (no ICU data, or invariant globalization) fails that culture's checks. A clean exit is exit code 0, or 1 when the scene reported a failed check, no ERROR line, and the closing count line matching the checks.
