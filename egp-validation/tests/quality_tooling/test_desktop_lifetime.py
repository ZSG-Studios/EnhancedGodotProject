"""Check the selected desktop lifecycle on an engine-shaped source tree."""

from pathlib import Path
import re
import unittest


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"


def read(path):
    return (ENGINE / path).read_text(encoding="utf-8")


def function(source, signature):
    start = source.index(signature)
    end = re.search(r"^}", source[start:], re.MULTILINE)
    if end is None:
        raise AssertionError(f"Missing closing boundary for {signature}")
    return source[start : start + end.end()]


def compact(source):
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", source))


def ordered(source, *markers):
    remaining = compact(source)
    for marker in markers:
        _, found, remaining = remaining.partition(compact(marker))
        if not found:
            raise AssertionError(f"Missing or out of order: {marker}")


def exactly(source, marker, count=1):
    if compact(source).count(compact(marker)) != count:
        raise AssertionError(f"Expected {count} occurrences of {marker}")


def check_admission(main):
    startup = function(main, "int Main::start()")
    ordered(
        startup,
        "ERR_FAIL_COND_V(!_start_success, EXIT_FAILURE);",
        "main_timer_sync.init(OS::get_singleton()->get_ticks_usec());",
        "OS::get_singleton()->set_main_loop(main_loop);",
    )
    launch = function(main, "egp::bridge::Status Main::begin_selected(")
    exactly(launch, "get_ticks_usec()")
    exactly(launch, "begin_editor_launch(")
    ordered(
        launch,
        "if (selected_commands || selected_busy || is_iterating()) { return Status::Refused; }",
        "selected_busy = true;",
        "begin_editor_launch(commands, input, OS::get_singleton()->get_ticks_usec());",
        "const auto id = commands.selected_id();",
        "status == Status::Ok && id && commands.observe(initial) == Status::NoSample && !initial.last_update && !initial.live.completed;",
        "selected_busy = false;",
        "const bool cancelled = selected_end_pending; selected_end_pending = false;",
        "if (status != Status::Ok) { return status; }",
        "if (!ready || cancelled) { if (id) { (void)commands.stop_selected(id); } return cancelled ? Status::Closed : Status::Failed; }",
        "selected_run = id; selected_commands = &commands; return Status::Ok;",
    )
    exactly(launch, "selected_commands = &commands;")


def check_pump(main):
    desktop = function(main, "bool Main::desktop_iteration(")
    ordinary = function(main, "bool Main::iteration()")
    implementation = function(main, "bool Main::iteration_impl(")
    exactly(desktop, "iteration_impl(")
    exactly(desktop, "iteration();")
    exactly(ordinary, "iteration_impl(")
    exactly(implementation, "outer_update_us(")
    exactly(implementation, "main_timer_sync.advance(")
    ordered(
        desktop,
        "if (selected_busy || is_iterating()) { status = Status::Refused; return false; }",
        "status = Status::Ok; if (!selected_commands) { return iteration(); }",
        "selected_busy = true; Status pass = Status::Ok; const bool exit = iteration_impl(&pass); selected_busy = false;",
        "status = pass; const bool leave = exit || pass != Status::Ok;",
        "if (leave || selected_end_pending) { end_selected(); } return leave;",
    )
    ordered(
        ordinary,
        "#ifdef EGP_SELECTED_DESKTOP",
        "const bool nested = selected_busy; selected_busy = true;",
        "const bool exit = iteration_impl(nullptr); selected_busy = nested;",
        "if (!nested && selected_end_pending) { end_selected(); } return exit;",
    )
    ordered(
        implementation,
        "iterating++; const uint64_t ticks = OS::get_singleton()->get_ticks_usec();",
        "#ifdef EGP_SELECTED_DESKTOP",
        "if (pass) { using egp::bridge::Status;",
        "*pass = selected_commands->selected_id() == selected_run ? selected_commands->outer_update_us(ticks) : Status::Stale;",
        "if (*pass != Status::Ok) { --iterating; return true; } }",
        "#endif",
        "Engine::get_singleton()->_frame_ticks = ticks; main_timer_sync.set_cpu_ticks_usec(ticks);",
        "main_timer_sync.advance(physics_step, physics_ticks_per_second);",
    )
    before_frame = implementation.split("Engine::get_singleton()->_frame_ticks", 1)[0]
    exactly(before_frame, "get_ticks_usec()")


def check_shutdown(main):
    cleanup = function(main, "void Main::cleanup(bool p_force)")
    ordered(
        cleanup,
        "Thread::make_main_thread(); #ifdef EGP_SELECTED_DESKTOP end_selected(); #endif",
        "delete_main_loop();",
        "OS::get_singleton()->finalize();",
    )
    exactly(cleanup, "end_selected();")


def check_platform(run):
    exactly(run, "Main::desktop_iteration(")
    exactly(run, "Main::iteration()")
    exactly(run, "process_events();", 2 if "joypad_sdl->process_events" in run else 1)
    ordered(
        run,
        "if (!main_loop) { #ifdef EGP_SELECTED_DESKTOP Main::end_selected(); #endif return; }",
        "main_loop->initialize();",
        "while (true)",
        "DisplayServer::get_singleton()->process_events();",
        "#ifdef EGP_SELECTED_DESKTOP",
        "const bool exit = Main::desktop_iteration(status);",
        "if (exit) { #else if (Main::iteration()) { #endif break; }",
        "} #ifdef EGP_SELECTED_DESKTOP Main::end_selected(); #endif main_loop->finalize();",
    )
    if "joypad_sdl->process_events" in run:
        ordered(run, "DisplayServer::get_singleton()->process_events();",
                "joypad_sdl->process_events();", "Main::desktop_iteration(status);")


def check_default(xmake):
    ordered(
        xmake,
        'option("egp_selected_desktop") set_default(false)',
        'local selected_desktop = has_config("egp_selected_desktop")',
        'if selected_desktop then includes(path.join(helper_root, "main_providers.lua")) end',
        'target("egp-engine")',
        'add_deps("egp-engine-generated") if selected_desktop then',
        'add_deps("egp-selected-world-objects") add_defines("EGP_SELECTED_DESKTOP")',
    )
    exactly(xmake, 'add_defines("EGP_SELECTED_DESKTOP")')


class DesktopLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = read("main/main.cpp")
        cls.xmake = read("xmake.lua")
        cls.windows = function(read("platform/windows/os_windows.cpp"), "void OS_Windows::run()")
        cls.linux = function(read("platform/linuxbsd/os_linuxbsd.cpp"), "void OS_LinuxBSD::run()")

    def test_admission(self):
        check_admission(self.main)

    def test_one_tick_source_and_no_double_dispatch(self):
        check_pump(self.main)

    def test_stop_before_cleanup(self):
        check_shutdown(self.main)

    def test_platform_loop_lifecycle(self):
        for name in ("windows", "linux"):
            with self.subTest(platform=name):
                check_platform(getattr(self, name))

    def test_default_remains_opt_in(self):
        check_default(self.xmake)

    def test_directed_mutations(self):
        probes = (
            (check_admission, self.main, "ERR_FAIL_COND_V(!_start_success, EXIT_FAILURE);", ""),
            (check_admission, self.main, "&& !initial.live.completed", ""),
            (check_admission, self.main, "if (!ready || cancelled)", "if (!ready)"),
            (check_admission, self.main, "return status;\n\t}\n\tif (!ready", "return Status::Ok;\n\t}\n\tif (!ready"),
            (check_pump, self.main, "outer_update_us(ticks)", "outer_update_us(OS::get_singleton()->get_ticks_usec())"),
            (check_pump, self.main, "iteration_impl(nullptr)", "iteration_impl(&pass)"),
            (check_pump, self.main, "const bool exit = iteration_impl(&pass);", "iteration_impl(&pass); const bool exit = iteration_impl(&pass);"),
            (check_pump, self.main, "return iteration();", "iteration();"),
            (check_pump, self.main, "--iterating;\n\t\t\treturn true;", "--iterating;"),
            (check_shutdown, self.main, "Thread::make_main_thread();\n#ifdef EGP_SELECTED_DESKTOP\n\tend_selected();", "Thread::make_main_thread();\n#ifdef EGP_SELECTED_DESKTOP"),
            (check_platform, self.windows, "main_loop->initialize();", ""),
            (check_platform, self.linux, "const bool exit = Main::desktop_iteration(status);", "Main::iteration(); const bool exit = Main::desktop_iteration(status);"),
            (check_platform, self.linux, "if (Main::iteration())", "if (exit)"),
            (check_platform, self.windows, "Main::end_selected();\n#endif\n\tmain_loop->finalize();", "main_loop->finalize();\n\tMain::end_selected();\n#endif"),
            (check_default, self.xmake, 'option("egp_selected_desktop")\n    set_default(false)', 'option("egp_selected_desktop")\n    set_default(true)'),
        )
        for check, source, original, replacement in probes:
            with self.subTest(mutation=original):
                self.assertEqual(source.count(original), 1)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
