# gde-gpui

Godot 4.8 C++ GDExtension wrapping [gpui-kit-cpp](https://github.com/kjk/gpui-kit-cpp) (a C++20 port of Zed GPUI / gpui-kit).

## Scope & architecture

- **`gde_gpui_lib`** (static library): compiles the vendored amalgamation (`gpui-kit-cpp-dist/gpui.cpp`) + QuickJS-NG (`gpui-kit-cpp-dist/quickjs/quickjs.c`, C11, linked because `gpui.cpp`'s shell runtime calls `JS_NewRuntime` / `JS_Eval`) + `src/host/gpui_log.cpp` + `src/host/gpui_host.cpp`.
- **`gde-gpui`** (Godot 4.8 GDExtension shared library, entry symbol `gde_gpui_init`): exposes `GpuiView : public godot::Control` registered at `MODULE_INITIALIZATION_LEVEL_SCENE`.
- **`gde-gpui-test`** (standalone test executable linked only against `gde_gpui_lib`, no `godot-cpp`): exercises `TestAppNew` / `TestWindowOpen` / `TestDraw` / `TestRunUntilParked` / `TestAppFree` and (on Windows) real Win32 `WS_CHILD` reparenting + `AppPump`.

## Vendored upstream choice

- `gpui-kit-cpp-dist` HEAD: `f8fbf11d2a36cc0e9e7d2556438108d114663500` (2026-11-29)
- `gpui-kit-cpp` HEAD: `ec33059bac28d51b166edc9c76ed8009492b7a4b` (2026-11-29)
- `gpui-kit-cpp-dist` was cut directly from `ec33059bac28d51b166edc9c76ed8009492b7a4b` (0 commits behind upstream HEAD), so the prebuilt amalgamation is used directly without needing Bun.

## Changes made to third-party code

Minimal, upstream-shaped patches applied to vendored `gpui-kit-cpp-dist/`:

1. **`gpui-kit-cpp-dist/gpui.h`**:
   - Added `bool quitOnLastWindowClose = true;` to `struct gpui::App` so embedded hosts can disable `PostQuitMessage(0)` when the last GPUI window closes without altering standalone behavior.
   - Declared `bool gpui::AppPump(App* app);` alongside `int gpui::AppRun(App* app);` for non-blocking host-driven ticking.
2. **`gpui-kit-cpp-dist/gpui.cpp`**:
   - Guarded `wWinMain` (Windows) and `main` (Linux, macOS) with `#if !defined(GPUI_NO_MAIN)` (enabled via `PRIVATE GPUI_NO_MAIN=1` on `gde_gpui_lib`) so the static library neither requires `GpuiMain` nor collides with test/host entry points.
   - Guarded Windows `WM_DESTROY`'s `PostQuitMessage(0)` on `app && app->quitOnLastWindowClose && !AppAnyWindowOpen(app)` so closing an embedded `GpuiView` does not post `WM_QUIT` to Godot's message queue.
   - Implemented non-blocking `bool gpui::AppPump(App* app)` right after `AppRun` for Windows (`PeekMessageW` on GPUI wake/window HWNDs, `ExecDrain()`, due `WindowTimerTick`, and `InvalidateRect`/`UpdateWindow` on dirty visible windows), Linux (`XPending` + `RunLoopRedrawDirty` + `ExecDrain` + `RunLoopTickDue`), and macOS (`nextEventMatchingMask:untilDate:nil` + `RunLoopRedrawDirty` + `ExecDrain` + `RunLoopTickDue`).

## Godot API (`GpuiView`)

- `Error open(String title = "GPUI")`: lazily initializes the shared process-wide `gpui::App` (`AppNew`, `component::Init`, `quitOnLastWindowClose = false`), creates a frameless GPUI window wrapped in `Root`, reparents its Win32 `HWND` as a `WS_CHILD` of Godot's window `HWND` (`DisplayServer::WINDOW_HANDLE`), sizes it to the Control's native client-area pixel rect, and emits `gpui_ready`. Returns `ERR_UNAVAILABLE` on Linux/macOS.
- `void close()`: destroys the child GPUI window and drops its view/root entities.
- `void notify()`: marks the view entity and window dirty for re-rendering.
- `bool is_open()`: reports whether the embedded GPUI window is live.
- Signal `gpui_ready()`: emitted when `open()` succeeds. (Named `gpui_ready` rather than `ready` because `Node` already owns signal `ready` and Godot 4.8 rejects duplicate member names in `GDType::add_signal`.)
- C++-only API (not bound): `void set_view(GpuiViewAdapter *adapter)` and `GpuiViewAdapter *get_view()`. When no adapter is set, renders a built-in "Hello, World!" view (`Div` / `TextEl` / `ButtonEl` with a click counter).

## Platform status

- **Windows (x86_64, MSVC / Win32 + Direct2D + DirectWrite)**: implemented, built, and tested.
- **Linux (X11 + cairo + pangocairo + gdk-pixbuf-2.0 + gio-2.0)** and **macOS (Cocoa + CoreText + Objective-C++ `-fobjc-arc`)**: CMake build branches and `AppPump` implementations mirror `gpui-kit-cpp/cmd/build.ts` and `AppRun`, and `GpuiView::open()` returns `ERR_UNAVAILABLE` until native reparenting is wired. **Linux and macOS branches are unverified on this Windows host.**

## Build & test (Windows)

```bash
cmd.exe /c ".\tools\build-gdext.bat gpui debug"
.\godot-gdext\gde-gpui\build\windows-debug\gde-gpui-test.exe
```
