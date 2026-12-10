# Validation gates

One registry and one entry point for every EGP validation gate, the same on Linux and Windows.

- `registry.json` defines each gate once: id, title, scope (`core` or a host platform), build modes, the build
  roles it needs, and the result rows that belong to it. A gate that cannot run on a platform carries a written
  reason under `na`; a gate still missing a run or a reason on a platform says so under `open`.
  Optional `notes` is a list of sentences shown with the gate (for example why a count differs by platform).
- `run.py list` prints the gates.
- `run.py run <platform> <tag> <mode> <gates> --launch <file> --host <host.json>` runs gates in a build home.
  It checks the home with the one host rule (`tests/host_identity.py`), runs the launch file's pre-test, starts
  each gate, and judges it by one rule: exit 0, no line starting with `ERROR`, and the reported count equal to
  the expected one. It then runs the post-test and prints one row per gate; after a failed post-test it prints
  `RUN VOID` and no row. The launch file is private to the machine that owns the build environments.
- `run.py parity <results.md>` prints the gate by platform table. Every core gate must be PASS on both platforms
  or N/A with the registry's reason; FAIL, NOT RUN and MISSING cells make the command exit 1.
  No gate is optional. A gate kept out of a release says so in `left_out` (`release` and `reason`); parity shows
  it in LEFT OUT cells with whatever its rows say, lists it with its reason, and counts it in neither direction.

Expected counts and expected archive contents are not typed here: entries with `expected.from` read them from
the data files under `tests/expected/`.

Launch file shape:

```json
{ "platforms": { "linux": {
    "scratch": "<folder under the host root>", "cwd": "<folder>",
    "pretest": ["<program>", "..."], "posttest": ["<program>", "..."],
    "gates": { "R6-readiness": { "command": ["<program>", "{tag}", "{mode}", "{host}", "{scratch}", "{expected}"],
                                "count": "(\\d+) of (\\d+) passed" } } } } }
```

`count` is a regular expression with the passed number and, optionally, the total. `host_kind` (`editor` or
`game`) picks the expected number where it differs by host. A platform entry with only `command` hands the whole
request to an older driver unchanged. `test_run.py` tests the runner with a temporary folder as the build home.

Standard library Python only.
