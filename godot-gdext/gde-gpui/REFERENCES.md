# gde-gpui References & Upstream Observations

## Vendored repositories & commits

- **gpui-kit-cpp-dist** (amalgamated distribution used for compilation):
  - URL: https://github.com/kjk/gpui-kit-cpp-dist
  - Local path: `godot-gdext\gde-gpui\gpui-kit-cpp-dist`
  - HEAD commit: `f8fbf11d2a36cc0e9e7d2556438108d114663500` (2026-11-29 23:56:14 +0100)
  - Cut from upstream `gpui-kit-cpp` commit: `ec33059bac28d51b166edc9c76ed8009492b7a4b` (stated in `gpui-kit-cpp-dist/readme.md` line 239)
- **gpui-kit-cpp** (upstream source repository cloned for reference/inspection):
  - URL: https://github.com/kjk/gpui-kit-cpp
  - Local path: `godot-gdext\gde-gpui\gpui-kit-cpp`
  - HEAD commit: `ec33059bac28d51b166edc9c76ed8009492b7a4b` (2026-11-29 19:02:21 +0100)
- **Dist-vs-source decision**: `gpui-kit-cpp-dist` is 0 commits behind `gpui-kit-cpp` HEAD (`ec33059b...`), so we compile `gpui-kit-cpp-dist/gpui.cpp` + `gpui-kit-cpp-dist/quickjs/quickjs.c` directly without requiring Bun.

## Observed GPUI APIs (files & line numbers)

### Lifecycle, event loop, and platform seams

| Symbol / API | Source file & line (`gpui-kit-cpp`) | Amalgam file & line (`gpui-kit-cpp-dist`) | Observed behavior |
| --- | --- | --- | --- |
| `AppNew()` / `AppFree(App*)` | `src/gpui/window_common.cpp:5847,5893` | `gpui.cpp:28550,28596` | Allocates `App`, initializes `PaintAppNew()`, `ImageStoreNew()`, calls `PlatInit(app)`, starts `ExecInit()` and installs `ExecSetWake(PlatWake)`. |
| `PlatInit(App*)` / `PlatShutdown(App*)` | `src/gpui/window_win.cpp:4302,4347` | `gpui.cpp:274147,274192` | Initializes COM/OLE, per-monitor DPI awareness v2, registers window class `GpuiSystemMonitor`, and creates `HWND_MESSAGE` wake window (`WakeInit()`). |
| `PlatWake(App*)` / `WakeProc` | `src/gpui/window_win.cpp:4240,4276` | `gpui.cpp:274085,274121` | Posts registered message `GpuiExecDrain` to `gWakeHwnd`; `WakeProc` calls `ExecDrain()`. |
| `WindowOpen` / `WindowOpenView` | `src/gpui/window_win.cpp:4355`, `src/gpui/window_common.cpp:6135` | `gpui.cpp:274200`, `gpui.cpp:28822` | Creates native Win32 HWND (supports `WinOpts::frameless = true`, `show = false`, `resizable = false`, `focus = false`), binds root entity, calls `AppInvalidate`. |
| `KitOpenWindow` / `KitRunView` | `src/base/root.cpp` | `gpui.h:17891`, `gpui.cpp:66676,66690` | Wraps a content entity in `Root::New(app, nullptr, content)`, opens via `WindowOpenView`, calls `RootCapturePlugins` + `RootMount`. `KitRunView` then blocks in `AppRun`. |
| `PlatWindowHandle(Window*)` | `src/gpui/platform.h:574`, `src/gpui/window_win.cpp:3396` | `gpui.h:41194`, `gpui.cpp:273241` | Returns the native `HWND` as `void*` on Windows, X11 `Window` on Linux, `NSView*` on macOS. |
| `AppRun(App*)` (blocking) | `src/gpui/window_win.cpp:4439`, `window_linux.cpp:4340`, `window_mac.cpp:4428` | `gpui.h:10281`, `gpui.cpp:274283` (Win), `264165` (Linux), `268403` (macOS) | Upstream exposes ONLY blocking loops (`GetMessageW` on Windows; `XPending`+`poll` on Linux; `NSApp nextEventMatchingMask` on macOS). No non-blocking pump existed upstream. |
| `WindowTimerTick(Window*)` / `WindowTimersDue(const Window*)` | `src/gpui/platform.h:358,372`, `src/gpui/window_common.cpp:5291,5368` | `gpui.h:41055,41068` | Fires due window timers and checks `WindowAnimationDue`, invalidates window and re-arms `PlatSetTimer`. |
| `ExecDrain()` | `src/sys/executor.h` | `gpui.h:46704` | Drains main-thread executor callbacks (posted tasks, worker completions, `ReapClosedWindows`). |
| `WM_DESTROY` -> `PostQuitMessage(0)` | `src/gpui/window_win.cpp:2636-2639` | `gpui.cpp:272636-272638` | Posts `WM_QUIT` when `!AppAnyWindowOpen(app)`; unsafe inside an embedded host (Godot) without a guard. |
| `wWinMain` / `main` -> `GpuiMain` | `src/gpui/window_win.cpp:4464`, `window_linux.cpp:4442`, `window_mac.cpp:4483` | `gpui.cpp:274304`, `264261`, `268455` | Process entry point calling `GpuiMain(argc, argv)`; unconditionally compiled unless guarded for library builds. |
| `base::log(base::Str)` | `src/base.h:135`, `examples/AppLog.cpp:53` | `gpui.h` (decl only; not defined in `gpui.cpp`) | Application-provided logging seam; implemented in `src/host/gpui_log.cpp`. |

### Direct2D / DXGI swap chain & Paint seam

- `src/gpui/paint.h:123` (`PaintTargetBegin`): takes the `HWND` directly.
- `src/gpui/paint_win.cpp:505`: creates a 3-buffer flip-model DXGI swap chain via `CreateSwapChainForHwnd(ctx->pa->d3d, hwnd, &desc, nullptr, nullptr, &t->swap)` (or `CreateSwapChainForComposition` + DirectComposition when `opts.transparent == true`).
- `src/gpui/window_win.cpp:2432-2442` (`WM_SIZE`) and `2464-2472` (`WM_PAINT`): calls `RenderFrame(win)` which queries `GetClientRect(hwnd)` and `HostDpi(hwnd)` (`GetDpiForWindow`) and invokes `WindowDrawFrame(win, hwnd, pxW, pxH, dipW, dipH)`.

### Test platform (`test_app.h`)

- Included in the public section of `gpui-kit-cpp-dist/gpui.h` (line 41428, outside `#if GPUI_INCLUDE_PRIVATE_API`) and compiled into `gpui.cpp` (line 23006).
- Entry points inspected in `src/gpui/test_app.h:32-70`: `TestAppNew()`, `TestWindowOpen(app, root, w, h, scale)`, `TestDraw(win)`, `TestRunUntilParked(app)`, `TestAppFree(app)`.

### Hello World example

- Inspected `gpui-kit-cpp/examples/hello_world.cpp:1-45` and `gpui-kit-cpp/README.md:15-35`:
  - Uses `AppNew()`, `component::Init(app)`, `ThemeSet(app, ThemeMode::Light)`, `Div(cx->a)`, `TextEl(cx->a, ...)`, `ButtonEl(cx->a, id, label, BtnKind::Primary)->OnClick(Listen(cx, &T::OnGo))`.

### Build configuration (`cmd/build.ts`)

- `gpui-kit-cpp/cmd/build.ts:386-389`: amalgam build compiles `gpui.cpp` + `quickjs/quickjs.c` (confirmed required: `gpui.cpp:20` includes `quickjs/quickjs.h` and `gpui.cpp:201967` calls `JS_NewRuntime()`).
- `cmd/build.ts:950-981`: Windows link libraries (`d2d1`, `d3d11`, `dxgi`, `dcomp`, `dwrite`, `dwmapi`, `psapi`, `ole32`, `uiautomationcore`, `windowscodecs`, `user32`, `imm32`, `gdi32`, `gdiplus`, `shlwapi`, `uxtheme`, `comctl32`, `oleaut32`, `shell32`, `winhttp`, `advapi32`, `pdh`).
- `cmd/build.ts:989-1005`: macOS frameworks (`Cocoa`, `CoreServices`, `CoreText`, `CoreGraphics`, `QuartzCore`, `ImageIO`, `IOKit`, `WebKit`, `AudioToolbox`, `AVFoundation`, `Speech`; `gpui.cpp` compiled with `-x objective-c++ -fobjc-arc`) and Linux pkg-config packages (`x11`, `cairo`, `pangocairo`, `gdk-pixbuf-2.0`, `gio-2.0`, plus optional `libcurl`, `webkit2gtk-4.1`, `alsa`, `xcursor`, `xi`).
- `cmd/build.ts:1109-1330`: MSVC C++20 flags (`/std:c++20 /EHs-c- /GR- /D_HAS_EXCEPTIONS=0 /utf-8 /DUNICODE /D_UNICODE /bigobj`), QuickJS C11 flags (`/TC /std:c11 /experimental:c11atomics` under MSVC cl.exe).

### Godot 4.8 API observations

- `godot-cpp/gdextension/extension_api-4-8.json`:
  - `DisplayServer::HandleType::WINDOW_HANDLE` (1), `DisplayServer::window_get_native_handle(HandleType, int32_t window_id)` returning `int64_t`.
  - `DisplayServer::MAIN_WINDOW_ID` (0), `DisplayServer::INVALID_WINDOW_ID` (-1).
  - `Window::get_window_id()`, `Window::is_embedded()`, signals `size_changed` (from `Viewport`), `dpi_changed`, `visibility_changed` (no `pos_changed` signal; window moves arrive as `NOTIFICATION_WM_POSITION_CHANGED`).
  - `Viewport::get_screen_transform()` returns `get_final_transform()` (with embedder offsets if embedded), mapping `Control::get_global_rect()` directly into native OS client-area pixels (`egodot/scene/main/window.cpp:3369-3379`).
  - `Node` already owns signal `"ready"`, and `egodot/core/object/gdtype.cpp:161` rejects duplicate signal registration (`ERR_FAIL_COND_MSG(_members.has(signal_name), ...)`), so `GpuiView` registers signal `"gpui_ready"`.
