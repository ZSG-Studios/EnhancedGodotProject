"""Source controls for selected desktop exit status at ordinary workspace paths."""
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
PLATFORMS = {
    "OS_Windows": "platform/windows/os_windows.cpp",
    "OS_LinuxBSD": "platform/linuxbsd/os_linuxbsd.cpp",
}
SELECTED = re.compile(r"(?ms)^#ifdef EGP_SELECTED_DESKTOP\n(.*?)^#endif\n")
EXIT_GUARD = "if (exit && get_exit_code() == EXIT_SUCCESS) { set_exit_code(EXIT_FAILURE); }"
STATUS = "if (status != egp::bridge::Status::Ok)"
DIAGNOSTIC = 'ERR_PRINT("Selected desktop update returned status " + itos(static_cast<int>(status)) + ".");'
DISPATCH = "const bool exit = Main::desktop_iteration(status);"
CALLER_INCLUDE = '#ifdef EGP_SELECTED_DESKTOP\n#include "editor_mixed.h"\n#endif'
STATUS_SAVE = '#pragma push_macro("Status")\n#undef Status'
STATUS_RESTORE = '#pragma pop_macro("Status")'
NO_OWNER = "if (!selected_commands) { return iteration(); }"
NONTERMINAL = "if (selected_busy || is_iterating()) { status = Status::Refused; return false; }"
LEAVE = "const bool leave = exit || pass != Status::Ok;"


def projection(source, enabled):
    def select(match):
        variants = match[1].split("#else\n")
        assert len(variants) <= 2, "ambiguous desktop feature block"
        return variants[0] if enabled else variants[1] if len(variants) == 2 else ""
    return compact(SELECTED.sub(select, source))


def check_platform(source, platform):
    name = f"void {platform}::run()"
    events = "DisplayServer::get_singleton()->process_events();"
    assert source.count('#include "editor_mixed.h"') == 1
    assert f'#include "main/main.h"\n{CALLER_INCLUDE}\n' in source
    save_status = restore_status = ""
    if platform == "OS_LinuxBSD":
        events += "#ifdef SDL_ENABLED if (joypad_sdl) { joypad_sdl->process_events(); } #endif"
        save_status, restore_status = STATUS_SAVE, STATUS_RESTORE
        assert f'#ifdef EGP_SELECTED_DESKTOP\n{save_status}\n\t\tegp::bridge::Status status{{}};' in source
        assert f'\n{restore_status}\n\t\tif (exit) {{\n#else\n' in source
    selected = projection(source, True)
    enabled = body(selected, name)
    assert enabled == compact(f"""
        if (!main_loop) {{ Main::end_selected(); return; }}
        main_loop->initialize();
        while (true) {{
            GodotProfileFrameMark;
            GodotProfileZone("{platform}::run");
            {events}
            {save_status}
            egp::bridge::Status status{{}};
            {DISPATCH}
            {STATUS} {{ {EXIT_GUARD} {DIAGNOSTIC} }}
            {restore_status}
            if (exit) {{ break; }}
        }}
        Main::end_selected();
        main_loop->finalize();
    """)
    disabled = projection(source, False)
    assert body(disabled, name) == compact(f"""
        if (!main_loop) {{ return; }}
        main_loop->initialize();
        while (true) {{
            GodotProfileFrameMark;
            GodotProfileZone("{platform}::run");
            {events}
            if (Main::iteration()) {{ break; }}
        }}
        main_loop->finalize();
    """)
    assert "Main::desktop_iteration(" not in disabled
    assert '#include"editor_mixed.h"' not in disabled
    assert selected.count("Main::desktop_iteration(") == 1


def check_main(source):
    main = compact(source)
    require_order(
        body(main, "bool Main::desktop_iteration("),
        NONTERMINAL, "status = Status::Ok;", NO_OWNER,
        "const bool exit = iteration_impl(&pass);",
        "if (pass == Status::Ok && selected_commands->selected_id() != selected_run) {"
        "pass = selected_commands->selected_id() ? Status::Stale : Status::Closed; }",
        "status = pass;", LEAVE,
        "if (leave || selected_end_pending) { end_selected(); } return leave;",
    )
    require_order(
        body(main, "bool Main::iteration()"),
        "const bool exit = iteration_impl(nullptr);",
        "if (!nested && selected_end_pending) { end_selected(); } return exit;",
    )
    require_order(
        body(main, "bool Main::iteration_impl("),
        "if (pass) { using egp::bridge::Status;"
        "*pass = selected_commands->selected_id() == selected_run ? selected_commands->outer_update_us(ticks) : Status::Stale;"
        "if (*pass != Status::Ok) { --iterating; return true; } }",
    )


def check_headless_graph(graph, engine_graph, layout):
    target = graph.split('target("egp-world-headless")', 1)[1].split("target_end()", 1)[0]
    assert compact(target) == compact("""
        set_kind("binary")
        world_target()
        add_files(path.join(root, "egp-validation/tests/native_world/main.cpp"))
        add_deps("egp-world")
        if is_plat("linux") then add_ldflags("-pthread") end
    """)
    for name in ("EGP_SELECTED_DESKTOP", "egp-selected-world-objects", "desktop_iteration"):
        assert name not in graph
    require_order(compact(engine_graph), 'option("egp_selected_desktop") set_default(false)',
                  'local selected_desktop = has_config("egp_selected_desktop")',
                  'if selected_desktop then add_deps("egp-selected-world-objects") add_defines("EGP_SELECTED_DESKTOP")')
    assert compact(layout).count(compact('assert(profile().name == "editor" and profile().tools and not config.get("egp_engine_tests"),')) == 1


class DesktopTerminalSourceTests(unittest.TestCase):
    def mutate(self, check, source, changes):
        check(source)
        for before, after in changes:
            with self.subTest(change=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    check(source.replace(before, after, 1))

    def test_both_platforms_write_only_for_a_non_ok_terminal_success_code(self):
        for platform, path in PLATFORMS.items():
            with self.subTest(platform=platform):
                self.mutate(
                    lambda candidate: check_platform(candidate, platform),
                    (ENGINE / path).read_text(encoding="utf-8"),
                    [
                        ("if (exit && get_exit_code() == EXIT_SUCCESS)", "if (get_exit_code() == EXIT_SUCCESS)"),
                        ("if (exit && get_exit_code() == EXIT_SUCCESS)", "if (exit)"),
                        ("set_exit_code(EXIT_FAILURE);", "set_exit_code(EXIT_SUCCESS);"),
                        (STATUS, "if (status == egp::bridge::Status::Ok)"),
                        ("if (exit) {", "if (status != egp::bridge::Status::Ok) {"),
                        (DISPATCH, "const bool exit = Main::iteration();"),
                        (DISPATCH, DISPATCH + "\n\t\tMain::desktop_iteration(status);"),
                        (CALLER_INCLUDE, '#include "editor_mixed.h"'),
                        (CALLER_INCLUDE, '#include "core/os/os.h"\n' + CALLER_INCLUDE),
                        ("\n\tMain::end_selected();\n#endif\n\tmain_loop->finalize();",
                         "\n\tmain_loop->finalize();\n#endif\n\tMain::end_selected();"),
                        ("#else\n\t\tif (Main::iteration()) {", "#else\n\t\tif (Main::desktop_iteration(status)) {"),
                    ] + ([
                        (STATUS_SAVE, "#undef Status"),
                        (STATUS_SAVE, '#pragma push_macro("Status")'),
                        (STATUS_RESTORE, ""),
                        (STATUS_RESTORE, '#pragma pop_macro("Other")'),
                        (STATUS_SAVE, STATUS_SAVE + "\n#pragma unrelated"),
                        (f"\n{STATUS_RESTORE}\n\t\tif (exit) {{",
                         f"\n\t\tif (exit) {{\n{STATUS_RESTORE}"),
                    ] if platform == "OS_LinuxBSD" else []),
                )

    def test_main_ordinary_quit_nonterminal_refusal_and_terminal_failures(self):
        self.mutate(check_main, (ENGINE / "main/main.cpp").read_text(encoding="utf-8"), [
            ("status = Status::Refused;\n\t\treturn false;", "status = Status::Refused;\n\t\treturn true;"),
            ("status = Status::Ok;\n\tif (!selected_commands)", "status = Status::Failed;\n\tif (!selected_commands)"),
            (LEAVE, "const bool leave = exit;"),
            ("const bool exit = iteration_impl(nullptr);", "const bool exit = iteration_impl(&pass);"),
            ("if (leave || selected_end_pending) {\n\t\tend_selected();\n\t}\n\treturn leave;",
             "if (selected_end_pending) { end_selected(); }\n\treturn leave;"),
        ])

    def test_exit_status_reaches_the_existing_process_return(self):
        header = compact((ENGINE / "core/os/os.h").read_text(encoding="utf-8"))
        implementation = compact((ENGINE / "core/os/os.cpp").read_text(encoding="utf-8"))
        self.assertIn("int_exit_code=EXIT_SUCCESS;", header)
        self.assertEqual(body(implementation, "int OS::get_exit_code() const"), "return_exit_code;")
        self.assertEqual(body(implementation, "void OS::set_exit_code(int p_code)"), "_exit_code=p_code;")
        for name in ("windows/godot_windows.cpp", "linuxbsd/godot_linuxbsd.cpp"):
            with self.subTest(entry=name):
                def check(source):
                    require_order(compact(source),
                                  "if (Main::start() == EXIT_SUCCESS) { os.run(); } else { os.set_exit_code(EXIT_FAILURE); }",
                                  "Main::cleanup();", "return os.get_exit_code();")
                self.mutate(check, (ENGINE / "platform" / name).read_text(encoding="utf-8"), [
                    ("return os.get_exit_code();", "return EXIT_SUCCESS;"),
                ])

    def test_default_and_world_headless_graph_keep_the_ordinary_route(self):
        graph = (ROOT / "egp-tools/xmake/native_world.lua").read_text(encoding="utf-8")
        engine_graph = (ENGINE / "xmake.lua").read_text(encoding="utf-8")
        layout = (ENGINE / "xmake/graph.lua").read_text(encoding="utf-8")
        check_headless_graph(graph, engine_graph, layout)
        for name, original, mutated in [
            ("headless dependency", graph, graph.replace('add_deps("egp-world")', 'add_deps("egp-selected-world-objects")', 1)),
            ("headless macro", graph, graph.replace('target("egp-world-headless")',
                                                    'target("egp-world-headless") add_defines("EGP_SELECTED_DESKTOP")', 1)),
            ("desktop default", engine_graph, engine_graph.replace('option("egp_selected_desktop")\n    set_default(false)',
                                                                  'option("egp_selected_desktop")\n    set_default(true)', 1)),
            ("editor restriction", layout, layout.replace('profile().name == "editor" and ', "", 1)),
        ]:
            with self.subTest(mutation=name):
                self.assertNotEqual(original, mutated)
                with self.assertRaises(AssertionError):
                    check_headless_graph(mutated if name.startswith("headless") else graph,
                                         mutated if name == "desktop default" else engine_graph,
                                         mutated if name == "editor restriction" else layout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
