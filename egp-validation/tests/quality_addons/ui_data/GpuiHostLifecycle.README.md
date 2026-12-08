# GPUI callback lifetime regression

`GpuiHostLifecycle.cpp` exercises real GPUI TestApp/window/entity teardown without
creating native windows. It is a server-only C++ fixture, not a GPU/pixel test.

The fixture requires a separately qualified server producer and mode-matched
instrumented native inputs; this leaf is not a standalone native builder.
The producer freezes exact predecessor/successor host sources, validates/reuses qualified
mode-matched native core/QuickJS libraries, and dispatches xmake on dev-server via
the approved custody route. The report describes the source-anchored predecessor
post-creation seam and the four platform-call substitutions. Do not run its old
staging script again into an existing namespace; a new source change needs a new
frozen candidate/output identity.

Cases are `normal`, `close`, `shutdown`, `set-adapter`. The unchanged positive
control must pass both binaries; the three predecessor negatives must fail and
all successor assertions must pass. Compile this fixture with
`GDE_GPUI_HOST_SOURCE` pointing at the frozen implementation; the producer adds
the test-only header friend macro without altering public production layout.

The Godot `gpui_ready` signal, real HWND event pumping, NoFocus/guard/socket-free
cleanup and actual child pixels remain separate guarded physical Windows gates.
