#ifndef GDE_GPUI_LOG_H_
#define GDE_GPUI_LOG_H_

namespace gde_gpui {

using LogSinkFn = void (*)(const char *data, int len);

// Optional host log sink (e.g. Godot UtilityFunctions::print). Pass nullptr to
// fall back to OutputDebugStringA on Windows / stderr elsewhere.
void set_log_sink(LogSinkFn sink);

} // namespace gde_gpui

#endif // GDE_GPUI_LOG_H_
