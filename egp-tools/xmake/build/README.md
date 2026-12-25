# EGP build driver

One Python entry point builds every EGP stage on Linux x86_64 and Windows x64. The steps exist once, in
`core.py`; `platform_linux.py` and `platform_windows.py` hold only what the platform forces. Standard
library only; the same Python version on both platforms.

```
python -B egp-tools/xmake/build/egp_build.py <stage> --name <label> --src <checkout> \
    --out-release <root> --out-debug <root> --logs <folder> [options]
```

Options can be kept in a file, one per line, and passed as `@file`.

| Stage | What it does |
|---|---|
| `release`, `debug` | cold build of one mode: native editor, SDK packages, editor bundle, base addons, Glaze and FastNoise2, bindings. Refuses an existing output root. |
| `release-addons`, `debug-addons` | addon pass on a finished cold build: checks the editor and bundle against the cold receipt, builds the addons again, checks licences, runs the Box3D integration test, aligns the feed with the bundled packages |
| `templates` | the debug and release export templates |
| `tests` | the engine test binary (debug) |
| `release-native-tests`, `debug-native-tests` | the addons' native test programs, built but not run, on a finished addon pass; not part of `all` |
| `package` | this platform's addon zip (both modes) and staged archives, into a new folder |
| `all` | the six build stages in order, stopping at the first failure; `--from <stage>` starts there |

## Files

| File | Holds |
|---|---|
| `egp_build.py` | arguments, the summary file, stage order |
| `core.py` | every stage and step, the job formula, receipt contents |
| `receipts.py` | the receipt format, hashing, the errors file |
| `platform_linux.py`, `platform_windows.py` | names and architecture, compiler environment, configure flags, editor file names, native library suffixes, test binary lookup, test data links, tool versions, memory, platform-only stages |
| `test_build_core.py` | tests for the parts that need no build |

A new platform-only stage goes into that platform's `extra_stages()`. A step both platforms run goes into
`core.py`, never into an adapter.

## Results

Each stage writes one receipt and one log into the logs folder, and marker lines into the summary file:
`STAGE <NAME> DONE <receipt>` or `STAGE <NAME> FAILED ...`, with the first distinct error lines of the log in
`<log>.errors.txt`. The receipt format is described at the top of `receipts.py`: UTC times, source commits,
dirty files, tool versions read from the tools, the job count and how it was chosen, one line per step,
sha256 of every artifact, and `result: OK` only when every step produced what it must.

Every xmake call runs with `-v -D`, so the log holds every warning: without `-v` xmake shows only the first
warning of its own scripts, and without `-D` it cuts compiler output after 16 lines per file. After each
stage the distinct warnings of its log are counted, roots cut, into `<log>.warnings.txt`, with the line
`WARNINGS <NAME> <n> distinct: <file>` in the summary. The end line of "all" is `BUILD OK <time> WARNINGS <n>`;
with `--warnings enforce` a build that leaves any warning ends `BUILD FAILED: WARNINGS <n>`.

A stage stopped by a signal (SIGTERM, SIGHUP, Ctrl-Break) writes `STAGE <NAME> INTERRUPTED` and the build
`BUILD INTERRUPTED: <stage>`. A driver killed outright cannot write: the next start on the same summary marks
the stage it left open `INTERRUPTED`.

The native test programs are built under the run's output root (`<out>/.egp-data/build/xmake/.../validation`),
never in the source checkout.

Jobs default to `min(processors, memory / GB per job)` with 2.0 GB for release and 2.5 GB for debug;
`--jobs` overrides it. The count and its reason are in the receipt.

## Not in this folder

The preflight script, the release staging tools and the tool pins are passed in by path (`--preflight`,
`--release-tools`). Scripts that drive a particular build machine are maintainers' local helpers and are not
public source.
