# Focused addon repair regressions

These fixtures exercise actual native/managed boundaries for the 2026-12-08
addon repair assignment. They are independent of the broad scenario matrices.
Run compilation and headless execution on dev-server through an owned broker
request, using a frozen source/test closure and separate mutable output.

`runner/run.py` is the maintained direct entry point. Its help documents the
required source, addon prefix, production `GdeObject.cs`, qualified editor,
SDK11 dotnet host, SDK feed and new output directory. Select only the suites
whose compiled addon inputs are present. Preserve both predecessor and successor
receipts; predecessor failures must match explicitly named failed checks, while
the same controls pass. A successful negative-expectation runner exit does not
mean the predecessor product passed.

- `ownership/OwnershipCases.cs` checks shared singleton aliases, borrowed Nodes
  and deterministic owned RefCounted disposal. Compile the selected production
  `GdeObject.cs` once, without a duplicate installed copy.
- `ui_data/GlazeBomCases.cs` checks actual Godot Variant string/key conversion
  in JSON, JSONB and BEVE, with empty/plain/interior-character controls.
- `box2d/Box2DCases.cs` and `box2d_contract_probe.cpp` check the real server free
  path, actual shape filter methods and bounded force-callback step re-entry.
  The native probe is test-only: compile it into the private frozen fixture
  extension, never a release library. Select Box2D in the fixture project.
- `ui_data/GpuiCanvasCases.cs` is a physical Windows GPU fixture. Its caller must
  provide the exact-target guard, NoFocus, socket-free admission and cleanup,
  plus a named immutable candidate and absolute pixel-evidence path. It checks
  real child HWND bounds and captures real child pixels; headless or lifecycle
  evidence cannot close this gate. Keep the root visible and unobscured with an
  identity/no-stretch viewport large enough for the translated/scaled child.

SDK/native addon compilation, managed compilation, headless behavior and real
child-pixel acceptance are separate results. The lane repair report records
exact invocations, identities, failures, retries and remaining integration gates.
Broader supported platform/export acceptance belongs to the coordinator's named
coalesced candidate; these fixtures do not activate or replace a live payload.
