# Validation gates

One registry and one entry point for every EGP validation gate, the same on Linux and Windows.

- `registry.json` defines each gate once: id, title, scope (`core` or a host platform), build modes, the build
  roles it needs, and the result rows that belong to it. A gate that cannot run on a platform carries a written
  reason under `na`; a gate still missing a run or a reason on a platform says so under `open`.
  Optional `notes` is a list of sentences shown with the gate (for example why a count differs by platform).
- `run.py list` prints the gates.
- `run.py run <platform> <tag> <mode> <gates> --launch <file>` runs gates. In this first step it starts the
  existing runners unchanged through the command named in the launch file. The launch file is private to the
  machine that owns the build environments and is not part of this repository.
- `run.py parity <results.md>` prints the gate by platform table. Every core gate must be PASS on both platforms
  or N/A with the registry's reason; FAIL, NOT RUN and MISSING cells make the command exit 1.

Expected counts and expected archive contents are not typed here: entries with `expected.from` read them from
the data files under `tests/expected/`.

Launch file shape:

```json
{ "cwd": "<folder>", "platforms": { "linux": { "command": ["<program>", "gate", "{platform}", "{tag}", "{mode}", "{gates}"] } } }
```

Standard library Python only.
