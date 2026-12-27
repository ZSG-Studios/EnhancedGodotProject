"""Source controls for the joined 1138 and 1184 selected desktop barrier."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
MAIN = ENGINE / "main/main.cpp"
HOST = ENGINE / "core/egp_world/bridge/provider/editor_document_host.cpp"
EDITOR = ENGINE / "editor/editor_node.cpp"
PLATFORMS = ("platform/linuxbsd/os_linuxbsd.cpp", "platform/windows/os_windows.cpp")

DESKTOP = "bool Main::desktop_iteration("
ENTRY = """
    using egp::bridge::Status;
    if (selected_busy || is_iterating()) { status = Status::Refused; return false; }
    status = Status::Ok;
    #ifdef TOOLS_ENABLED
    using Release = egp::bridge::EditorRelease::Mode;
"""
FINISH = "const auto finish_editor = [&status]()"
HOST_GATE = """
    const bool drain_editor = editor && EditorNode::get_singleton() &&
            DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER;
    if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr) {
        const auto release = host->release_mode();
"""
BLOCKED = """
    if (release == Release::Blocked) {
        if (host->in_dispatch()) { status = Status::Refused; return false; }
        const auto stop = host->drain_blocked_stop();
        if (stop && *stop != Status::Ok) {
            ERR_PRINT("Selected trial stop refused. The project is still held.");
        }
        (void)iteration();
        return false;
    }
"""
RETRY = """
    if (release == Release::Deferred || release == Release::Requested) {
        status = Status::Failed;
        return finish_editor();
    }
"""
EXIT = """
    if (EditorNode::get_singleton()->egp_exit_pending()) {
        return finish_editor();
    }
"""
NORMAL = """
    const auto start = host->drain_start();
    if (start && *start != Status::Ok && *start != Status::Refused && *start != Status::NoSelection) {
        status = *start;
        end_selected();
        return finish_editor();
    }
"""
PASS = """
    }
    #endif
    if (!selected_commands) {
    #ifdef TOOLS_ENABLED
        if (drain_editor) {
            const bool exit = iteration();
            EditorNode *node = EditorNode::get_singleton();
            return (exit || (node && node->egp_exit_pending())) && finish_editor();
        }
    #endif
        return iteration();
    }
    selected_busy = true;
    Status pass = Status::Ok;
    const bool exit = iteration_impl(&pass);
    selected_busy = false;
"""
TERMINAL = """
    if (pass == Status::Ok && selected_commands->selected_id() != selected_run) {
        pass = selected_commands->selected_id() ? Status::Stale : Status::Closed;
    }
    status = pass;
    bool leave = exit || pass != Status::Ok;
    #ifdef TOOLS_ENABLED
    if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending()) {
        leave = true;
    }
    #endif
    #ifdef TOOLS_ENABLED
    if (leave && drain_editor) { return finish_editor(); }
    #endif
    if (leave || selected_end_pending) { end_selected(); }
    return leave;
"""
BORROW = """
    EditorNode *node = EditorNode::get_singleton();
    if (!node) { return true; }
    auto *host = node->egp_documents();
    if (!host) { return true; }
"""
FIRST_VETO = """
    selected_busy = true;
    const bool pending = node->egp_exit_pending();
    const bool unconfirmed = !pending && status == Status::Ok && !EditorNode::is_cmdline_mode() && !node->is_exiting();
    const bool check = pending || status != Status::Ok || unconfirmed;
    bool keep_changes = check && !node->egp_exit_current();
    if (pending && status == Status::Ok && host->has_unsaved()) { keep_changes = true; }
    if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal) {
        node->egp_abandon_exit();
        node->show_warning(TTR("Changes were made after the exit decision. Review them and choose Quit or Reload again."));
        selected_busy = false;
        return false;
    }
"""
END_BORROW = """
    selected_busy = false;
    if (selected_commands || selected_end_pending) { end_selected(); }
"""
PRESERVE_TRIAL = """
    const bool preserve_trial = unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved();
    if (preserve_trial) { keep_changes = true; }
"""
PRESERVED_STOP = 'if (selected_end_pending || (selected_commands && !preserve_trial)) { end_selected(); }'
PRESERVED_END = PRESERVE_TRIAL + "selected_busy = false;" + PRESERVED_STOP
LATE_VETO = """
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
"""
FINISH_SUCCESS = """
    if (host->finish_desktop(keep_changes)) {
        selected_busy = true;
        if (unconfirmed && fixed_fps == -1 && quit_after > 0 && Engine::get_singleton()->_process_frames >= quit_after) {
            node->unload_editor_addons();
        }
        node->egp_finish_exit(status != Status::Ok);
        selected_busy = false;
        return true;
    }
"""
FINISH_FAILURE = """
    node->egp_abandon_exit();
    status = Status::Failed;
    if (OS::get_singleton()->get_exit_code() == EXIT_SUCCESS) {
        OS::get_singleton()->set_exit_code(EXIT_FAILURE);
    }
    if (host->release_mode() == Release::Blocked) {
        ERR_PRINT("Selected project handback refused. Save changes and resolve ownership before using Project > Tools > Retry Selected Project Shutdown.");
    }
    return false;
"""
FAILED_UPDATE = """
    *pass = selected_commands->selected_id() == selected_run ?
            selected_commands->outer_update_us(ticks) : Status::Stale;
    if (*pass != Status::Ok) { --iterating; return true; }
"""
TIMEOUT_HANDOFF = """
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
"""
PLATFORM_STATUS = """
    const bool exit = Main::desktop_iteration(status);
    if (status != egp::bridge::Status::Ok) {
        if (exit && get_exit_code() == EXIT_SUCCESS) { set_exit_code(EXIT_FAILURE); }
        ERR_PRINT("Selected desktop update returned status " + itos(static_cast<int>(status)) + ".");
    }
"""
STOP_MENU = """
    auto *host = egp_documents();
    if (host && host->release_mode() == egp::bridge::EditorRelease::Mode::Normal) {
        host->request_stop();
    } else if (host && host->release_mode() == egp::bridge::EditorRelease::Mode::Blocked) {
        const auto held = egp_held_trial;
        egp_held_trial = {};
        if (!_egp_discard_available(host) || !host->request_blocked_stop(held)) {
            show_warning(TTR("The held trial changed. Reopen the Tools menu."));
        }
    }
"""
NORMAL_DRAIN = """
    if (!state || release_mode() != EditorRelease::Mode::Normal) { return std::nullopt; }
    if (state->dispatching) { return Status::Refused; }
    if (state->stop_requested) {
        const Tab requested = state->stop_requested;
        state->stop_requested = {};
        return stop(requested);
    }
    return state->intent.dispatch(*this);
"""
DRAIN_STOP = """
    if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Blocked || !state->stop_requested) {
        return {};
    }
    const Tab held = state->stop_requested;
    state->stop_requested = {};
    return stop(held);
"""
RETRY_GATE = "return state && !state->dispatching && !state->stop_requested && release.retry();"


class WorldDesktopIdleBarrierTests(unittest.TestCase):
    def assert_mutations_refuse(self, source, verify, changes):
        verify(source)
        for label, before, after in changes:
            with self.subTest(change=label):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(after), 1)
                self.assertTrue(mutant != source, "mutation must change the source")
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_idle_stop_precedes_iteration_and_excludes_retry_and_start(self):
        source = compact(MAIN.read_text(encoding="utf-8"))

        preserve = "preserve_trial" in body(source, DESKTOP)
        end_borrow = PRESERVED_END if preserve else END_BORROW

        def verify(text):
            desktop = body(text, DESKTOP)
            callback = body(desktop, FINISH)
            prefix = compact(ENTRY + FINISH + "{") + callback + "};"
            self.assertTrue(desktop.startswith(prefix), "outer busy rejection must precede the host callback")
            expected = compact(HOST_GATE + BLOCKED + RETRY + EXIT + NORMAL + PASS + TERMINAL)
            self.assertEqual(desktop[len(prefix):], expected, "joined barrier route and selected status")
            handback = BORROW + FIRST_VETO + end_borrow + LATE_VETO + FINISH_SUCCESS + FINISH_FAILURE
            self.assertEqual(callback, compact(handback), "pre-stop and late veto before teardown")
            update = body(text, "bool Main::iteration_impl(")
            failed_update = compact(FAILED_UPDATE)
            self.assertIn(failed_update, update)
            self.assertIn(compact(TIMEOUT_HANDOFF), update)
            self.assertLess(update.index(failed_update), update.index(compact("Engine::get_singleton()->_frame_ticks")))
            for call in ("host->drain_blocked_stop()", "host->drain_start()", "iteration_impl(&pass)"):
                self.assertEqual(desktop.count(compact(call)), 1, call)

        nested = "if (host->in_dispatch()) { status = Status::Refused; return false; }"
        stop = "const auto stop = host->drain_blocked_stop();"
        idle = "(void)iteration(); return false;"
        self.assert_mutations_refuse(source, verify, (
            ("ignore Main busy", ENTRY, ENTRY.replace("selected_busy || ", "")),
            ("ignore active iteration", ENTRY, ENTRY.replace(" || is_iterating()", "")),
            ("allow nested blocked stop", nested, ""),
            ("drain stop before nested refusal", nested + stop, stop + nested),
            ("hold Main busy during checked stop", stop, "selected_busy = true;" + stop),
            ("omit blocked stop", stop, "const auto stop = std::optional<Status>{};"),
            ("repeat blocked stop", stop, stop + "(void)host->drain_blocked_stop();"),
            ("drain normal start in blocked pass", stop, stop + "(void)host->drain_start();"),
            ("discard stop refusal", BLOCKED, BLOCKED.replace("*stop != Status::Ok", "*stop == Status::Ok")),
            ("perform handback from blocked pass", idle, "return finish_editor();"),
            ("blocked pass without ordinary iteration", idle, "return false;"),
            ("blocked pass falls through", idle, "(void)iteration();"),
            ("retry before blocked stop", BLOCKED + RETRY, RETRY + BLOCKED),
            ("retry also steps", RETRY, RETRY.replace("return finish_editor();", "(void)iteration(); return finish_editor();")),
            ("normal start before explicit exit", EXIT + NORMAL, NORMAL + EXIT),
            ("duplicate selected pass", PASS, PASS.replace("selected_busy = false;",
                                                          "(void)iteration_impl(&pass); selected_busy = false;")),
            ("end borrow before first veto", EXIT, EXIT.replace("return finish_editor();",
                                                               "end_selected(); return finish_editor();")),
            ("ignore native edits before stop", FIRST_VETO, FIRST_VETO.replace(" && host->has_unsaved()", "")),
            ("stop while Main remains busy", end_borrow, end_borrow.replace("selected_busy = false;", "")),
            ("mixed stop policy", end_borrow, PRESERVED_STOP if preserve else PRESERVED_END),
            ("ignore late native edits", LATE_VETO, LATE_VETO.replace(" || host->has_unsaved()", "")),
            ("skip late legacy veto", LATE_VETO, LATE_VETO.replace(" || !node->egp_exit_current()", "")),
            ("ignore new intent on timed exit", LATE_VETO, LATE_VETO.replace("(unconfirmed && node->egp_exit_pending())", "false")),
            ("release despite late pending veto", LATE_VETO, LATE_VETO.replace("return false;", "")),
            ("unload before host release", FINISH_SUCCESS, "node->unload_editor_addons();" + FINISH_SUCCESS),
            ("legacy unload before dirty recheck", TIMEOUT_HANDOFF,
             TIMEOUT_HANDOFF.replace("return exit;", "node->unload_editor_addons(); return exit;")),
            ("hold legacy unload without project owner", TIMEOUT_HANDOFF,
             TIMEOUT_HANDOFF.replace(" && node->egp_documents()", "")),
            ("unload timed handback in fixed FPS mode", FINISH_SUCCESS,
             FINISH_SUCCESS.replace(" && fixed_fps == -1", "")),
            ("lose failed teardown flag", FINISH_SUCCESS,
             FINISH_SUCCESS.replace("node->egp_finish_exit(status != Status::Ok)", "node->egp_finish_exit(false)")),
            ("report failed handback as terminal success", FINISH_FAILURE,
             FINISH_FAILURE.replace("return false;", "return true;")),
            ("mask selected failure", TERMINAL, TERMINAL.replace("status = pass;", "status = Status::Ok;")),
            ("treat failed update as nonterminal", FAILED_UPDATE, FAILED_UPDATE.replace("return true;", "return false;")),
            ("ignore selected owner serial", FAILED_UPDATE, FAILED_UPDATE.replace("== selected_run", "!= selected_run")),
        ))

        def verify_platform(text):
            self.assertEqual(text.count(compact("Main::desktop_iteration(status)")), 1)
            self.assertIn(compact(PLATFORM_STATUS), text)

        for platform in PLATFORMS:
            with self.subTest(platform=platform):
                platform_source = compact((ENGINE / platform).read_text(encoding="utf-8"))
                self.assert_mutations_refuse(platform_source, verify_platform, (
                    ("lose failure exit code", PLATFORM_STATUS, PLATFORM_STATUS.replace("set_exit_code(EXIT_FAILURE);", "")),
                    ("mark nonterminal refusal as failure exit", PLATFORM_STATUS,
                     PLATFORM_STATUS.replace("exit && get_exit_code()", "get_exit_code()")),
                    ("overwrite prior exit code", PLATFORM_STATUS,
                     PLATFORM_STATUS.replace("exit && get_exit_code() == EXIT_SUCCESS", "exit")),
                    ("suppress status output", PLATFORM_STATUS,
                     PLATFORM_STATUS.replace('ERR_PRINT("Selected desktop update returned status " + itos(static_cast<int>(status)) + ".");', "")),
                ))

    def test_provider_consumes_only_blocked_stop_and_refuses_retry_while_pending(self):
        source = compact(HOST.read_text(encoding="utf-8"))
        signature = "std::optional<Status> EditorDocumentHost::drain_blocked_stop() noexcept"

        def verify(text):
            self.assertEqual(body(text, signature), compact(DRAIN_STOP))
            self.assertEqual(body(text, "std::optional<Status> EditorDocumentHost::drain_start()"), compact(NORMAL_DRAIN))
            self.assertEqual(body(text, "bool EditorDocumentHost::in_dispatch() const noexcept"),
                             compact("return state && state->dispatching;"))
            self.assertEqual(body(text, "bool EditorDocumentHost::retry_shutdown() noexcept"), compact(RETRY_GATE))

        self.assert_mutations_refuse(source, verify, (
            ("ignore host dispatch", DRAIN_STOP, DRAIN_STOP.replace("state->dispatching || ", "")),
            ("drain outside blocked mode", DRAIN_STOP,
             DRAIN_STOP.replace("release_mode() != EditorRelease::Mode::Blocked || ", "")),
            ("reuse held stop", DRAIN_STOP, DRAIN_STOP.replace("state->stop_requested = {};", "")),
            ("use selected tab instead of queued held tab", DRAIN_STOP, DRAIN_STOP.replace("stop(held)", "stop(current())")),
            ("retry overtakes stop", RETRY_GATE, RETRY_GATE.replace("!state->stop_requested && ", "")),
            ("mask nested dispatch", "return state && state->dispatching;", "return false;"),
            ("admit blocked Stop to the Normal route", NORMAL_DRAIN,
             NORMAL_DRAIN.replace(" || release_mode() != EditorRelease::Mode::Normal", "")),
            ("Normal drain starts despite queued Stop", NORMAL_DRAIN,
             NORMAL_DRAIN.replace("return stop(requested);", "stop(requested);")),
            ("requeue a consumed Normal Stop", NORMAL_DRAIN,
             NORMAL_DRAIN.replace("state->stop_requested = {};", "state->stop_requested = requested;")),
        ))

        def verify_menu(text):
            menu = body(text, "void EditorNode::_tool_menu_option(")
            self.assertEqual(body(menu, "case TOOLS_EGP_STOP_TRIAL:"), compact(STOP_MENU))
            self.assertEqual(menu.count(compact("host->request_stop()")), 1)
            self.assertEqual(menu.count(compact("host->request_blocked_stop(held)")), 1)

        editor = compact(EDITOR.read_text(encoding="utf-8"))
        self.assert_mutations_refuse(editor, verify_menu, (
            ("both Stop branches independent", STOP_MENU, STOP_MENU.replace("} else if", "} if")),
            ("duplicate Normal Stop", STOP_MENU, STOP_MENU.replace("host->request_stop();",
                                                                  "host->request_stop(); host->request_stop();")),
            ("drop Blocked Stop", STOP_MENU, STOP_MENU.replace(" || !host->request_blocked_stop(held)", "")),
            ("substitute selected tab for held tab", STOP_MENU,
             STOP_MENU.replace("host->request_blocked_stop(held)", "host->request_blocked_stop(host->current())")),
        ))


if __name__ == "__main__":
    unittest.main()
