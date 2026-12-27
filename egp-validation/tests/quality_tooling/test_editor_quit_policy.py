"""Portable source checks for accepted exits and blocked recovery. No editor execution."""
from pathlib import Path
import sys


CACHE_GUARD = "if (!cmdline_mode && egp_project_key && tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE) {"


def check_guard(source, token):
    stack = []
    for line in source.splitlines():
        directive = line.strip()
        if directive.startswith("#if"):
            stack.append(directive in ("#ifdef EGP_SELECTED_DESKTOP",
                                       "#if defined(TOOLS_ENABLED) && defined(EGP_SELECTED_DESKTOP)"))
        elif directive.startswith(("#else", "#elif")) and stack:
            stack[-1] = False
        elif directive.startswith("#endif") and stack:
            stack.pop()
        if token in line:
            if not any(stack):
                raise AssertionError("unguarded " + token)
            return
    raise AssertionError("missing " + token)


def ordered(body, *tokens):
    cursor = 0
    for token in tokens:
        position = body.find(token, cursor)
        if position < 0:
            raise AssertionError(token)
        cursor = position + len(token)


def check_quit_sources(editor, main, header, policy, host, release):
    def method(name):
        signature = "EditorNode::" + name + "("
        ordered(editor, signature)
        return editor.split(signature, 1)[1].split("\n}", 1)[0]

    # A rejected save-each sequence cannot route the next close back into Quit.
    ordered(editor, "if (save_each) {", "tab_closing_menu_option = current_menu_option;",
            "tabs_to_close.push_back(", "_proceed_closing_scene_tabs();")
    ordered(method("egp_abandon_exit"), "editor_quit::Traversal before{ tab_closing_menu_option, current_menu_option,",
            "egp_exit, egp_exit_code, !files_to_delete_on_exit.is_empty(), !tabs_to_close.is_empty(), stop_project_confirmation",
            "const auto reset = before.abandoned();", "egp_exit = reset.pending;", "egp_exit_code = reset.exit_code;",
            "egp_exit_state.clear();", "egp_history_changed = false;", "if (!reset.cache_staged)",
            "files_to_delete_on_exit.clear();", "tab_closing_menu_option = reset.closing_option;",
            "current_menu_option = reset.current_option;", "if (!reset.tabs_queued)",
            "tabs_to_close.clear();", "plugin_to_save = nullptr;", "stop_project_confirmation = reset.stop_confirmation;")
    selected_close = method("_is_closing_editor").split("#else", 1)[0]
    ordered(selected_close, "#ifdef EGP_SELECTED_DESKTOP",
            "return egp::bridge::editor_quit::next_close(tab_closing_menu_option, SCENE_QUIT,",
            "PROJECT_QUIT_TO_PROJECT_MANAGER, PROJECT_RELOAD_CURRENT_PROJECT) == egp::bridge::editor_quit::NextClose::ResumeQuit;")
    ordered(method("_discard_changes"), "case SCENE_TAB_CLOSE:", "if (!_is_closing_editor()) {",
            "_remove_scene(tab_closing_idx);", "_proceed_closing_scene_tabs();")
    ordered(method("_proceed_closing_scene_tabs"), "if (!E)", "if (_is_closing_editor())",
            "_menu_option_confirm(tab_closing_menu_option, true);", "else {", "current_menu_option = -1;")
    ordered(method("_cancel_egp_retry"), "cancel_shutdown_retry()", "egp_abandon_exit();")

    # Named scenes cannot stand in for the plugin's zero-argument report.
    state = method("_egp_legacy_state")
    ordered(state, "manager->is_history_unsaved(p_id)", "get_history_undo_redo(p_id)->get_version()",
            "history(EditorUndoRedoManager::GLOBAL_HISTORY);", "plugin->get_instance_id()",
            "result.push_back(plugin->get_unsaved_status());", "get_edited_scene_count()",
            "root->get_instance_id()", "root->get_scene_file_path()", "result.push_back(path);",
            "history(editor_data.get_scene_history_id(i));", "get_unsaved_status(path)")
    ordered(method("egp_release_has_changes"), "get_unsaved_status().is_empty()", "return true;",
            "GLOBAL_HISTORY", "_next_unsaved_scene(false)")
    ordered(method("_confirm_egp_release"), "if (egp_release_has_changes())", "egp_abandon_exit();",
            "_menu_option(SCENE_QUIT);", "return;", "retry_shutdown()")

    # A dirty but unchanged, explicitly discarded snapshot is still current.
    ordered(method("_defer_egp_exit"), "egp_exit = action;", "egp_history_changed = false;",
            "egp_exit_state = _egp_legacy_state();")
    ordered(method("egp_exit_current"), "if (!egp_exit_pending())", "return !egp_release_has_changes();",
            "const auto now = _egp_legacy_state();",
            "return egp_exit_pending() && egp::bridge::editor_quit::current(egp_exit_state, now, egp_history_changed);")
    ordered(method("_egp_history_changed"), "if (egp_exit_pending())", "egp_history_changed = true;")
    for signal in ("version_changed", "history_changed"):
        ordered(editor, f'connect("{signal}", callable_mp(this, &EditorNode::_egp_history_changed))')

    ordered(main, "const auto finish_editor =", "const bool drain_editor")
    finish = main.split("const auto finish_editor =", 1)[1].split("const bool drain_editor", 1)[0]
    ordered(editor, 'clear_cache_dialog->connect(SceneStringName(confirmed), callable_mp(this, &EditorNode::_clear_cache_confirmed))',
            'save_confirmation->connect("canceled", callable_mp(this, &EditorNode::_cancel_close_scene_tab))')
    ordered(method("_clear_cache_confirmed"), "_menu_option_confirm(TOOLS_CLEAR_PROJECT_CACHE, false);")
    ordered(method("_menu_option_confirm"), "current_menu_option = (MenuOptions)p_option;",
            "case TOOLS_CLEAR_PROJECT_CACHE:", "host->has_unsaved()", "if (save_each)",
            "tab_closing_menu_option = current_menu_option;", "_proceed_closing_scene_tabs();")
    # A tab visit overwrites current_menu_option. Only the saved action survives.
    predicate = method("_is_closing_editor")
    selected, legacy = predicate.split("#else", 1)
    selected = " ".join(line.split("//")[0].strip() for line in selected.splitlines())
    selected = " ".join(selected.split())
    expected = (") const { #ifdef EGP_SELECTED_DESKTOP " + CACHE_GUARD +
                " return true; } return egp::bridge::editor_quit::next_close(tab_closing_menu_option, SCENE_QUIT, "
                "PROJECT_QUIT_TO_PROJECT_MANAGER, PROJECT_RELOAD_CURRENT_PROJECT) == "
                "egp::bridge::editor_quit::NextClose::ResumeQuit;")
    if selected != expected or "TOOLS_CLEAR_PROJECT_CACHE" in legacy:
        raise AssertionError("cache traversal must require a saved action and an interactive selected project")
    ordered(method("_scene_tab_closed"), "current_menu_option = SCENE_TAB_CLOSE;", "tab_closing_idx = p_tab;",
            "if (!unsaved_message.is_empty())", "save_confirmation->popup_centered();",
            "} else {", "_discard_changes();")
    discard = method("_discard_changes")
    # A retained clean tab may precede a cancelled dirty tab. Only the
    # selected cache traversal skips the legacy reopen-list update.
    close = " ".join(" ".join(line.partition("//")[0] for line in discard.splitlines()).split())
    ordered(close, "case SCENE_CLOSE: case SCENE_TAB_CLOSE: { #ifdef EGP_SELECTED_DESKTOP "
            "if (tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()) { "
            "_proceed_closing_scene_tabs(); break; } #endif "
            "const String path = editor_data.get_scene_path(tab_closing_idx); "
            "if (!path.is_empty()) { _update_prev_closed_scenes(path, true); } "
            "if (!_is_closing_editor()) { _remove_scene(tab_closing_idx); scene_tabs->update_scene_tabs(); } "
            "_proceed_closing_scene_tabs(); } break;")
    if close.count("_update_prev_closed_scenes(") != 1 or close.count("_proceed_closing_scene_tabs();") != 2:
        raise AssertionError("unexpected close history or traversal")
    for name in ("_cancel_close_scene_tab", "_scene_tab_closed", "_proceed_closing_scene_tabs", "egp_abandon_exit"):
        if "_update_prev_closed_scenes(" in method(name):
            raise AssertionError("phantom recent tab in " + name)
    ordered(discard, "case SCENE_TAB_CLOSE:", "if (!_is_closing_editor()) {",
            "_remove_scene(tab_closing_idx);", "scene_tabs->update_scene_tabs();", "}", "_proceed_closing_scene_tabs();",
            "case TOOLS_CLEAR_PROJECT_CACHE:", "files_to_delete_on_exit =", "_restart_editor(false);")
    ordered(method("_proceed_closing_scene_tabs"), "if (!E)", "if (_is_closing_editor())",
            "current_menu_option = tab_closing_menu_option;", "_menu_option_confirm(tab_closing_menu_option, true);",
            "current_menu_option = -1;", "return;", "tabs_to_close.pop_front();", "_scene_tab_closed(tab_idx);")
    cancel = method("_cancel_close_scene_tab")
    ordered(cancel, "host->needs_handback()", "egp_abandon_exit();", "if (_is_closing_editor())",
            "tab_closing_menu_option = -1;", "tabs_to_close.clear();")
    if discard.count("_remove_scene(") != 1 or any(op in cancel for op in
            ("_remove_scene(", "_proceed_closing_scene_tabs(", "_restart_editor(", "_discard_changes(")):
        raise AssertionError("only an ordinary close may remove a tab")
    ordered(method("_restart_editor"), "if (_defer_egp_exit(", "return;", "exiting = true;", "set_restart_on_exit(true, args);")
    ordered(method("_exit_editor"), "if (_defer_egp_exit(", "return;", "unload_editor_addons();", "files_to_delete_on_exit")

    ordered(method("egp_finish_exit"), "egp_exit = EGPExit::Idle;", "if (action == EGPExit::Idle)",
            "return;", "if (failed)", "files_to_delete_on_exit.clear();", "_exit_editor(previous",
            "else if (action == EGPExit::Quit)", "_exit_editor(egp_exit_code);", "else {",
            "_restart_editor(action == EGPExit::Manager);")
    ordered(method("_restart_editor"), "exiting = true;", "_exit_editor(EXIT_SUCCESS);", "set_restart_on_exit(true, args);")
    ordered(method("_exit_editor"), "resource_preview->stop();", "_save_editor_layout();",
            "unload_editor_addons();", "files_to_delete_on_exit", "get_tree()->quit(p_exit_code);")

    # The separate unconfirmed-exit route may also require a check.
    ordered(finish, "const bool pending = node->egp_exit_pending();",
            "const bool check = pending || status != Status::Ok",
            "bool keep_changes = check && !node->egp_exit_current();",
            "if (pending && status == Status::Ok && host->has_unsaved())", "keep_changes = true;",
            "if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal)",
            "node->egp_abandon_exit();", "return false;", "end_selected();",
            "if (check && !keep_changes)", "!node->egp_exit_current()", "|| host->has_unsaved()",
            "if (keep_changes && pending && status == Status::Ok && host->release_mode() == Release::Normal)",
            "node->egp_abandon_exit();", "return false;", "if (host->finish_desktop(keep_changes))",
            "node->egp_finish_exit(status != Status::Ok);", "return true;", "node->egp_abandon_exit();")
    ordered(finish, "const bool unconfirmed = !pending && status == Status::Ok && !EditorNode::is_cmdline_mode() && !node->is_exiting();",
            "const bool check = pending || status != Status::Ok || unconfirmed;",
            "const bool preserve_trial = unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved();",
            "if (preserve_trial) {", "keep_changes = true;", "selected_busy = false;",
            "if (selected_end_pending || (selected_commands && !preserve_trial)) {", "end_selected();",
            "if (check && !keep_changes)", "if (host->finish_desktop(keep_changes))",
            "if (unconfirmed && fixed_fps == -1 && quit_after > 0 && Engine::get_singleton()->_process_frames >= quit_after)",
            "node->unload_editor_addons();", "node->egp_finish_exit(status != Status::Ok);")
    if finish.count("end_selected();") != 1 or finish.count("node->unload_editor_addons();") != 1:
        raise AssertionError("duplicate or missing stop or timeout teardown")
    if main.count("node->egp_finish_exit(") != 1:
        raise AssertionError("expected one finalizer")
    ordered(host, "bool EditorDocumentHost::retry_shutdown()", "!state->stop_requested && release.retry()",
            "bool EditorDocumentHost::finish_desktop(", "return !keep_changes && shutdown();",
            "bool EditorDocumentHost::shutdown()", "if (state->dispatching || has_unsaved())", "return false;",
            "if (state->active && (stop(state->running) != Status::Ok || has_unsaved()))",
            "return false;", "state.reset();")
    ordered(release, "if (current == Mode::Blocked)", "return false;", "if (!in_dispatch && handback())",
            "Mode::Deferred : Mode::Blocked", "bool retry()", "if (current != Mode::Blocked)",
            "return false;", "current = Mode::Requested;", "bool cancel()", "current = Mode::Blocked;")
    blocked = main.split("if (release == Release::Blocked) {")[-1].split("if (release == Release::Deferred")[0]
    ordered(blocked, "host->in_dispatch()", "host->drain_blocked_stop()", "(void)iteration();", "return false;")
    if "finish_editor(" in blocked or "retry_shutdown(" in blocked:
        raise AssertionError("automatic retry")
    ordered(main, "if (release == Release::Deferred || release == Release::Requested)",
            "status = Status::Failed;", "return finish_editor();", "host->drain_start()")
    ordered(method("_confirm_egp_release"), "!host || host->release_mode() !=",
            "if (host->retry_shutdown())", "egp_exit = EGPExit::Quit;", "egp_exit_state = _egp_legacy_state();")
    ordered(policy, "return !history_changed && approved == observed;", "Traversal abandoned()", "return {};",
            "NextClose::ResumeQuit : NextClose::RemoveOne")
    ordered(method("_is_closing_editor"), "#else",
            "return tab_closing_menu_option == SCENE_QUIT || tab_closing_menu_option == PROJECT_QUIT_TO_PROJECT_MANAGER || tab_closing_menu_option == PROJECT_RELOAD_CURRENT_PROJECT;", "#endif")
    for source, token in ((header, "editor_quit_policy.h"), (header, "bool egp_exit_current();"),
                          (editor, "bool EditorNode::egp_exit_current()"), (main, "bool Main::desktop_iteration("),
                          (policy, "namespace egp::bridge::editor_quit")):
        check_guard(source, token)


def exercise(**inputs):
    check_quit_sources(**inputs)
    omissions = (
        ("editor", "tab_closing_menu_option = reset.closing_option;"),
        ("editor", "before.abandoned()"),
        ("editor", "reset.current_option"),
        ("editor", "!reset.cache_staged"),
        ("editor", "!reset.tabs_queued"),
        ("editor", "reset.stop_confirmation"),
        ("editor", "editor_quit::next_close"),
        ("editor", "result.push_back(plugin->get_unsaved_status());"),
        ("editor", "get_unsaved_status().is_empty()"),
        ("editor", "history(editor_data.get_scene_history_id(i));"),
        ("editor", "get_history_undo_redo(p_id)->get_version()"),
        ("editor", "editor_quit::current(egp_exit_state, now, egp_history_changed)"),
        ("editor", "_remove_scene(tab_closing_idx);"),
        ("main", "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()"),
        ("main", "if (preserve_trial) {"),
        ("main", "selected_end_pending || (selected_commands && !preserve_trial)"),
        ("main", "node->unload_editor_addons();"),
        ("main", "pending || status != Status::Ok"),
        ("main", "|| !node->egp_exit_current()"),
        ("main", "node->egp_abandon_exit();"),
        ("main", "if (pending && status == Status::Ok && host->has_unsaved())"),
        ("main", "|| host->has_unsaved()"),
        ("main", "host->drain_blocked_stop()"),
        ("main", "host->finish_desktop(keep_changes)"),
        ("main", "node->egp_finish_exit(status != Status::Ok);"),
        ("main", "release == Release::Requested"),
        ("host", "return !keep_changes && shutdown();"),
        ("host", "state->dispatching || has_unsaved()"),
        ("host", "stop(state->running) != Status::Ok || has_unsaved()"),
        ("host", "!state->stop_requested && release.retry()"),
        ("release", "if (current == Mode::Blocked)"),
        ("release", "current = Mode::Requested;"),
        ("editor", "if (host->retry_shutdown())"),
        ("editor", "return tab_closing_menu_option == SCENE_QUIT"),
        ("policy", "!history_changed &&"),
        ("policy", "#ifdef EGP_SELECTED_DESKTOP"),
        ("header", "editor_quit_policy.h"),
    )
    for side, token in omissions:
        if token not in inputs[side]:
            raise AssertionError("missing mutation target " + token)
        changed = dict(inputs)
        changed[side] = inputs[side].replace(token, "")
        try:
            check_quit_sources(**changed)
        except AssertionError:
            continue
        raise AssertionError("missed omission " + token)
    for trigger in ("host->retry_shutdown();", "node->egp_finish_exit(true);"):
        changed = dict(inputs)
        changed["main"] = inputs["main"].replace("const auto stop = host->drain_blocked_stop();",
                                                 trigger + "\nconst auto stop = host->drain_blocked_stop();")
        try:
            check_quit_sources(**changed)
        except AssertionError:
            continue
        raise AssertionError("accepted extra callback " + trigger)
    edits = (
        ("_discard_changes", "TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()", "TOOLS_CLEAR_PROJECT_CACHE"),
        ("_discard_changes", "tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE && ", ""),
        ("_discard_changes", "break;", ""),
        ("_discard_changes", "_update_prev_closed_scenes(path, true);", ""),
        ("_discard_changes", "_update_prev_closed_scenes(path, true);", "_update_prev_closed_scenes(path, true);" * 2),
        ("_discard_changes", "_remove_scene(tab_closing_idx);", ""),
        ("_cancel_close_scene_tab", "tabs_to_close.clear();", "_update_prev_closed_scenes(path, true); tabs_to_close.clear();"),
        ("egp_finish_exit", "_exit_editor(egp_exit_code);", ""),
        ("egp_finish_exit", "_restart_editor(action == EGPExit::Manager);", ""),
        ("_restart_editor", "_exit_editor(EXIT_SUCCESS);", ""),
        ("_exit_editor", "unload_editor_addons();", ""),
        ("_exit_editor", "get_tree()->quit(p_exit_code);", ""),
        ("_is_closing_editor", CACHE_GUARD, CACHE_GUARD.replace("egp_project_key && ", "")),
        ("_is_closing_editor", CACHE_GUARD, CACHE_GUARD.replace("!cmdline_mode && ", "")),
        ("_is_closing_editor", CACHE_GUARD, CACHE_GUARD.replace("tab_closing_menu_option", "current_menu_option")),
        ("_is_closing_editor", CACHE_GUARD, CACHE_GUARD.replace("egp_project_key", "!egp_project_key")),
        ("_is_closing_editor", "return true;", "return false;"),
        ("_is_closing_editor", "#else", "#else\nif (tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE) return true;"),
        ("_scene_tab_closed", "} else {\n\t\t_discard_changes();", "} else {\n\t\treturn;"),
        ("_discard_changes", "_proceed_closing_scene_tabs();", "return;"),
        ("_discard_changes", "if (!_is_closing_editor()) {", "if (true) {"),
        ("_discard_changes", "_remove_scene(tab_closing_idx);", "_remove_scene(tab_closing_idx);" * 2),
        ("_cancel_close_scene_tab", "egp_abandon_exit();", ""),
        ("_cancel_close_scene_tab", "tab_closing_menu_option = -1;", ""),
        ("_cancel_close_scene_tab", "tabs_to_close.clear();", "_remove_scene(tab_closing_idx); tabs_to_close.clear();"),
        ("_proceed_closing_scene_tabs", "_menu_option_confirm(tab_closing_menu_option, true);", ""),
        ("_restart_editor", "if (_defer_egp_exit(", "if (false && _defer_egp_exit("),
        ("egp_abandon_exit", "files_to_delete_on_exit.clear();", ""),
    )
    for method, token, replacement in edits:
        editor = inputs["editor"]
        start = editor.index("EditorNode::" + method + "(")
        pos = editor.index(token, start, editor.index("\n}", start))
        changed = dict(inputs, editor=editor[:pos] + replacement + editor[pos + len(token):])
        try:
            check_quit_sources(**changed)
        except AssertionError:
            continue
        raise AssertionError("accepted cache mutation in " + method + ": " + token)
    return len(omissions) + 2 + len(edits)


def run(engine):
    bridge = engine / "core/egp_world/bridge"
    paths = dict(editor=engine / "editor/editor_node.cpp", main=engine / "main/main.cpp",
                 header=engine / "editor/editor_node.h", policy=bridge / "caller/editor_quit_policy.h",
                 host=bridge / "provider/editor_document_host.cpp", release=bridge / "caller/editor_release.h")
    return exercise(**{name: path.read_text(encoding="utf-8") for name, path in paths.items()})


if __name__ == "__main__":
    print("editor_quit_policy PASS mutations=%d" % run(Path(sys.argv[1])))
