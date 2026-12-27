"""Check the selected desktop timeout handback in ordinary engine sources."""
from pathlib import Path
import re
import sys


def compact(source):
    return " ".join(re.sub(r"//[^\n]*", "", source).split())


def require(body, *fragments):
    pos = 0
    for fragment in fragments:
        token = compact(fragment)
        start = body.find(token, pos)
        if start < 0:
            prefix = body.find(token[:30], pos)
            if prefix >= 0:
                for offset, expected in enumerate(token):
                    if body[prefix + offset:prefix + offset + 1] != expected:
                        raise AssertionError("expected " + token[offset:offset + 95])
            raise AssertionError("missing or misplaced " + token[:95])
        pos = start + len(token)


def check(main, editor, host):
    main, editor, host = map(compact, (main, editor, host))
    require(main, 'arg == "--quit-after") { if (N) { quit_after = N->get().to_int();',
            "bool Main::desktop_iteration(", "status = Status::Ok;", "const auto finish_editor =")
    finish = main.partition("const auto finish_editor =")[2].partition("const bool drain_editor")[0]
    # A timeout without a previous decision must observe legacy changes.
    require(finish, """
        auto *host = node->egp_documents();
        if (!host) { return true; }
        selected_busy = true;
        const bool pending = node->egp_exit_pending();
        const bool unconfirmed = !pending && status == Status::Ok && !EditorNode::is_cmdline_mode() && !node->is_exiting();
        const bool check = pending || status != Status::Ok || unconfirmed;
        bool keep_changes = check && !node->egp_exit_current();
        if (pending && status == Status::Ok && host->has_unsaved()) { keep_changes = true; }
        if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal) {
            node->egp_abandon_exit();
        """, "selected_busy = false; return false;", """
        }
        const bool preserve_trial = unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved();
        if (preserve_trial) { keep_changes = true; }
        selected_busy = false;
        if (selected_end_pending || (selected_commands && !preserve_trial)) { end_selected(); }
        selected_busy = true;
        if (check && !keep_changes) {
            keep_changes = (pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved() ||
                (unconfirmed && node->egp_exit_pending());
        }
        selected_busy = false;
        if (keep_changes && pending && status == Status::Ok && host->release_mode() == Release::Normal) {
            node->egp_abandon_exit();
        """, "selected_busy = false; return false; }", """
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
        status = Status::Failed;
        if (OS::get_singleton()->get_exit_code() == EXIT_SUCCESS) {
            OS::get_singleton()->set_exit_code(EXIT_FAILURE);
        }
        if (host->release_mode() == Release::Blocked) {
        """, "ERR_PRINT(", "} return false; };")
    if finish.count("end_selected();") != 1 or "selected_commands =" in finish or "selected_run =" in finish:
        raise AssertionError("unexpected stop or direct borrow change")
    require(main, "void Main::end_selected() noexcept { if (selected_busy) { selected_end_pending = true; return; }",
            "if (commands && commands->selected_id() == id) { (void)commands->stop_selected(id); }")

    # Both loop arms must reach the barrier. Blocked polling must leave plugins alive.
    blocked = main.partition("if (release == Release::Blocked)")[2].partition("if (release == Release::Deferred")[0]
    if any(call in blocked for call in ("retry_shutdown(", "finish_editor(", "end_selected(", "drain_start(")):
        raise AssertionError("automatic action on blocked poll")
    require(main, "if (release == Release::Blocked) { if (host->in_dispatch()) { status = Status::Refused; return false; }",
            "const auto stop = host->drain_blocked_stop(); if (stop && *stop != Status::Ok) { ERR_PRINT(",

            "(void)iteration(); return false; }", """
        if (release == Release::Deferred || release == Release::Requested) {
            status = Status::Failed;
            return finish_editor();
        }
        if (EditorNode::get_singleton()->egp_exit_pending()) { return finish_editor(); }
        """, "status = *start; end_selected(); return finish_editor();",
            "return (exit || (node && node->egp_exit_pending())) && finish_editor();",
            "status = pass; bool leave = exit || pass != Status::Ok;",
            "if (leave && drain_editor) { return finish_editor(); }",
            "selected_commands->outer_update_us(ticks) : Status::Stale; if (*pass != Status::Ok) { --iterating; return true; }", """
        if ((quit_after > 0) && (Engine::get_singleton()->_process_frames >= quit_after)) {
        #ifdef TOOLS_ENABLED
            quit_after_timeout = true;
        #endif
            exit = true;
        }
        """, "if (fixed_fps != -1) { return exit; }", """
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
        """)
    if main.count("unload_editor_addons(") != 2 or main.count("egp_finish_exit(") != 1:
        raise AssertionError("unexpected teardown site")

    # Plugin-only changes veto an unconfirmed exit. An accepted Discard uses its snapshot.
    require(editor, """
        bool EditorNode::egp_exit_current() {
            if (!egp_exit_pending()) { return !egp_release_has_changes(); }
            const auto now = _egp_legacy_state();
            return egp_exit_pending() && egp::bridge::editor_quit::current(egp_exit_state, now, egp_history_changed);
        }
        """, "void EditorNode::egp_abandon_exit()", "egp_exit = reset.pending;",
            "void EditorNode::_cancel_egp_retry()", "host->cancel_shutdown_retry(); } egp_abandon_exit(); }",
            "void EditorNode::egp_finish_exit(bool failed)", """
        if (action == EGPExit::Idle) { return; }
        if (failed) {
            files_to_delete_on_exit.clear();
            const int previous = OS::get_singleton()->get_exit_code();
            _exit_editor(previous != EXIT_SUCCESS ? previous : (egp_exit_code != EXIT_SUCCESS ? egp_exit_code : EXIT_FAILURE));
        } else if (action == EGPExit::Quit) { _exit_editor(egp_exit_code); }
        """, """
        bool EditorNode::egp_release_has_changes() {
            for (int i = 0; i < editor_data.get_editor_plugin_count(); ++i) {
                if (!editor_data.get_editor_plugin(i)->get_unsaved_status().is_empty()) { return true; }
            }
            return EditorUndoRedoManager::get_singleton()->is_history_unsaved(EditorUndoRedoManager::GLOBAL_HISTORY) ||
                    _next_unsaved_scene(false) >= 0;
        }
        """, "void EditorNode::_exit_editor(", "unload_editor_addons();", "get_tree()->quit(p_exit_code);")
    require(editor, "void EditorNode::_confirm_egp_release()", "if (!host || host->release_mode() != egp::bridge::EditorRelease::Mode::Blocked) { return; }",
            "if (egp_release_has_changes()) { egp_abandon_exit(); _menu_option(SCENE_QUIT); return; }",
            "if (host->retry_shutdown()) { egp_exit = EGPExit::Quit; egp_exit_code = EXIT_FAILURE;")
    # Retained cache traversal must leave history untouched even if the next tab cancels.
    close = editor.partition("void EditorNode::_discard_changes(")[2].partition("case SCENE_RELOAD_SAVED_SCENE:")[0]
    require(close, "case SCENE_TAB_CLOSE: { #ifdef EGP_SELECTED_DESKTOP",
            "if (tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()) { "
            "_proceed_closing_scene_tabs(); break; } #endif "
            "const String path = editor_data.get_scene_path(tab_closing_idx); "
            "if (!path.is_empty()) { _update_prev_closed_scenes(path, true); }",
            "if (!_is_closing_editor()) { _remove_scene(tab_closing_idx);")
    if close.count("_update_prev_closed_scenes(") != 1 or "prev_closed_scenes.push_back" in close:
        raise AssertionError("unexpected history update")
    require(editor, "bool EditorNode::_is_closing_editor() const { #ifdef EGP_SELECTED_DESKTOP "
            "if (!cmdline_mode && egp_project_key && tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE) { return true; }")
    require(host, "bool EditorDocumentHost::retry_shutdown() noexcept { "
            "return state && !state->dispatching && !state->stop_requested && release.retry(); }",
            "bool EditorDocumentHost::finish_desktop(bool keep_changes)", """
        if (state && release_mode() == EditorRelease::Mode::Normal) { state->stop_requested = {}; }
        if (state) { state->discard_tab = {}; }
        cancel_start();
        return release.finish(state && state->dispatching, [this, keep_changes]() noexcept {
            return !keep_changes && shutdown();
        });
        """)


def exercise(main, editor, host):
    sources = dict(main=main, editor=editor, host=host)
    check(**sources)
    mutations = (
        ("main", "unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved()",
         "host->has_unsaved() && host->release_mode() == Release::Normal && unconfirmed"),
        ("main", "unconfirmed && host->release_mode()", "keep_changes && host->release_mode()"),
        ("main", "Release::Normal && host->has_unsaved()", "Release::Normal && keep_changes"),
        ("main", "if (preserve_trial) { keep_changes = true; }", ""),
        ("main", "selected_end_pending || (selected_commands && !preserve_trial)",
         "(selected_commands && !preserve_trial) || selected_end_pending"),
        ("main", "selected_end_pending || (selected_commands && !preserve_trial)",
         "(selected_end_pending || selected_commands) && !preserve_trial"),
        ("main", "if (check && !keep_changes)", "end_selected(); if (check && !keep_changes)"),
        ("main", "const auto stop = host->drain_blocked_stop();", "host->retry_shutdown(); const auto stop = host->drain_blocked_stop();"),
        ("main", "status = pass;", "status = Status::Ok;"),
        ("main", "if (*pass != Status::Ok)", "if (false)"),
        ("main", "set_exit_code(EXIT_FAILURE);", "set_exit_code(EXIT_SUCCESS);"),
        ("main", "node->egp_abandon_exit(); status = Status::Failed;", "node->egp_abandon_exit(); status = Status::Ok;"),
        ("editor", "if (host->retry_shutdown())", "if (true)"),
        ("editor", "egp_exit = EGPExit::Quit; egp_exit_code = EXIT_FAILURE;", "egp_exit = EGPExit::Quit; egp_exit_code = EXIT_SUCCESS;"),
        ("editor", "TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()", "TOOLS_CLEAR_PROJECT_CACHE"),
        ("editor", "_proceed_closing_scene_tabs(); break; } #endif", "_update_prev_closed_scenes(path, true); _proceed_closing_scene_tabs(); break; } #endif"),
        ("editor", "_proceed_closing_scene_tabs(); break; } #endif", "_proceed_closing_scene_tabs(); } #endif"),
        ("host", "!state->stop_requested && release.retry()", "release.retry()"),
        ("main", " || unconfirmed;", ";"),
        ("main", "!pending && status == Status::Ok", "!pending"),
        ("main", " && !node->is_exiting();", ";"),
        ("main", "check && !node->egp_exit_current()", "false"),
        ("main", "(pending && !node->egp_exit_pending())", "false"),
        ("main", "(unconfirmed && node->egp_exit_pending())", "false"),
        ("main", "|| host->has_unsaved() ||", "||"),
        ("main", "host->finish_desktop(keep_changes)", "host->finish_desktop(false)"),
        ("main", "unconfirmed && fixed_fps == -1 &&", ""),
        ("main", "node->unload_editor_addons();", ""),
        ("main", "&& node->egp_documents())", ")"),
        ("main", "node->egp_documents()) { return exit;", "node->egp_documents()) { return false;"),
        ("main", "EditorNode::get_singleton()->unload_editor_addons();", ""),
        ("main", "(void)iteration();", "node->unload_editor_addons(); (void)iteration();"),
        ("main", "node->egp_finish_exit(status != Status::Ok)", "node->egp_finish_exit(false)"),
        ("main", "exit || pass != Status::Ok", "exit"),
        ("main", "Release::Deferred || release == Release::Requested", "Release::Requested"),
        ("main", "quit_after_timeout = true;", "quit_after_timeout = false;"),
        ("editor", "return !egp_release_has_changes();", "return true;"),
        ("editor", "get_unsaved_status().is_empty()) { return true; }", "get_unsaved_status().is_empty()) { return false; }"),
        ("editor", "!editor_data.get_editor_plugin(i)->get_unsaved_status().is_empty()", "false"),
        ("editor", "editor_quit::current(egp_exit_state, now, egp_history_changed)", "editor_quit::current(egp_exit_state, now, false)"),
        ("editor", "host->cancel_shutdown_retry();", ""),
        ("editor", "if (action == EGPExit::Idle)", "if (false)"),
        ("editor", "if (failed) {", "if (false) {"),
        ("host", "return !keep_changes && shutdown();", "return shutdown();"),
    )
    for key, old, new in mutations:
        if old not in compact(sources[key]):
            raise AssertionError("missing negative target " + old)
        changed = sources.copy()
        changed[key] = compact(sources[key]).replace(old, new)
        try:
            check(**changed)
        except AssertionError:
            continue
        raise AssertionError("accepted mutation " + old)
    return len(mutations)


def run(engine):
    return exercise(*(engine.joinpath(path).read_text(encoding="utf-8") for path in (
        "main/main.cpp", "editor/editor_node.cpp", "core/egp_world/bridge/provider/editor_document_host.cpp")))


if __name__ == "__main__":
    print("editor_quit_timeout PASS mutations=%d" % run(Path(sys.argv[1])))
