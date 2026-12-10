# Windows Job Object supervisor

What is left of the retired pre-container pipeline: `windows_resource.py`, a socket-free Windows Job Object
supervisor with per-run memory admission. `egp-tools/xmake/validation/matrix.py` and `owned_runtime.py` load it to
keep every runtime process and its descendants in one job; `tests/test_windows_resource.py` tests it. Builds and
tests run in the build server's containers (see the root README); nothing here transports source or starts a build.
