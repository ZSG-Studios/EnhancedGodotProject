// Server-only native headless seam: real GPUI TestApp/window/entity lifecycle.
// The producer supplies a frozen before/after host source via the include macro.
#include "gpui.h"
#include <cstdio>
#include <cstring>

namespace gpui {
void LifecycleAppFree(App *app);
void LifecycleAppInvalidate(Window *win);
void LifecycleAppQuit(Window *win);
bool LifecycleAppPump(App *app);
}
#define GDE_GPUI_LIFECYCLE_TEST
#define AppFree LifecycleAppFree
#define AppInvalidate LifecycleAppInvalidate
#define AppQuit LifecycleAppQuit
#define AppPump LifecycleAppPump
#include GDE_GPUI_HOST_SOURCE
#undef AppFree
#undef AppInvalidate
#undef AppQuit
#undef AppPump

namespace {
gpui::App *watched_app = nullptr;
gpui::Window *watched_window = nullptr;
bool freed = false;
bool stale_invalidation = false;
bool closed_invalidation = false;
int frees = 0;
int failed = 0;
void check(const char *label, bool condition) {
 std::printf("GPUI_LIFECYCLE_CHECK|%s|%d\n", label, int(condition));
 if (!condition) ++failed;
}
}
namespace gpui {
void LifecycleAppFree(App *app) {
 if (app == watched_app) { freed = true; ++frees; }
 // TestApp has no platform backend; this still performs actual AppRelease,
 // entity destruction and Window/App deletion through the vendor core.
 TestAppFree(app);
}
void LifecycleAppInvalidate(Window *win) {
 if (win == watched_window && freed) { stale_invalidation = true; return; }
 if (win && win->closed) { closed_invalidation = true; return; }
 AppInvalidate(win);
}
void LifecycleAppQuit(Window *win) {
 // Replace only the unavailable native HWND close with its real core transition.
 if (win && !win->closed) WindowClosed(win);
}
bool LifecycleAppPump(App *app) {
 if (app == watched_app && freed) { stale_invalidation = true; return false; }
 TestFlushEffects(app);
 return AppAnyWindowOpen(app);
}
}
namespace gde_gpui {
struct GpuiHostLifecycleTest {
 struct Adapter : godot::GpuiViewAdapter {
  GpuiHostWindow *host = nullptr;
  bool shutdown = false;
  bool close = false;
  bool app_survived_callback = false;
  int resizes = 0;
  gpui::El *Render(gpui::Ctx *) override { return nullptr; }
  void OnResize(float, float) override {
   ++resizes;
   if (shutdown) GpuiHostWindow::shutdown_shared_app();
   if (close) host->close();
   app_survived_callback = !freed;
  }
 };
 static void setup(GpuiHostWindow &host) {
  watched_app = gpui::TestAppNew(); freed = false; frees = 0;
  stale_invalidation = closed_invalidation = false;
  gpui::component::Init(watched_app);
  gpui::ThemeSet(watched_app, gpui::ThemeMode::Light);
  g_shared_app = watched_app;
  gpui::AppOnWindowClosed(watched_app, &GpuiHostWindow::Impl::on_any_window_closed, nullptr);
  auto view = gpui::EntityNew<AdapterViewEntity>(watched_app);
  watched_window = gpui::TestWindowOpen(watched_app, view.id, 320.f, 180.f, 1.f);
  host.impl_->win = watched_window;
  host.impl_->view_entity = view;
  host.impl_->root_entity = {}; // TestWindow's root is the view itself, no Kit Root wrapper.
  host.impl_->last_rect = {0, 0, 320, 180};
 }
 static int run(const char *mode) {
  static_assert(sizeof(GpuiHostWindow) == sizeof(void *), "Preserve public host layout");
  GpuiHostWindow host;
  setup(host);
  Adapter adapter; adapter.host = &host;
  adapter.shutdown = std::strcmp(mode, "shutdown") == 0 || std::strcmp(mode, "set-adapter") == 0;
  adapter.close = std::strcmp(mode, "close") == 0;
  host.set_adapter(&adapter);
  if (std::strcmp(mode, "set-adapter") == 0) {
   host.impl_->last_dip_w = 320; host.impl_->last_dip_h = 180;
   host.set_adapter(&adapter); // Actual public production callback entry.
   check("set-adapter-callback-keeps-app-alive", adapter.app_survived_callback);
   check("set-adapter-shutdown-drains-after-return", GpuiHostWindow::shared_app() == nullptr && frees == 1);
  } else {
   // This is the actual post-native-creation production helper in the successor.
   // The frozen predecessor seam extracts the identical original open() tail.
   HostError result = host.impl_->finish_open(watched_app, watched_window, 320, 180, false);
   if (std::strcmp(mode, "normal") == 0) {
    check("normal-open-completion", result == HostError::Ok && host.impl_->win == watched_window);
    check("normal-app-still-live", !freed && GpuiHostWindow::shared_app() == watched_app);
   } else {
    check("cancelled-open-does-not-succeed", result == HostError::WindowCreateFailed);
    check("callback-keeps-app-alive-until-return", adapter.app_survived_callback);
    check("cancelled-host-has-no-window", host.impl_->win == nullptr);
    if (adapter.shutdown) check("shutdown-drains-after-return", GpuiHostWindow::shared_app() == nullptr && frees == 1);
   }
   check("no-invalidation-after-free", !stale_invalidation);
   check("no-invalidation-after-close", !closed_invalidation);
  }
  check("resize-callback-ran-once", adapter.resizes == 1);
  GpuiHostWindow::shutdown_shared_app();
  check("final-shutdown-is-single-and-idempotent", frees == 1 && GpuiHostWindow::shared_app() == nullptr);
  std::printf("GPUI_LIFECYCLE_RESULT|%s|%d\n", mode, failed);
  return failed == 0 ? 0 : 1;
 }
};
}
int main(int argc, char **argv) {
#if GPUI_OS_WINDOWS
 SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
#endif
 return gde_gpui::GpuiHostLifecycleTest::run(argc > 1 ? argv[1] : "normal");
}
