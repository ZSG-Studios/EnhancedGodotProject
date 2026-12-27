"""Check the selected desktop lifecycle on an engine-shaped source tree."""

from pathlib import Path
import re
import unittest


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
HOST_PROVIDER = "core/egp_world/bridge/provider/editor_document_host.cpp"
HOST_HEADER = "core/egp_world/bridge/caller/editor_document_host.h"
RELEASE_HEADER = "core/egp_world/bridge/caller/editor_release.h"
PROJECT_HEADER = "core/egp_world/bridge/caller/editor_project.h"
QUIT_POLICY = "core/egp_world/bridge/caller/editor_quit_policy.h"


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


def select_host_variant(main, providers, release, host_header, host_provider):
    units = re.search(r"local units = \{(.*?)^\}", providers, re.MULTILINE | re.DOTALL)
    if units is None:
        raise AssertionError("Missing selected provider unit list")
    paths = re.findall(r'"([^"]+\.cpp)"', units[1])
    desktop = function(main, "bool Main::desktop_iteration(")
    host_main = "egp_documents()" in desktop
    host_unit = paths.count(HOST_PROVIDER)
    signals = (host_main, host_unit == 1, release is not None,
               host_header is not None, host_provider is not None)
    if len(paths) == len(set(paths)) == 30 and not any(signals) and not host_unit:
        return False
    if len(paths) != 31 or len(set(paths)) != 31 or not all(signals):
        raise AssertionError("Mixed selected Main, provider list or editor release sources")
    ordered(
        host_header,
        '#include "editor_release.h"',
        "bool finish_desktop(bool keep_changes) noexcept;",
        "EditorRelease::Mode release_mode() const noexcept { return release.mode(); }",
    )
    ordered(
        function(host_provider, "bool EditorDocumentHost::finish_desktop("),
        "cancel_start();",
        "return release.finish(state && state->dispatching, [this, keep_changes]() noexcept {",
        "return !keep_changes && shutdown(); });",
    )
    return True


def select_project_variant(main, editor_header, project_header, host_provider):
    desktop = function(main, "bool Main::desktop_iteration(")
    shutdown = (function(host_provider, "bool EditorDocumentHost::shutdown()")
                if host_provider is not None else "")
    signals = (
        "auto *host = node->egp_documents()" in desktop,
        "EditorDocumentHost *egp_documents()" in (editor_header or ""),
        project_header is not None,
        "has_unsaved()" in shutdown,
    )
    if not any(signals):
        return False
    if not all(signals):
        raise AssertionError("Mixed project Main, nullable editor accessor or host shutdown sources")
    ordered(
        editor_header,
        "bool egp_exit_pending() const { return egp_exit != EGPExit::Idle; }",
        "EditorDocumentHost *egp_documents() {",
        "return egp_project_key ? egp_project.resolve(*egp_project_key) : nullptr; }",
    )
    check_project_shutdown(host_provider)
    return True


def check_project_shutdown(host_provider):
    ordered(
        function(host_provider, "bool EditorDocumentHost::shutdown()"),
        "if (!state) { return true; } cancel_start();",
        "if (state->dispatching || has_unsaved()) { return false; }",
        "if (state->active && (stop(state->running) != Status::Ok || has_unsaved())) { return false; }",
        "state.reset(); return true;",
    )


def check_bounded_release(release):
    ordered(
        release,
        "if (current == Mode::Blocked) { return false; }",
        "if (!in_dispatch && handback()) { return true; }",
        "current = in_dispatch && current == Mode::Normal ? Mode::Deferred : Mode::Blocked; return false;",
        "bool retry() noexcept { if (current != Mode::Blocked) { return false; }",
        "current = Mode::Requested; return true; }",
    )
    exactly(release, "handback()")


def check_host_routes(desktop):
    exactly(desktop, "iteration();", 2)
    exactly(desktop, "iteration() && finish_editor();")
    exactly(desktop, "drain_start()")
    exactly(desktop, "return finish_editor();", 3)
    ordered(
        desktop,
        "status = Status::Ok; #ifdef TOOLS_ENABLED",
        "const auto finish_editor = [&status]() {",
        "if (!node) { return true; }",
        "selected_busy = true; const bool keep_changes = status != Status::Ok && node->egp_release_has_changes();",
        "selected_busy = false; if (selected_end_pending) { end_selected(); }",
        "if (host.finish_desktop(keep_changes)) { return true; }",
        "return false; };",
        "const bool drain_editor = editor && EditorNode::get_singleton() && DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER;",
        "if (drain_editor) { const auto release = EditorNode::get_singleton()->egp_documents().release_mode();",
        "if (release == Release::Blocked) { (void)iteration(); return false; }",
        "if (release == Release::Deferred || release == Release::Requested) { status = Status::Failed; return finish_editor(); }",
        "const auto start = EditorNode::get_singleton()->egp_documents().drain_start();",
        "if (start && *start != Status::Ok && *start != Status::Refused && *start != Status::NoSelection) {",
        "status = *start; end_selected(); return finish_editor(); } } #endif",
        "if (!selected_commands) { #ifdef TOOLS_ENABLED if (drain_editor) { return iteration() && finish_editor(); }",
        "#endif return iteration(); }",
        "selected_busy = true; Status pass = Status::Ok; const bool exit = iteration_impl(&pass); selected_busy = false;",
        "status = pass; const bool leave = exit || pass != Status::Ok;",
        "if (leave || selected_end_pending) { end_selected(); }",
        "#ifdef TOOLS_ENABLED if (leave && drain_editor) { return finish_editor(); } #endif return leave;",
    )


def select_recovery_variant(main, host_provider, editor_header, quit_policy):
    desktop = function(main, "bool Main::desktop_iteration(")
    barrier = "drain_blocked_stop()" in desktop
    if barrier != ("EditorDocumentHost::drain_blocked_stop()" in (host_provider or "")):
        raise AssertionError("Mixed blocked Main and editor host sources")
    assembled = "egp_exit_current()" in desktop
    if assembled != (quit_policy is not None) or assembled != (
        "bool egp_exit_current();" in (editor_header or "")
    ) or (assembled and not barrier):
        raise AssertionError("Mixed assembled Main and editor quit policy sources")
    return barrier, assembled


def check_blocked_owner(host_provider):
    ordered(
        function(host_provider, "bool EditorDocumentHost::in_dispatch()"),
        "return state && state->dispatching;",
    )
    drain = function(host_provider, "std::optional<Status> EditorDocumentHost::drain_blocked_stop()")
    ordered(
        drain,
        "if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Blocked || !state->stop_requested) { return {}; }",
        "const Tab held = state->stop_requested; state->stop_requested = {}; return stop(held);",
    )
    exactly(drain, "stop(held)")
    ordered(
        function(host_provider, "Status EditorDocumentHost::stop(const Tab &tab)"),
        "if (state->dispatching || !tab || tab != state->running) { return Status::Refused; }",
        "state->dispatching = true;",
        "const auto result = state->documents.stop(State::native(tab));",
        "state->dispatching = false; return result;",
    )


def check_legacy_exit(editor_source, policy):
    ordered(
        function(editor_source, "bool EditorNode::egp_exit_current()"),
        "if (!egp_exit_pending()) { return !egp_release_has_changes(); }",
        "const auto now = _egp_legacy_state();",
        "return egp_exit_pending() && egp::bridge::editor_quit::current(egp_exit_state, now, egp_history_changed);",
    )
    ordered(
        function(policy, "[[nodiscard]] constexpr bool current("),
        "return !history_changed && approved == observed;",
    )
    ordered(
        function(editor_source, "void EditorNode::egp_finish_exit("),
        "const EGPExit action = egp_exit; egp_exit_state.clear(); egp_exit = EGPExit::Idle;",
        "if (action == EGPExit::Idle) { return; }",
        "if (failed) {",
        "files_to_delete_on_exit.clear();",
        "} else if (action == EGPExit::Quit) { _exit_editor(egp_exit_code); }",
        "else { _restart_editor(action == EGPExit::Manager); }",
    )


def select_timeout_variant(main, assembled):
    desktop = function(main, "bool Main::desktop_iteration(")
    implementation = function(main, "bool Main::iteration_impl(")
    finish_checks_timeout = "const bool unconfirmed =" in desktop
    iteration_defers_unload = "!node->is_exiting() && node->egp_documents()" in implementation
    if finish_checks_timeout != iteration_defers_unload or (finish_checks_timeout and not assembled):
        raise AssertionError("Mixed timeout approval and iteration teardown sources")
    return finish_checks_timeout


def check_timeout_iteration(implementation, *, timeout):
    ordered(
        implementation,
        "bool quit_after_timeout = false;",
        "if ((quit_after > 0) && (Engine::get_singleton()->_process_frames >= quit_after)) {",
        "#ifdef TOOLS_ENABLED quit_after_timeout = true; #endif exit = true; }",
        "if (wait_for_import && EditorFileSystem::get_singleton() && EditorFileSystem::get_singleton()->doing_first_scan()) { exit = false; }",
        "if (fixed_fps != -1) { return exit; }",
        "if (auto_build_solutions) { auto_build_solutions = false;",
        "if (exit && quit_after_timeout && EditorNode::get_singleton()) {",
    )
    exactly(implementation, "unload_editor_addons();")
    if timeout:
        ordered(
            implementation,
            """if (exit && quit_after_timeout && EditorNode::get_singleton()) {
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
            return exit;""",
        )
    else:
        ordered(
            implementation,
            """if (exit && quit_after_timeout && EditorNode::get_singleton()) {
            EditorNode::get_singleton()->unload_editor_addons();
            }
            #endif
            return exit;""",
        )


def select_preserve_variant(main, timeout):
    desktop = function(main, "bool Main::desktop_iteration(")
    veto = "const bool preserve_trial =" in desktop
    guarded_stop = "selected_commands && !preserve_trial" in desktop
    if veto != guarded_stop or (veto and not timeout):
        raise AssertionError("Mixed dirty-timeout veto and selected-owner stop sources")
    return veto


def check_selected_release(main):
    checked = function(main, "bool Main::end_selected_for(")
    ordered(
        checked,
        "if (selected_commands != &commands || selected_run != id || commands.selected_id() != id) { return false; }",
        "if (selected_busy) { end_selected(); return false; }",
        "if (commands.stop_selected(id) != egp::bridge::Status::Ok) { return false; }",
        "selected_commands = nullptr; selected_run = 0; selected_end_pending = false; return true;",
    )
    stop = function(main, "void Main::end_selected()")
    ordered(
        stop,
        "if (selected_busy) { selected_end_pending = true; return; }",
        "selected_end_pending = false; auto *commands = selected_commands; const auto id = selected_run;",
        "selected_commands = nullptr; selected_run = 0;",
        "if (commands && commands->selected_id() == id) { (void)commands->stop_selected(id); }",
    )
    exactly(stop, "stop_selected(")


def check_project_routes(desktop, *, barrier, assembled, timeout, preserve):
    exactly(desktop, "drain_start()")
    exactly(desktop, "drain_blocked_stop()", int(barrier))
    exactly(desktop, "return finish_editor();", 4)
    exactly(desktop, "egp_exit_pending()", 6 if timeout else 5 if assembled else 3)
    exactly(desktop, "unload_editor_addons();", int(timeout))
    exactly(desktop, "end_selected();", 3 if assembled else 4)
    if assembled:
        decision = (
            """const bool unconfirmed = !pending && status == Status::Ok &&
                !EditorNode::is_cmdline_mode() && !node->is_exiting();
            const bool check = pending || status != Status::Ok || unconfirmed;""" if timeout else
            "const bool check = pending || status != Status::Ok;"
        )
        new_intent_veto = "|| (unconfirmed && node->egp_exit_pending())" if timeout else ""
        preserve_guard = (
            """const bool preserve_trial = unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved();
            if (preserve_trial) { keep_changes = true; }""" if preserve else ""
        )
        stop_guard = ("selected_end_pending || (selected_commands && !preserve_trial)" if preserve
                      else "selected_commands || selected_end_pending")
        before_finish = (
            "selected_busy = true; const bool pending = node->egp_exit_pending();",
            decision,
            """bool keep_changes = check && !node->egp_exit_current();
            if (pending && status == Status::Ok && host->has_unsaved()) { keep_changes = true; }
            if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal) {
                node->egp_abandon_exit();
                node->show_warning(TTR("Changes were made after the exit decision. Review them and choose Quit or Reload again."));
                selected_busy = false; return false;
            }""" + preserve_guard +
            "selected_busy = false; if (" + stop_guard + ") { end_selected(); } selected_busy = true;",
            """if (check && !keep_changes) {
                keep_changes = (pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved()
            """ + new_intent_veto + "; }",
            """selected_busy = false;
            if (keep_changes && pending && status == Status::Ok && host->release_mode() == Release::Normal) {
                node->egp_abandon_exit();
                selected_busy = true;
                node->show_warning(TTR("The editor changed while stopping. Review changes before exiting."));
                selected_busy = false; return false;
            }""",
        )
    else:
        before_finish = (
            """selected_busy = true; const bool keep_changes = status != Status::Ok && node->egp_release_has_changes();
            selected_busy = false; if (selected_end_pending) { end_selected(); }""",
        )
    unload_after_release = (
        """if (unconfirmed && fixed_fps == -1 && quit_after > 0 && Engine::get_singleton()->_process_frames >= quit_after) {
            node->unload_editor_addons(); }""" if timeout else ""
    )
    finish_success = ("if (host->finish_desktop(keep_changes)) { selected_busy = true;" +
                      unload_after_release +
                      "node->egp_finish_exit(status != Status::Ok); selected_busy = false; return true; }")
    blocked = (
        """if (release == Release::Blocked) {
            if (host->in_dispatch()) { status = Status::Refused; return false; }
            const auto stop = host->drain_blocked_stop();
            if (stop && *stop != Status::Ok) { ERR_PRINT("Selected trial stop refused. The project is still held."); }
            (void)iteration(); return false; }""" if barrier else
        "if (release == Release::Blocked) { (void)iteration(); return false; }"
    )
    pending_exit = (
        "if (EditorNode::get_singleton()->egp_exit_pending()) { return finish_editor(); }" if assembled else
        "if (EditorNode::get_singleton()->egp_exit_pending()) { end_selected(); return finish_editor(); }"
    )
    selected_finish = (
        """#ifdef TOOLS_ENABLED if (leave && drain_editor) { return finish_editor(); } #endif
        if (leave || selected_end_pending) { end_selected(); } return leave;""" if assembled else
        """if (leave || selected_end_pending) { end_selected(); }
        #ifdef TOOLS_ENABLED if (leave && drain_editor) { return finish_editor(); } #endif return leave;"""
    )
    ordered(
        desktop,
        "status = Status::Ok; #ifdef TOOLS_ENABLED",
        "const auto finish_editor = [&status]() {",
        "EditorNode *node = EditorNode::get_singleton(); if (!node) { return true; }",
        "auto *host = node->egp_documents(); if (!host) { return true; }",
        *before_finish,
        finish_success,
        "node->egp_abandon_exit(); status = Status::Failed;" if assembled else "status = Status::Failed;",
        """if (OS::get_singleton()->get_exit_code() == EXIT_SUCCESS) {
            OS::get_singleton()->set_exit_code(EXIT_FAILURE); }""",
        "return false; };",
        "const bool drain_editor = editor && EditorNode::get_singleton() && DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER;",
        "if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr) {",
        "const auto release = host->release_mode();",
        blocked,
        "if (release == Release::Deferred || release == Release::Requested) { status = Status::Failed; return finish_editor(); }",
        pending_exit,
        "const auto start = host->drain_start();",
        "if (start && *start != Status::Ok && *start != Status::Refused && *start != Status::NoSelection) {",
        "status = *start; end_selected(); return finish_editor(); } } #endif",
        "if (!selected_commands) { #ifdef TOOLS_ENABLED if (drain_editor) {",
        "const bool exit = iteration(); EditorNode *node = EditorNode::get_singleton();",
        "return (exit || (node && node->egp_exit_pending())) && finish_editor(); }",
        "#endif return iteration(); }",
        "selected_busy = true; Status pass = Status::Ok; const bool exit = iteration_impl(&pass); selected_busy = false;",
        "if (pass == Status::Ok && selected_commands->selected_id() != selected_run) {",
        "pass = selected_commands->selected_id() ? Status::Stale : Status::Closed; }",
        "status = pass; bool leave = exit || pass != Status::Ok;",
        "#ifdef TOOLS_ENABLED if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending()) { leave = true; } #endif",
        selected_finish,
    )


def check_pump(main, *, host=False, project=False, release=None, barrier=False, assembled=False,
               timeout=False, preserve=False):
    desktop = function(main, "bool Main::desktop_iteration(")
    ordinary = function(main, "bool Main::iteration()")
    implementation = function(main, "bool Main::iteration_impl(")
    exactly(desktop, "iteration_impl(")
    if len(re.findall(r"\biteration\s*\(", desktop)) != (3 if host else 1):
        raise AssertionError("Unexpected ordinary iteration call count")
    exactly(ordinary, "iteration_impl(")
    exactly(implementation, "outer_update_us(")
    exactly(implementation, "main_timer_sync.advance(")
    ordered(desktop, "if (selected_busy || is_iterating()) { status = Status::Refused; return false; }")
    if host:
        if project:
            check_project_routes(desktop, barrier=barrier, assembled=assembled, timeout=timeout, preserve=preserve)
            if preserve:
                check_selected_release(main)
            if assembled:
                check_timeout_iteration(implementation, timeout=timeout)
        else:
            check_host_routes(desktop)
        check_bounded_release(release)
    else:
        ordered(
            desktop,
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
        cls.providers = read("xmake/main_providers.lua")
        cls.release, cls.host_header, cls.host_provider = (
            read(path) if (ENGINE / path).is_file() else None
            for path in (RELEASE_HEADER, HOST_HEADER, HOST_PROVIDER)
        )
        cls.host = select_host_variant(cls.main, cls.providers, cls.release, cls.host_header, cls.host_provider)
        cls.editor_header, cls.project_header = (
            read(path) if (ENGINE / path).is_file() else None
            for path in ("editor/editor_node.h", PROJECT_HEADER)
        )
        cls.project = select_project_variant(cls.main, cls.editor_header, cls.project_header, cls.host_provider)
        if cls.project and not cls.host:
            raise AssertionError("Project route requires the host provider variant")
        cls.quit_policy = read(QUIT_POLICY) if (ENGINE / QUIT_POLICY).is_file() else None
        cls.barrier, cls.assembled = select_recovery_variant(
            cls.main, cls.host_provider, cls.editor_header, cls.quit_policy,
        )
        if cls.barrier and not cls.project:
            raise AssertionError("Blocked recovery requires the nullable project host")
        cls.timeout = select_timeout_variant(cls.main, cls.assembled)
        cls.preserve = select_preserve_variant(cls.main, cls.timeout)
        cls.editor_source = read("editor/editor_node.cpp") if cls.assembled else None
        cls.windows = function(read("platform/windows/os_windows.cpp"), "void OS_Windows::run()")
        cls.linux = function(read("platform/linuxbsd/os_linuxbsd.cpp"), "void OS_LinuxBSD::run()")

    def test_admission(self):
        check_admission(self.main)

    def test_one_tick_source_and_no_double_dispatch(self):
        self.check_current_pump(self.main)
        if self.barrier:
            check_blocked_owner(self.host_provider)
        if self.assembled:
            check_legacy_exit(self.editor_source, self.quit_policy)

    def test_stop_before_cleanup(self):
        check_shutdown(self.main)

    def test_platform_loop_lifecycle(self):
        for name in ("windows", "linux"):
            with self.subTest(platform=name):
                check_platform(getattr(self, name))

    def test_default_remains_opt_in(self):
        check_default(self.xmake)

    def check_current_pump(self, main):
        check_pump(main, host=self.host, project=self.project, release=self.release,
                   barrier=self.barrier, assembled=self.assembled, timeout=self.timeout, preserve=self.preserve)

    def test_directed_mutations(self):
        probes = (
            (check_admission, self.main, "ERR_FAIL_COND_V(!_start_success, EXIT_FAILURE);", ""),
            (check_admission, self.main, "&& !initial.live.completed", ""),
            (check_admission, self.main, "if (!ready || cancelled)", "if (!ready)"),
            (check_admission, self.main, "return status;\n\t}\n\tif (!ready", "return Status::Ok;\n\t}\n\tif (!ready"),
            (self.check_current_pump, self.main, "outer_update_us(ticks)", "outer_update_us(OS::get_singleton()->get_ticks_usec())"),
            (self.check_current_pump, self.main, "iteration_impl(nullptr)", "iteration_impl(&pass)"),
            (self.check_current_pump, self.main, "const bool exit = iteration_impl(&pass);", "iteration_impl(&pass); const bool exit = iteration_impl(&pass);"),
            (self.check_current_pump, self.main, "return iteration();", "iteration();"),
            (self.check_current_pump, self.main, "--iterating;\n\t\t\treturn true;", "--iterating;"),
            (check_shutdown, self.main, "Thread::make_main_thread();\n#ifdef EGP_SELECTED_DESKTOP\n\tend_selected();", "Thread::make_main_thread();\n#ifdef EGP_SELECTED_DESKTOP"),
            (check_platform, self.windows, "main_loop->initialize();", ""),
            (check_platform, self.linux, "const bool exit = Main::desktop_iteration(status);", "Main::iteration(); const bool exit = Main::desktop_iteration(status);"),
            (check_platform, self.linux, "if (Main::iteration())", "if (exit)"),
            (check_platform, self.windows, "Main::end_selected();\n#endif\n\tmain_loop->finalize();", "main_loop->finalize();\n\tMain::end_selected();\n#endif"),
            (check_default, self.xmake, 'option("egp_selected_desktop")\n    set_default(false)', 'option("egp_selected_desktop")\n    set_default(true)'),
        )
        if self.host:
            probes += (
                (self.check_current_pump, self.main, "(void)iteration();", "(void)iteration(); (void)finish_editor();"),
                (self.check_current_pump, self.main, "status = Status::Failed;\n\t\t\treturn finish_editor();",
                 "status = Status::Failed; (void)iteration_impl(&status); return finish_editor();"),
                (self.check_current_pump, self.main, "if (leave && drain_editor) {\n\t\treturn finish_editor();",
                 "if (leave && drain_editor) {\n\t\treturn iteration();"),
                (check_bounded_release, self.release, "in_dispatch && current == Mode::Normal", "in_dispatch"),
                (check_bounded_release, self.release, "current = Mode::Requested;", "current = Mode::Deferred;"),
            )
            if self.project:
                probes += (
                    (self.check_current_pump, self.main,
                     "return (exit || (node && node->egp_exit_pending())) && finish_editor();",
                     "return exit && finish_editor();"),
                    (self.check_current_pump, self.main,
                     "const bool exit = iteration();", "const bool exit = iteration() || iteration();"),
                    (self.check_current_pump, self.main,
                     "if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending())",
                     "if (drain_editor && exit)"),
                    (self.check_current_pump, self.main,
                     "if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr)",
                     "if (auto *host = EditorNode::get_singleton()->egp_documents())"),
                    (self.check_current_pump, self.main,
                     "if (!host) {\n\t\t\treturn true;\n\t\t}", ""),
                    (self.check_current_pump, self.main,
                     "node->egp_finish_exit(status != Status::Ok);", "node->egp_finish_exit(false);"),
                    (self.check_current_pump, self.main,
                     "if (leave || selected_end_pending) {", "if (selected_end_pending) {"),
                    (check_project_shutdown, self.host_provider,
                     "stop(state->running) != Status::Ok || has_unsaved()", "stop(state->running) != Status::Ok"),
                )
                if not self.assembled:
                    probes += ((self.check_current_pump, self.main,
                                "if (EditorNode::get_singleton()->egp_exit_pending()) {\n\t\t\tend_selected();",
                                "if (EditorNode::get_singleton()->egp_exit_pending()) {"),)
                if self.barrier:
                    probes += (
                        (self.check_current_pump, self.main, "if (host->in_dispatch()) {", "if (false) {"),
                        (self.check_current_pump, self.main, "const auto stop = host->drain_blocked_stop();",
                         "(void)iteration(); const auto stop = host->drain_blocked_stop();"),
                        (self.check_current_pump, self.main, "const auto stop = host->drain_blocked_stop();",
                         "const auto stop = host->drain_start();"),
                        (check_blocked_owner, self.host_provider, "state->stop_requested = {};\n\t// stop checks",
                         "// stop checks"),
                        (check_blocked_owner, self.host_provider, "return stop(held);", "return stop(state->running);"),
                    )
                if self.assembled:
                    probes += (
                        (self.check_current_pump, self.main, "bool keep_changes = check && !node->egp_exit_current();",
                         "bool keep_changes = false;"),
                        (self.check_current_pump, self.main, "pending && status == Status::Ok && host->has_unsaved()",
                         "pending && status == Status::Ok"),
                        (self.check_current_pump, self.main,
                         "(pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved()",
                         "(pending && !node->egp_exit_pending()) || !node->egp_exit_current()"),
                        (self.check_current_pump, self.main,
                         "(pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved()",
                         "(pending && !node->egp_exit_pending()) || host->has_unsaved()"),
                        (self.check_current_pump, self.main,
                         "if (EditorNode::get_singleton()->egp_exit_pending()) {\n\t\t\treturn finish_editor();",
                         "if (EditorNode::get_singleton()->egp_exit_pending()) {\n\t\t\tend_selected(); return finish_editor();"),
                        (lambda editor: check_legacy_exit(editor, self.quit_policy), self.editor_source,
                         "editor_quit::current(egp_exit_state, now, egp_history_changed)", "true"),
                        (lambda policy: check_legacy_exit(self.editor_source, policy), self.quit_policy,
                         "!history_changed && approved == observed", "approved == observed"),
                    )
                    if self.preserve:
                        probes += (
                            (self.check_current_pump, self.main,
                             "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()",
                             "host->has_unsaved()"),
                            (self.check_current_pump, self.main,
                             "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()",
                             "unconfirmed && host->has_unsaved()"),
                            (self.check_current_pump, self.main,
                             "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()",
                             "unconfirmed && host->release_mode() == Release::Normal && !node->egp_exit_current()"),
                            (self.check_current_pump, self.main, "if (preserve_trial) {\n\t\t\tkeep_changes = true;",
                             "if (preserve_trial) {\n\t\t\tkeep_changes = false;"),
                            (self.check_current_pump, self.main,
                             "selected_end_pending || (selected_commands && !preserve_trial)",
                             "selected_commands || selected_end_pending"),
                            (self.check_current_pump, self.main,
                             "selected_end_pending || (selected_commands && !preserve_trial)",
                             "!preserve_trial && (selected_commands || selected_end_pending)"),
                            (self.check_current_pump, self.main,
                             "node->egp_abandon_exit();\n\t\tstatus = Status::Failed;",
                             "node->egp_abandon_exit();\n\t\tstatus = Status::Ok;"),
                            (self.check_current_pump, self.main,
                             "if (selected_busy || is_iterating()) {\n\t\tstatus = Status::Refused;",
                             "if (is_iterating()) {\n\t\tstatus = Status::Refused;"),
                            (check_selected_release, self.main, "if (commands && commands->selected_id() == id)",
                             "if (commands)"),
                            (check_selected_release, self.main, "selected_run != id || commands.selected_id() != id",
                             "selected_run != id"),
                            (check_selected_release, self.main, "selected_end_pending = true;\n\t\treturn;",
                             "selected_end_pending = true;"),
                        )
                        partial = self.main.replace("const bool preserve_trial =", "const bool old_preserve =")
                        with self.assertRaisesRegex(AssertionError, "Mixed dirty-timeout"):
                            select_preserve_variant(partial, self.timeout)
                    else:
                        probes += ((self.check_current_pump, self.main,
                                    "if (selected_commands || selected_end_pending) {", "if (true) {"),)
                    if self.timeout:
                        probes += (
                            (self.check_current_pump, self.main, "status != Status::Ok || unconfirmed;",
                             "status != Status::Ok;"),
                            (self.check_current_pump, self.main, "&& !EditorNode::is_cmdline_mode() && !node->is_exiting();",
                             "&& !node->is_exiting();"),
                            (self.check_current_pump, self.main, "||\n\t\t\t\t\t(unconfirmed && node->egp_exit_pending());", ";"),
                            (self.check_current_pump, self.main, "!node->is_exiting() && node->egp_documents())",
                             "!node->is_exiting())"),
                            (self.check_current_pump, self.main, "!EditorNode::is_cmdline_mode() && !node->is_exiting() && node->egp_documents()",
                             "!node->is_exiting() && node->egp_documents()"),
                            (self.check_current_pump, self.main, "if (unconfirmed && fixed_fps == -1 && quit_after",
                             "if (unconfirmed && quit_after"),
                            (self.check_current_pump, self.main, "node->unload_editor_addons();", ""),
                            (self.check_current_pump, self.main, "if (host->finish_desktop(keep_changes)) {",
                             "node->unload_editor_addons(); if (host->finish_desktop(keep_changes)) {"),
                        )
                        half = self.main.replace("const bool unconfirmed =", "const bool old_raw_exit =")
                        with self.assertRaisesRegex(AssertionError, "Mixed timeout"):
                            select_timeout_variant(half, self.assembled)
                    with self.assertRaisesRegex(AssertionError, "Mixed assembled"):
                        select_recovery_variant(self.main, self.host_provider, self.editor_header, None)
                with self.assertRaisesRegex(AssertionError, "Mixed project"):
                    select_project_variant(self.main, self.editor_header, None, self.host_provider)
            else:
                probes += ((self.check_current_pump, self.main,
                            "iteration() && finish_editor()", "iteration() || finish_editor()"),)
            for mixed in (
                (self.providers.replace(f'    "{HOST_PROVIDER}",\n', ""), self.release, self.host_header, self.host_provider),
                (self.providers, None, self.host_header, self.host_provider),
                (self.providers, self.release, self.host_header, None),
            ):
                with self.assertRaisesRegex(AssertionError, "Mixed selected"):
                    select_host_variant(self.main, *mixed)
        else:
            with self.assertRaisesRegex(AssertionError, "Mixed selected"):
                select_host_variant(self.main, self.providers, "foreign release", None, None)
        for check, source, original, replacement in probes:
            with self.subTest(mutation=original):
                self.assertEqual(source.count(original), 1)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
