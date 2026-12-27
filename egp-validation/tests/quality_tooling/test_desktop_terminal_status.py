"""Source controls for selected desktop exit status at ordinary workspace paths."""
from hashlib import sha256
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



HOST_UNIT = "core/egp_world/bridge/provider/editor_document_host.cpp"
HOST_HEADER = "core/egp_world/bridge/caller/editor_document_host.h"
BLOCKED = "if (release == Release::Blocked) { (void)iteration(); return false; }"
HOST_NO_OWNER = """
    if (!selected_commands) {
#ifdef TOOLS_ENABLED
        if (drain_editor) { return iteration() && finish_editor(); }
#endif
        return iteration();
    }
"""
HOST_END = """
#ifdef TOOLS_ENABLED
    if (leave && drain_editor) { return finish_editor(); }
#endif
"""
HOST_PREPASS = """
#ifdef TOOLS_ENABLED
    using Release = egp::bridge::EditorRelease::Mode;
    const auto finish_editor = [&status]() {
        EditorNode *node = EditorNode::get_singleton();
        if (!node) { return true; }
        auto &host = node->egp_documents();
        selected_busy = true;
        const bool keep_changes = status != Status::Ok && node->egp_release_has_changes();
        selected_busy = false;
        if (selected_end_pending) { end_selected(); }
        if (host.finish_desktop(keep_changes)) { return true; }
        status = Status::Failed;
        if (OS::get_singleton()->get_exit_code() == EXIT_SUCCESS) {
            OS::get_singleton()->set_exit_code(EXIT_FAILURE);
        }
        if (host.release_mode() == Release::Blocked) {
            ERR_PRINT("Selected project handback refused. Save changes and resolve ownership before using Project > Tools > Retry Selected Project Shutdown.");
        }
        return false;
    };
    const bool drain_editor = editor && EditorNode::get_singleton() &&
            DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER;
    if (drain_editor) {
        const auto release = EditorNode::get_singleton()->egp_documents().release_mode();
        """ + BLOCKED + """
        if (release == Release::Deferred || release == Release::Requested) {
            status = Status::Failed;
            return finish_editor();
        }
        const auto start = EditorNode::get_singleton()->egp_documents().drain_start();
        if (start && *start != Status::Ok && *start != Status::Refused && *start != Status::NoSelection) {
            status = *start;
            end_selected();
            return finish_editor();
        }
    }
#endif
"""


def select_host_projection(graph, has_header, has_source):
    declared = re.search(r"(?ms)^local units = \{\n(.*?)^\}", graph)
    assert declared, "missing selected provider inventory"
    units = re.findall(r'"([^"]+\.cpp)"', declared[1])
    assert len(set(units)) == len(units), "duplicate selected provider"
    if len(units) == 30:
        assert HOST_UNIT not in units and not has_header and not has_source, "mixed 30-provider host projection"
        return False
    assert len(units) == 31 and HOST_UNIT in units and has_header and has_source, "mixed 31-provider host projection"
    return True


PROJECT_HEADER = "core/egp_world/bridge/caller/editor_project.h"
PENDING_LEAVE = """
    bool leave = exit || pass != Status::Ok;
#ifdef TOOLS_ENABLED
    if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending()) {
        leave = true;
    }
#endif
"""
NORMAL_EXIT = "return (exit || (node && node->egp_exit_pending())) && finish_editor();"
OWNER_GUARD = "#ifdef EGP_SELECTED_DESKTOP\negp::bridge::PlayOwner *Main::selected_commands = nullptr;"


def editor_contract(header, host, project):
    node = compact(header)
    pending = "egp_exit_pending()" in node
    assert host or not (project or pending)
    if project:
        assert pending
        assert compact("""
            egp::bridge::EditorDocumentHost *egp_documents() {
                return egp_project_key ? egp_project.resolve(*egp_project_key) : nullptr;
            }
        """) in node
    elif host:
        assert compact("egp::bridge::EditorDocumentHost &egp_documents() { return egp_document_host; }") in node
    return pending


QUIT_POLICY = "core/egp_world/bridge/caller/editor_quit_policy.h"
CHECKED_BLOCK = """
        if (release == Release::Blocked) {
            if (host->in_dispatch()) {
                status = Status::Refused;
                return false;
            }
            const auto stop = host->drain_blocked_stop();
            if (stop && *stop != Status::Ok) {
                ERR_PRINT("Selected trial stop refused. The project is still held.");
            }
            (void)iteration();
            return false;
        }
"""
CHECKED_FINISH = """
        const bool pending = node->egp_exit_pending();
        const bool unconfirmed = !pending && status == Status::Ok && !EditorNode::is_cmdline_mode() && !node->is_exiting();
        const bool check = pending || status != Status::Ok || unconfirmed;
        bool keep_changes = check && !node->egp_exit_current();
        if (pending && status == Status::Ok && host->has_unsaved()) {
            keep_changes = true;
        }
        if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal) {
            node->egp_abandon_exit();
            node->show_warning(TTR("Changes were made after the exit decision. Review them and choose Quit or Reload again."));
            selected_busy = false;
            return false;
        }
        selected_busy = false;
        if (selected_commands || selected_end_pending) {
            end_selected();
        }
        selected_busy = true;
        if (check && !keep_changes) {
            keep_changes = (pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved() ||
                    (unconfirmed && node->egp_exit_pending());
        }
        selected_busy = false;
        if (keep_changes && pending && status == Status::Ok && host->release_mode() == Release::Normal) {
            node->egp_abandon_exit();
            selected_busy = true;
            node->show_warning(TTR("The editor changed while stopping. Review changes before exiting."));
            selected_busy = false;
            return false;
        }
        if (host->finish_desktop(keep_changes)) {
            selected_busy = true;
            if (unconfirmed && fixed_fps == -1 && quit_after > 0 && Engine::get_singleton()->_process_frames >= quit_after) {
                node->unload_editor_addons();
            }
            node->egp_finish_exit(status != Status::Ok);
            selected_busy = false;
            return true;
        }
        node->egp_abandon_exit();
"""
OLD_STOP = "if (selected_commands || selected_end_pending)"
PRESERVED_STOP = "if (selected_end_pending || (selected_commands && !preserve_trial))"
EARLY_VETO = "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()"
PRESERVED_FINISH = CHECKED_FINISH.replace(
    "selected_busy = false;\n        " + OLD_STOP,
    "const bool preserve_trial = " + EARLY_VETO + """;
        if (preserve_trial) { keep_changes = true; }
        selected_busy = false;
    """ + PRESERVED_STOP,
)
TIMED_EXIT = """
#ifdef TOOLS_ENABLED
    if (exit && quit_after_timeout && EditorNode::get_singleton()) {
#ifdef EGP_SELECTED_DESKTOP
        EditorNode *node = EditorNode::get_singleton();
        if (editor && DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER &&
                !EditorNode::is_cmdline_mode() && !node->is_exiting() && node->egp_documents()) {
            return exit;
        }
#endif
        EditorNode::get_singleton()->unload_editor_addons();
    }
#endif
    return exit;
"""


def check_stop(source):
    host = compact(source)
    assert body(host, "EditorDocumentHost::Tab EditorDocumentHost::held_trial(") == compact("""
        if (!state || !state->project || state->dispatching || !state->active || state->stop_requested ||
                release_mode() != EditorRelease::Mode::Blocked) { return {}; }
        return state->running;
    """)
    assert body(host, "bool EditorDocumentHost::request_blocked_stop(") == compact("""
        if (!held || held != held_trial()) { return false; }
        state->stop_requested = held;
        return true;
    """)
    assert body(host, "std::optional<Status> EditorDocumentHost::drain_blocked_stop(") == compact("""
        if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Blocked || !state->stop_requested) {
            return {};
        }
        const Tab held = state->stop_requested;
        state->stop_requested = {};
        return stop(held);
    """)
    assert body(host, "Status EditorDocumentHost::stop(") == compact("""
        if (!state) { return Status::Closed; }
        if (state->dispatching || !tab || tab != state->running) { return Status::Refused; }
        state->dispatching = true;
        const auto result = state->documents.stop(State::native(tab));
        if (result == Status::Ok) {
            cancel_start();
            state->stop_requested = {};
            state->running = {};
        }
        state->dispatching = false;
        return result;
    """)
    assert body(host, "bool EditorDocumentHost::finish_desktop(") == compact("""
        if (state && release_mode() == EditorRelease::Mode::Normal) { state->stop_requested = {}; }
        if (state) { state->discard_tab = {}; }
        cancel_start();
        return release.finish(state && state->dispatching, [this, keep_changes]() noexcept {
            return !keep_changes && shutdown();
        });
    """)


def check_cancel(source):
    assert body(compact(source), "constexpr bool cancel() noexcept") == compact("""
        if (current != Mode::Requested && current != Mode::Deferred) { return false; }
        current = Mode::Blocked;
        return true;
    """)


def check_decision(source):
    node = compact(source)
    assert body(node, "bool EditorNode::egp_release_has_changes()") == compact("""
        for (int i = 0; i < editor_data.get_editor_plugin_count(); ++i) {
            if (!editor_data.get_editor_plugin(i)->get_unsaved_status().is_empty()) { return true; }
        }
        return EditorUndoRedoManager::get_singleton()->is_history_unsaved(EditorUndoRedoManager::GLOBAL_HISTORY) ||
                _next_unsaved_scene(false) >= 0;
    """)
    assert body(node, "bool EditorNode::egp_exit_current()") == compact("""
        if (!egp_exit_pending()) { return !egp_release_has_changes(); }
        const auto now = _egp_legacy_state();
        return egp_exit_pending() && egp::bridge::editor_quit::current(egp_exit_state, now, egp_history_changed);
    """)
    assert body(node, "void EditorNode::_cancel_egp_retry()") == compact("""
        if (auto *host = egp_documents()) { (void)host->cancel_shutdown_retry(); }
        egp_abandon_exit();
    """)
    assert body(node, "void EditorNode::egp_finish_exit(") == compact("""
        const EGPExit action = egp_exit;
        egp_exit_state.clear();
        egp_exit = EGPExit::Idle;
        if (action == EGPExit::Idle) { return; }
        if (failed) {
            files_to_delete_on_exit.clear();
            const int previous = OS::get_singleton()->get_exit_code();
            _exit_editor(previous != EXIT_SUCCESS ? previous : (egp_exit_code != EXIT_SUCCESS ? egp_exit_code : EXIT_FAILURE));
        } else if (action == EGPExit::Quit) {
            _exit_editor(egp_exit_code);
        } else {
            _restart_editor(action == EGPExit::Manager);
        }
    """)


# Identical declarations across these revisions. Recognize only exact LF
# predecessors, never select the old expectation by absence of a guard.
ORIGINAL_NODE = "6f38bdb508ee6f1d0a3bd29a048e5da1718292614fe32f2bff143a21112c1857"
CACHE_NODE = "102109055fb9c3f65b7657ef52afdcd4cb4d6dea305e7d791436e72b5938c7ce"
ORIGINAL_MAIN = "2814958baeabca41538aaaadba7ea4024632c7db4c7eef1301a0ef2497cd5756"
CACHE_TEST = "!cmdline_mode && egp_project_key && tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE"
RETAIN = "tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()"


def check_traversal(source, cache, recent):
    node = compact(source)
    guard = "if (" + CACHE_TEST + ") { return true; }" if cache else ""
    assert body(node, "bool EditorNode::_is_closing_editor() const") == compact("""
        #ifdef EGP_SELECTED_DESKTOP
        """ + guard + """
        return egp::bridge::editor_quit::next_close(tab_closing_menu_option, SCENE_QUIT,
                PROJECT_QUIT_TO_PROJECT_MANAGER, PROJECT_RELOAD_CURRENT_PROJECT) == egp::bridge::editor_quit::NextClose::ResumeQuit;
        #else
        return tab_closing_menu_option == SCENE_QUIT || tab_closing_menu_option == PROJECT_QUIT_TO_PROJECT_MANAGER ||
                tab_closing_menu_option == PROJECT_RELOAD_CURRENT_PROJECT;
        #endif
    """)
    retained = """
        #ifdef EGP_SELECTED_DESKTOP
        if (""" + RETAIN + """) { _proceed_closing_scene_tabs(); break; }
        #endif
    """ if recent else ""
    discard = body(node, "void EditorNode::_discard_changes(")
    assert discard.startswith(compact("""
        switch (current_menu_option) {
            case SCENE_CLOSE:
            case SCENE_TAB_CLOSE: {
                """ + retained + """
                const String path = editor_data.get_scene_path(tab_closing_idx);
                if (!path.is_empty()) { _update_prev_closed_scenes(path, true); }
                if (!_is_closing_editor()) {
                    _remove_scene(tab_closing_idx);
                    scene_tabs->update_scene_tabs();
                }
                _proceed_closing_scene_tabs();
            } break;
            case SCENE_RELOAD_SAVED_SCENE:
    """))
    assert body(node, "void EditorNode::_proceed_closing_scene_tabs()").startswith(compact("""
        List<String>::Element *E = tabs_to_close.front();
        if (!E) {
            if (_is_closing_editor()) {
                current_menu_option = tab_closing_menu_option;
                _menu_option_confirm(tab_closing_menu_option, true);
            } else {
                current_menu_option = -1;
                save_confirmation->hide();
            }
            return;
        }
    """))
    assert body(node, "void EditorNode::_cancel_close_scene_tab()") == compact("""
        #ifdef EGP_SELECTED_DESKTOP
        if (auto *host = egp_documents(); !cmdline_mode && host && host->needs_handback() &&
                (_is_closing_editor() || tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE ||
                current_menu_option == SCENE_QUIT || current_menu_option == PROJECT_QUIT_TO_PROJECT_MANAGER ||
                current_menu_option == PROJECT_RELOAD_CURRENT_PROJECT || current_menu_option == TOOLS_CLEAR_PROJECT_CACHE)) {
            egp_abandon_exit();
        }
        #endif
        if (_is_closing_editor()) { tab_closing_menu_option = -1; }
        changing_scene = false;
        tabs_to_close.clear();
    """)


def editor_steps(pending, project, blocked, policy, preserve):
    prepass, ordinary = HOST_PREPASS, HOST_NO_OWNER
    if pending:
        prepass = prepass.replace("if (host.finish_desktop(keep_changes)) { return true; }", """
            if (host.finish_desktop(keep_changes)) {
                selected_busy = true;
                node->egp_finish_exit(status != Status::Ok);
                selected_busy = false;
                return true;
            }
        """).replace("const auto start =", """
            if (EditorNode::get_singleton()->egp_exit_pending()) {
                end_selected();
                return finish_editor();
            }
            const auto start =""")
        ordinary = ordinary.replace("return iteration() && finish_editor();", """
            const bool exit = iteration();
            EditorNode *node = EditorNode::get_singleton();
        """ + NORMAL_EXIT)
    if project:
        prepass = prepass.replace("auto &host = node->egp_documents();", """
            auto *host = node->egp_documents();
            if (!host) { return true; }
        """).replace("if (drain_editor) {", """
            if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr) {
        """).replace("EditorNode::get_singleton()->egp_documents().", "host->").replace("host.", "host->")
    if blocked:
        prepass = prepass.replace(BLOCKED, CHECKED_BLOCK)
    if policy:
        begin = prepass.index("const bool keep_changes")
        end = prepass.index("status = Status::Failed;", begin)
        prepass = prepass[:begin] + (PRESERVED_FINISH if preserve else CHECKED_FINISH) + prepass[end:]
        prepass = prepass.replace("if (EditorNode::get_singleton()->egp_exit_pending()) {\n                end_selected();",
                                  "if (EditorNode::get_singleton()->egp_exit_pending()) {")
    return prepass + ordinary


def check_main(source, host_enabled, pending=False, project=False, blocked=False, policy=False, preserve=False):
    assert source.count(OWNER_GUARD) == 1
    region = source.split(OWNER_GUARD)[1].split("bool Main::is_iterating()", 1)[0]
    blocks = (3 + int(pending)) if host_enabled else 0
    assert re.findall(r"(?m)^#.*", region) == ["#ifdef TOOLS_ENABLED", "#endif"] * blocks + ["#endif"]
    assert region.strip().endswith("}\n#endif")
    assert "bool Main::desktop_iteration(" in region

    main = compact(source)
    if policy:
        assert blocked
        impl = body(main, "bool Main::iteration_impl(")
        require_order(impl, """
            #ifdef TOOLS_ENABLED
            bool quit_after_timeout = false;
            #endif
            if ((quit_after > 0) && (Engine::get_singleton()->_process_frames >= quit_after)) {
                #ifdef TOOLS_ENABLED
                quit_after_timeout = true;
                #endif
                exit = true;
            }
        """, "if (fixed_fps != -1) { return exit; }", TIMED_EXIT)
        assert impl.endswith(compact(TIMED_EXIT))
        assert impl.count("unload_editor_addons()") == 1
    detach = "if (leave || selected_end_pending) { end_selected(); }"
    finish = HOST_END if host_enabled else ""
    expected = (
        "using egp::bridge::Status;" + NONTERMINAL + "status = Status::Ok;"
        + (editor_steps(pending, project, blocked, policy, preserve) if host_enabled else NO_OWNER)
        + """
        selected_busy = true;
        Status pass = Status::Ok;
        const bool exit = iteration_impl(&pass);
        selected_busy = false;
        if (pass == Status::Ok && selected_commands->selected_id() != selected_run) {
            pass = selected_commands->selected_id() ? Status::Stale : Status::Closed;
        }
        status = pass;
        """ + (PENDING_LEAVE if pending else LEAVE)
        + (finish + detach if policy else detach + finish) + "return leave;"
    )
    assert body(main, "bool Main::desktop_iteration(") == compact(expected), "desktop status flow for selected host projection"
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
        graph = (ENGINE / "xmake/main_providers.lua").read_text(encoding="utf-8")
        has_header = (ENGINE / HOST_HEADER).is_file()
        has_source = (ENGINE / HOST_UNIT).is_file()
        host = select_host_projection(graph, has_header, has_source)
        source = (ENGINE / "main/main.cpp").read_text(encoding="utf-8")
        project = (ENGINE / PROJECT_HEADER).is_file()
        header = (ENGINE / "editor/editor_node.h").read_text(encoding="utf-8") if host else ""
        pending = editor_contract(header, host, project)
        if host:
            with self.assertRaises(AssertionError):
                editor_contract(header, host, not project)

        caller = (ENGINE / HOST_HEADER).read_text(encoding="utf-8") if host else ""
        blocked = "drain_blocked_stop()" in caller
        policy = (ENGINE / QUIT_POLICY).is_file()
        self.assertEqual(policy, "bool egp_exit_current();" in header)
        self.assertEqual(policy, "void egp_abandon_exit();" in header)
        if blocked:
            self.assertTrue(project)
            self.assertIn("bool in_dispatch() const noexcept;", caller)

        node = (ENGINE / "editor/editor_node.cpp").read_text(encoding="utf-8") if policy else ""
        node_hash = sha256(node.encode()).hexdigest()
        cache = node_hash != ORIGINAL_NODE
        recent = cache and node_hash != CACHE_NODE
        preserve = policy and (cache or sha256(source.encode()).hexdigest() != ORIGINAL_MAIN)

        def check(candidate):
            check_main(candidate, host, pending, project, blocked, policy, preserve)

        start_tail = "#ifdef TOOLS_ENABLED" if host else "\tif (!selected_commands)"
        leave_tail = "#ifdef TOOLS_ENABLED" if host and not policy else "return leave;"
        release = "if (leave || selected_end_pending) {\n\t\tend_selected();\n\t}\n" + ("\t" if not host or policy else "") + leave_tail
        leave = LEAVE.removeprefix("const ") if pending else LEAVE
        self.mutate(check, source, [
            (OWNER_GUARD, OWNER_GUARD.replace("EGP_SELECTED_DESKTOP", "TOOLS_ENABLED")),
            ("status = Status::Refused;\n\t\treturn false;", "status = Status::Refused;\n\t\treturn true;"),
            (f"status = Status::Ok;\n{start_tail}",
             f"status = Status::Failed;\n{start_tail}"),
            (leave, leave.replace(" || pass != Status::Ok", "")),
            ("const bool exit = iteration_impl(nullptr);", "const bool exit = iteration_impl(&pass);"),
            (release, release.replace("leave || selected_end_pending", "selected_end_pending")),
        ])
        with self.assertRaises(AssertionError):
            check_main(source, not host, pending, project)
        for header, unit in ((not has_header, has_source), (has_header, not has_source)):
            with self.subTest(header=header, unit=unit), self.assertRaises(AssertionError):
                select_host_projection(graph, header, unit)
        if host:
            self.mutate(check, source, [
                ("status = *start;\n\t\t\tend_selected();", "status = Status::Ok;\n\t\t\tend_selected();"),
                ("*start != Status::Refused && ", ""),
                ("*start != Status::NoSelection", "true"),
                ("\n\t\treturn false;\n\t};\n\tconst bool drain_editor",
                 "\n\t\tstatus = Status::Ok;\n\t\treturn false;\n\t};\n\tconst bool drain_editor"),
                ("if (leave && drain_editor) {\n\t\treturn finish_editor();\n\t}",
                 "if (leave && drain_editor) {\n\t\t(void)finish_editor();\n\t}"),
                ("status = pass;\n\t" + leave, "status = Status::Ok;\n\t" + leave),
                ("release == Release::Deferred || release == Release::Requested", "release == Release::Requested"),
                ("(void)iteration();\n\t\t\treturn false;", "return finish_editor();"),
                ("OS::get_singleton()->set_exit_code(EXIT_FAILURE);\n\t\t}\n\t\tif (host",
                 "return true;\n\t\t}\n\t\tif (host"),
            ])

        if host and not pending:
            self.mutate(check, source, [
                ("return iteration() && finish_editor();", "return iteration();"),
                ("return iteration() && finish_editor();", "return iteration() || finish_editor();"),
                ("return iteration() && finish_editor();", "return finish_editor() && iteration();"),
                ("if (host.finish_desktop(keep_changes)) {\n\t\t\treturn true;\n\t\t}",
                 "if (host.finish_desktop(keep_changes)) {\n\t\t\tstatus = Status::Ok;\n\t\t\treturn true;\n\t\t}"),
            ])
        if pending:
            stop = "if (leave || selected_end_pending) {\n\t\tend_selected();\n\t}\n"
            handback = "#ifdef TOOLS_ENABLED\n\tif (leave && drain_editor) {\n\t\treturn finish_editor();\n\t}\n#endif\n"
            with self.assertRaises(AssertionError):
                check_main(source, host, False, project)
            self.mutate(check, source, [
                ((handback + "	" + stop, stop + handback) if policy else (stop + handback, handback + stop)),
                (NORMAL_EXIT, "return exit && finish_editor();"),
                (NORMAL_EXIT, "return finish_editor() && exit;"),
                (NORMAL_EXIT, "return exit || (node && node->egp_exit_pending());"),
                ("if (EditorNode::get_singleton()->egp_exit_pending()) {", "if (false) {"),
                ("if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending())",
                 "if (drain_editor)"),
                ("node->egp_finish_exit(status != Status::Ok);", "node->egp_finish_exit(false);"),
                ("node->egp_finish_exit(status != Status::Ok);", ""),
                ("if (!node) {\n\t\t\treturn true;\n\t\t}\n\t\tauto", "auto"),
                ("if (leave && drain_editor)", "if (drain_editor)"),
            ])
        if pending and not policy:
            self.mutate(check, source, [
                ("if (EditorNode::get_singleton()->egp_exit_pending()) {\n\t\t\tend_selected();",
                 "if (EditorNode::get_singleton()->egp_exit_pending()) {"),
            ])
        if project:
            self.mutate(check, source, [
                ("if (!host) {\n\t\t\treturn true;\n\t\t}", ""),
                ("drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr",
                 "EditorNode::get_singleton()->egp_documents()"),
                ("if (host->finish_desktop(keep_changes))", "if (true)"),
                ("const auto start = host->drain_start();", "const auto start = Status::Ok;"),
            ])

        if blocked:
            self.mutate(check, source, [
                ("if (host->in_dispatch())", "if (false)"),
                ("const auto stop = host->drain_blocked_stop();", ""),
                ("if (stop && *stop != Status::Ok)", "if (stop)"),
                ("Selected trial stop refused. The project is still held.", ""),
            ])
            release_header = ENGINE / "core/egp_world/bridge/caller/editor_release.h"
            self.mutate(check_cancel, release_header.read_text(encoding="utf-8"), [
                (" && current != Mode::Deferred", ""),
                ("current = Mode::Blocked;", "current = Mode::Normal;"),
            ])
            stop_guard = ("Status EditorDocumentHost::stop(const Tab &tab) noexcept {\n"
                          "\tif (!state) {\n\t\treturn Status::Closed;\n\t}\n"
                          "\tif (state->dispatching || !tab || tab != state->running)")
            self.mutate(check_stop, (ENGINE / HOST_UNIT).read_text(encoding="utf-8"), [
                ("!held || held != held_trial()", "!held"),
                ("const Tab held = state->stop_requested;\n\tstate->stop_requested = {};", "const Tab held = state->stop_requested;"),
                (stop_guard, stop_guard.replace(" || tab != state->running", "")),
                ("if (result == Status::Ok) {\n\t\tcancel_start();", "if (true) {\n\t\tcancel_start();"),
                ("cancel_start();\n\treturn release.finish", "return release.finish"),
            ])
        if policy:
            self.assertIn("bool cancel_shutdown_retry() noexcept { return release.cancel(); }", caller)
            self.mutate(check, source, [
                (" || unconfirmed;", ";"),
                ("(unconfirmed && node->egp_exit_pending())", "false"),
                ("if (check && !keep_changes)", "if (false)"),
                (PRESERVED_STOP if preserve else OLD_STOP, "if (selected_end_pending)"),
                ("node->egp_abandon_exit();\n\t\tstatus = Status::Failed;", "status = Status::Failed;"),
                ("if (unconfirmed && fixed_fps == -1 && quit_after > 0", "if (quit_after > 0"),
                ("node->unload_editor_addons();", ""),
                ("quit_after_timeout = true;", ""),
                ("exit && quit_after_timeout && EditorNode::get_singleton()", "exit && EditorNode::get_singleton()"),
                ("&& !node->is_exiting() && node->egp_documents()", ""),
                ("EditorNode::get_singleton()->unload_editor_addons();", ""),
                ("status = Status::Failed;\n\t\tif (OS::get_singleton()->get_exit_code() == EXIT_SUCCESS)",
                 "status = Status::Failed;\n\t\tif (true)"),
            ])
            if preserve:
                self.mutate(check, source, [
                    (EARLY_VETO, "false"),
                    (EARLY_VETO, "unconfirmed && host->release_mode() == Release::Normal"),
                    (EARLY_VETO, "host->has_unsaved()"),
                    ("if (preserve_trial) {\n\t\t\tkeep_changes = true;", "if (preserve_trial) {"),
                    (PRESERVED_STOP, OLD_STOP),
                    (PRESERVED_STOP, "if (selected_commands && !preserve_trial)"),
                    ("if (preserve_trial) {", "if (preserve_trial) {\n\t\t\tend_selected();"),
                    ("node->egp_abandon_exit();\n\t\tstatus = Status::Failed;",
                     "node->egp_abandon_exit();\n\t\tstatus = Status::Ok;"),
                    ("|| !node->egp_exit_current() || host->has_unsaved() ||", "|| !node->egp_exit_current() ||"),
                ])
                with self.assertRaises(AssertionError):
                    check_main(source, host, pending, project, blocked, policy, False)
            traversal_changes = [
                ("_update_prev_closed_scenes(path, true);", ""),
                ("_remove_scene(tab_closing_idx);", ""),
                ("_menu_option_confirm(tab_closing_menu_option, true);", ""),
                ("if (_is_closing_editor()) {\n\t\ttab_closing_menu_option = -1;", "if (false) {"),
                ("return tab_closing_menu_option == SCENE_QUIT ||", "return false ||"),
            ]
            if cache:
                traversal_changes.extend([
                    (CACHE_TEST, "false"),
                    (CACHE_TEST, "tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE"),
                ])
            if recent:
                traversal_changes.extend([
                    (RETAIN, "false"),
                    (RETAIN, "_is_closing_editor()"),
                    (RETAIN + ") {\n\t\t\t\t_proceed_closing_scene_tabs();",
                     RETAIN + ") {\n\t\t\t\t_remove_scene(tab_closing_idx);"),
                ])
            self.mutate(lambda candidate: check_traversal(candidate, cache, recent), node, traversal_changes)
            self.mutate(check_decision, node, [
                ("return !egp_release_has_changes();", "return true;"),
                ("if (!editor_data.get_editor_plugin(i)->get_unsaved_status().is_empty())", "if (false)"),
                ("(void)host->cancel_shutdown_retry();", ""),
                ("previous != EXIT_SUCCESS ? previous : ", ""),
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
