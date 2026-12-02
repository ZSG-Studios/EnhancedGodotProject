#include "gpui.h"
#include "gpui_host.h"

#include <stdio.h>
#include <stdlib.h>

using namespace gpui;

static int g_failures = 0;

#define CHECK(cond, msg)                                                      \
	do {                                                                      \
		if (!(cond)) {                                                        \
			fprintf(stderr, "FAIL (%s:%d): %s\n", __FILE__, __LINE__, (msg)); \
			g_failures++;                                                     \
		}                                                                     \
	} while (0)

static void test_headless_hello_world() {
	printf("[test] headless TestAppNew + TestWindowOpen + TestDraw + TestRunUntilParked\n");

	App *app = TestAppNew();
	CHECK(app != nullptr, "TestAppNew returned null");
	if (!app) {
		return;
	}

	component::Init(app);
	ThemeSet(app, ThemeMode::Light);

	Entity<gde_gpui::DefaultHelloView> view = EntityNew<gde_gpui::DefaultHelloView>(app);
	CHECK(view.id.IsValid(), "EntityNew<DefaultHelloView> returned invalid id");

	Window *win = TestWindowOpen(app, view, 800.f, 600.f, 2.0f);
	CHECK(win != nullptr, "TestWindowOpen returned null");
	if (win) {
		uint64_t seq_after_open = win->frameSeq;
		CHECK(seq_after_open >= 1, "TestWindowOpen should draw initial frame");

		TestDraw(win);
		CHECK(win->frameSeq > seq_after_open, "TestDraw should advance frameSeq");

		TestRunUntilParked(app);
		CHECK(win->frameSeq >= 2, "TestRunUntilParked completed cleanly");
	}

	TestAppFree(app);
	printf("[test] headless hello-world passed\n");
}

#if GPUI_OS_WINDOWS
struct TestAdapter : public godot::GpuiViewAdapter {
	int render_calls = 0;
	int resize_calls = 0;
	float last_w = 0.f;
	float last_h = 0.f;

	El *Render(Ctx *cx) override {
		render_calls++;
		const Theme &th = ThemeNow(cx->app);
		return Div(cx->a)
				->FlexCol()
				->SizeFull()
				->ItemsCenter()
				->JustifyCenter()
				->Bg(th.tokens.background)
				->Child(TextEl(cx->a, StrL("Adapter Render OK"))->Font(14)->Fg(th.foreground));
	}

	void OnResize(float w, float h) override {
		resize_calls++;
		last_w = w;
		last_h = h;
	}
};

static LRESULT CALLBACK test_parent_wndproc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
	return DefWindowProcW(hwnd, msg, wp, lp);
}

static void test_win32_child_embedding() {
	printf("[test] Win32 WS_CHILD embedding + AppPump + no WM_QUIT on close\n");

	const wchar_t *cls_name = L"GdeGpuiTestParentWnd";
	WNDCLASSEXW wc = {sizeof(wc)};
	wc.lpfnWndProc = test_parent_wndproc;
	wc.hInstance = GetModuleHandleW(nullptr);
	wc.lpszClassName = cls_name;
	RegisterClassExW(&wc);

	// Offscreen host window so the test does not pop over the user's desktop.
	HWND parent = CreateWindowExW(
			0, cls_name, L"GdeGpuiTestParent", WS_OVERLAPPEDWINDOW,
			-32000, -32000, 640, 480, nullptr, nullptr,
			GetModuleHandleW(nullptr), nullptr);
	CHECK(parent != nullptr, "CreateWindowExW for test parent failed");
	if (!parent) {
		return;
	}

	TestAdapter adapter;
	gde_gpui::GpuiHostWindow host;
	host.set_adapter(&adapter);

	gde_gpui::HostError err = host.open(
			"Embedded Test",
			static_cast<uint64_t>(reinterpret_cast<uintptr_t>(parent)),
			{10, 20, 320, 240},
			true);
	CHECK(err == gde_gpui::HostError::Ok, "GpuiHostWindow::open failed");
	CHECK(host.is_open(), "GpuiHostWindow::is_open should be true after open");

	HWND child = reinterpret_cast<HWND>(static_cast<uintptr_t>(host.native_handle()));
	CHECK(child != nullptr && IsWindow(child), "child HWND should be valid");
	CHECK(GetParent(child) == parent, "child HWND parent should equal host parent HWND");

	LONG_PTR style = GetWindowLongPtrW(child, GWL_STYLE);
	CHECK((style & WS_CHILD) != 0, "child HWND must have WS_CHILD style");
	CHECK((style & WS_POPUP) == 0, "child HWND must not have WS_POPUP style");
	CHECK(adapter.resize_calls >= 1, "GpuiViewAdapter::OnResize should have been called on open");

	// Resize + notify + non-blocking pump.
	host.set_bounds({16, 24, 400, 300}, true);
	host.notify();
	bool still_open = gde_gpui::GpuiHostWindow::pump();
	CHECK(still_open, "AppPump should report open window");
	CHECK(adapter.resize_calls >= 2, "OnResize should fire when bounds change");
	CHECK(adapter.render_calls >= 1, "Adapter Render should run during pump/paint");
	Window *w = host.gpui_window();
	CHECK(w != nullptr && w->frameSeq >= 1, "Embedded GPUI window should have drawn at least one frame");
	CHECK(w != nullptr && w->paint.rt != nullptr, "Direct2D/DXGI swap chain target should be live on WS_CHILD HWND");

	// Hide/show check (check child's own WS_VISIBLE bit since offscreen test parent is hidden).
	host.set_visible(false);
	CHECK((GetWindowLongPtrW(child, GWL_STYLE) & WS_VISIBLE) == 0,
			"child HWND should clear WS_VISIBLE after set_visible(false)");
	host.set_visible(true);
	CHECK((GetWindowLongPtrW(child, GWL_STYLE) & WS_VISIBLE) != 0,
			"child HWND should set WS_VISIBLE after set_visible(true)");

	// Close must not post WM_QUIT to the host thread message queue.
	host.close();
	CHECK(!host.is_open(), "GpuiHostWindow::is_open should be false after close");

	MSG quit_msg = {};
	bool saw_wm_quit = PeekMessageW(&quit_msg, nullptr, WM_QUIT, WM_QUIT, PM_NOREMOVE) != 0;
	CHECK(!saw_wm_quit, "Closing last embedded GPUI window must not post WM_QUIT");

	gde_gpui::GpuiHostWindow::shutdown_shared_app();
	DestroyWindow(parent);
	UnregisterClassW(cls_name, GetModuleHandleW(nullptr));
	printf("[test] Win32 child embedding passed (renders=%d, resizes=%d)\n",
			adapter.render_calls, adapter.resize_calls);
}
#endif

int main() {
	test_headless_hello_world();
#if GPUI_OS_WINDOWS
	test_win32_child_embedding();
#endif
	if (g_failures > 0) {
		fprintf(stderr, "gde-gpui-test: %d failure(s)\n", g_failures);
		return 1;
	}
	printf("gde-gpui-test: ALL PASSED\n");
	return 0;
}
