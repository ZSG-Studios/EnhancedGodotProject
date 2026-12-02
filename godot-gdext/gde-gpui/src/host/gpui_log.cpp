#include "gpui_log.h"

#include "gpui.h"

#include <stdio.h>

namespace gde_gpui {

static LogSinkFn g_log_sink = nullptr;

void set_log_sink(LogSinkFn sink) {
	g_log_sink = sink;
}

} // namespace gde_gpui

void base::log(base::Str s) {
	const char *data = s.s ? s.s : "";
	int length = base::len(s);
	if (gde_gpui::g_log_sink) {
		gde_gpui::g_log_sink(data, length);
		return;
	}
#if GPUI_OS_WINDOWS
	if (length > 0) {
		OutputDebugStringA(data);
		if (data[length - 1] != '\n') {
			OutputDebugStringA("\n");
		}
	} else {
		OutputDebugStringA("\n");
	}
#else
	if (length > 0) {
		fwrite(data, 1, (size_t)length, stderr);
		if (data[length - 1] != '\n') {
			fputc('\n', stderr);
		}
	} else {
		fputc('\n', stderr);
	}
	fflush(stderr);
#endif
}
