# Rendering repair boundary regressions

These source-bound extraction fixtures compile selected actual engine control flow
against small API stubs. They do not compile a substitute engine or qualify native
Win32 focus, physical Vulkan, exports, or full ShaderRD integration. The full
engine candidate remains a separate integration gate.

Run on **the Fedora build host**, with a frozen payload, never on the development PC:

```sh
python3 -B run_suite.py --payload /path/to/immutable/payload --output /path/to/new/owned/output
```

The payload must supply `inputs/`, these test scripts in `tests/`, and a SHA256
`manifest.json`. `run_suite.py` is the maintained entry point and verifies every
input before launching the boundary tests. A predecessor expectation succeeds
only when the known regression fails while clean controls retain their outcome.
See each test's `--help` for individual invocation. Build outputs and receipts go
outside the source payload. The repair report records exact candidate identity
and command/exit evidence; source extraction results do not close product gates.

## Optional physical residual handoffs

The physical-GPU readback and Windows focus/geometry fixtures (`vulkan_physical/`, `windows_physical_fixture/`, `windows_physical_oracle.py`) are not part of this source release. The portable stub suite above is the complete maintained set here.
