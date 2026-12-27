"""Portable controls for Main's checked and deferred selected-owner handback."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


ENGINE = Path(__file__).resolve().parents[3] / 'egp-engine'
MAIN = ENGINE / 'main'
ENTRY = ENGINE / 'core/egp_world/bridge/provider/project_entry.cpp'
DESKTOP = 'bool Main::desktop_iteration('
BRIDGE = 'core/egp_world/bridge'
EDITOR_UNIT = f'{BRIDGE}/provider/editor_document_host.cpp'
MIXED_UNIT = f'{BRIDGE}/provider/editor_mixed.cpp'
HOST_FILES = (
    f'{BRIDGE}/caller/editor_document_host.h',
    f'{BRIDGE}/caller/editor_release.h',
    f'{BRIDGE}/provider/document_feed.h',
    EDITOR_UNIT,
    f'{BRIDGE}/provider/editor_document.h',
    f'{BRIDGE}/provider/editor_start_intent.h',
)
EDITOR_BINDINGS = (
    ('editor/editor_node.cpp', 'bool EditorNode::egp_release_has_changes()'),
    ('editor/editor_node.h',
     'egp::bridge::EditorDocumentHost &egp_documents() { return egp_document_host; }'),
    ('editor/run/editor_run_bar.cpp', 'EditorNode::get_singleton()->egp_documents().cancel_start();'),
)
EDITOR_DRAIN = """
    const bool drain_editor = editor && EditorNode::get_singleton() &&
            DisplayServer::get_singleton()->get_name() != NULL_DISPLAY_DRIVER;
"""
EDITOR_HANDBACK = """
    #ifdef TOOLS_ENABLED
    if (leave && drain_editor) { return finish_editor(); }
    #endif
"""
DESKTOP_GUARD = """
    using egp::bridge::Status;
    if (selected_busy || is_iterating()) { status = Status::Refused; return false; }
    status = Status::Ok;
"""
SELECTED_RELEASE = """
    selected_busy = true;
    Status pass = Status::Ok;
    const bool exit = iteration_impl(&pass);
    selected_busy = false;
    if (pass == Status::Ok && selected_commands->selected_id() != selected_run) {
        pass = selected_commands->selected_id() ? Status::Stale : Status::Closed;
    }
    status = pass;
    const bool leave = exit || pass != Status::Ok;
    if (leave || selected_end_pending) { end_selected(); }
"""

PROJECT_HEADER = f'{BRIDGE}/caller/editor_project.h'
PROJECT_EDITORS = (
    ('editor/editor_node.cpp', 'egp_project_key = egp_project.create_empty();'),
    ('editor/editor_node.h', 'return egp_project_key ? egp_project.resolve(*egp_project_key) : nullptr;'),
    ('editor/run/editor_run_bar.cpp',
     'if (auto *node = EditorNode::get_singleton()) { if (auto *host = node->egp_documents())'),
)
NULL_HOST = 'auto *host = node->egp_documents(); if (!host) { return true; }'
HOST_DRAIN = 'if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr)'
PROJECT_FINISH = """
    if (host->finish_desktop(keep_changes)) {
        selected_busy = true; node->egp_finish_exit(status != Status::Ok);
        selected_busy = false; return true;
    }
"""
PROJECT_LEAVE = """
    bool leave = exit || pass != Status::Ok;
    #ifdef TOOLS_ENABLED
    if (drain_editor && EditorNode::get_singleton() && EditorNode::get_singleton()->egp_exit_pending()) {
        leave = true;
    }
    #endif
"""
PROJECT_RELEASE = SELECTED_RELEASE.replace('const bool leave = exit || pass != Status::Ok;', PROJECT_LEAVE)
FALLBACK = 'return leave;'
END_SELECTED = 'if (leave || selected_end_pending) { end_selected(); }'
EXIT_POLICY = f'{BRIDGE}/caller/editor_quit_policy.h'
STOP_BORROW = 'if (selected_commands || selected_end_pending) { end_selected(); }'
PRESERVE_TRIAL = """
    const bool preserve_trial = unconfirmed && host->release_mode() == Release::Normal && host->has_unsaved();
    if (preserve_trial) { keep_changes = true; }
"""
PRESERVED_STOP = 'if (selected_end_pending || (selected_commands && !preserve_trial)) { end_selected(); }'
EXIT_CHECK = """
    selected_busy = true;
    const bool pending = node->egp_exit_pending();
    const bool check = pending || status != Status::Ok;
    bool keep_changes = check && !node->egp_exit_current();
    if (pending && status == Status::Ok && host->has_unsaved()) { keep_changes = true; }
    if (pending && keep_changes && status == Status::Ok && host->release_mode() == Release::Normal) {
        node->egp_abandon_exit();
        node->show_warning(TTR("Changes were made after the exit decision. Review them and choose Quit or Reload again."));
        selected_busy = false;
        return false;
    }
    selected_busy = false;
"""
EXIT_RECHECK = """
    selected_busy = true;
    if (check && !keep_changes) {
        keep_changes = (pending && !node->egp_exit_pending()) || !node->egp_exit_current() || host->has_unsaved();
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


TIMEOUT_GUARD = """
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
TIMEOUT_UNLOAD = """
    if (unconfirmed && fixed_fps == -1 && quit_after > 0 && Engine::get_singleton()->_process_frames >= quit_after) {
        node->unload_editor_addons();
    }
"""
TIMEOUT_CHECK = """
    const bool unconfirmed = !pending && status == Status::Ok && !EditorNode::is_cmdline_mode() && !node->is_exiting();
    const bool check = pending || status != Status::Ok || unconfirmed;
"""

SIGNATURE = 'bool Main::end_selected_for(egp::bridge::PlayOwner &commands, uint64_t id) noexcept'
IDLE = '''
    if (!id) {
        return !selected_busy && !selected_end_pending && !selected_commands && !selected_run &&
                !commands.selected_id() && !commands.play_epoch();
    }
'''
IDENTITY = '''
    if (selected_commands != &commands || selected_run != id || commands.selected_id() != id) {
        return false;
    }
'''
DEFER = 'if (selected_busy) { end_selected(); return false; }'
HAND_BACK = '''
    if (commands.stop_selected(id) != egp::bridge::Status::Ok) { return false; }
    selected_commands = nullptr;
    selected_run = 0;
    selected_end_pending = false;
    return true;
'''


class WorldDesktopOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = compact((MAIN / 'main.cpp').read_text(encoding='utf-8'))
        cls.header = compact((MAIN / 'main.h').read_text(encoding='utf-8'))
        cls.entry = compact(ENTRY.read_text(encoding='utf-8'))

        graph = (ENGINE / 'xmake/main_providers.lua').read_text(encoding='utf-8')
        cls.units = tuple(re.findall(r'"([^"]+)"', body(compact(graph), 'local units =')))
        cls.host_files = tuple((ENGINE / path).is_file() for path in HOST_FILES)
        cls.editors = {path: compact((ENGINE / path).read_text(encoding='utf-8')) for path, _ in EDITOR_BINDINGS}
        cls.approval = (ENGINE / EXIT_POLICY).is_file()
        # The iteration timeout site is independent of the handback callback.
        cls.timeout = compact(TIMEOUT_GUARD) in cls.main
        cls.project_finish = PROJECT_FINISH
        cls.exit_check = EXIT_CHECK
        cls.exit_recheck = EXIT_RECHECK
        if cls.timeout:
            cls.project_finish = PROJECT_FINISH.replace('node->egp_finish_exit', TIMEOUT_UNLOAD + 'node->egp_finish_exit')
            cls.exit_check = EXIT_CHECK.replace('const bool check = pending || status != Status::Ok;', TIMEOUT_CHECK)
            cls.exit_recheck = EXIT_RECHECK.replace('host->has_unsaved();',
                                                    'host->has_unsaved() || (unconfirmed && node->egp_exit_pending());')
        cls.preserve = 'preserve_trial' in body(cls.main, DESKTOP)
        cls.stop_borrow = PRESERVED_STOP if cls.preserve else STOP_BORROW
        if cls.preserve:
            # Insert before the final busy reset, leaving the ordinary pending veto intact.
            prefix, reset, suffix = cls.exit_check.rpartition('selected_busy = false;')
            cls.exit_check = prefix + PRESERVE_TRIAL + reset + suffix
        cls.project = (ENGINE / PROJECT_HEADER).is_file()
        cls.editor_bindings = tuple(compact(marker) in cls.editors[path]
                                    for path, marker in EDITOR_BINDINGS + PROJECT_EDITORS)

    def host_variant(self, units, desktop, host_files, editor_bindings):
        """Require consistent provider, Main and editor inputs before choosing a tail."""
        self.assertEqual(len(units), len(set(units)), 'duplicate selected provider')
        self.assertIn(MIXED_UNIT, units)
        self.assertIn(len(units), (30, 31), 'unsupported selected provider count')
        joined = len(units) == 31
        self.assertEqual(EDITOR_UNIT in units, joined, 'inconsistent editor provider')
        if joined:
            self.assertEqual(units.index(EDITOR_UNIT), units.index(MIXED_UNIT) + 1)
        self.assertEqual(host_files, (joined,) * len(HOST_FILES), 'partial editor host files')
        self.assertFalse(self.project and not joined, 'project owner needs the 31-unit host')
        bare = joined and not self.project
        self.assertEqual(editor_bindings, (joined, bare, bare) + (self.project,) * len(PROJECT_EDITORS),
                         'partial editor bindings')
        for marker in ('const auto finish_editor = [&status]()', EDITOR_DRAIN, 'return finish_editor();'):
            self.assertEqual(compact(marker) in desktop, joined, 'inconsistent Main editor handback')
        for marker in (NULL_HOST, HOST_DRAIN, self.project_finish):
            self.assertEqual(compact(marker) in desktop, self.project, 'partial nullable Main owner')
        for marker in ('node->egp_exit_current()', 'node->egp_abandon_exit()', self.stop_borrow):
            self.assertEqual(compact(marker) in desktop, self.approval, 'partial exit approval')
        self.assertEqual('editor_quit_policy.h' in self.editors['editor/editor_node.h'], self.approval)
        self.assertFalse(self.approval and not self.project)
        self.assertEqual('unconfirmed' in desktop, self.timeout, 'partial timeout handback')
        self.assertFalse(self.timeout and not self.approval)
        self.assertFalse(self.preserve and not self.timeout)
        self.assertEqual(compact(PRESERVE_TRIAL) in desktop, self.preserve, 'partial raw dirty veto')
        self.assertEqual(compact(STOP_BORROW) in desktop, self.approval and not self.preserve)
        return joined

    def check(self, source, verify, *changes):
        verify(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                anchor = compact(before)
                self.assertEqual(source.count(anchor), 1)
                changed = source.replace(anchor, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def exact(self, source, signature, expected):
        self.assertEqual(body(source, signature), compact(expected), signature)

    def test_equal_foreign_serial_and_stale_serial_refuse_before_any_side_effect(self):
        def verify(source):
            self.exact(source, SIGNATURE, IDLE + IDENTITY + DEFER + HAND_BACK)

        self.check(self.main, verify,
                   ('selected_commands != &commands ||', ''),
                   ('selected_commands != &commands || selected_run != id',
                    '(selected_commands != &commands && selected_run != id)'),
                   ('selected_run != id ||', ''),
                   ('|| commands.selected_id() != id', ''),
                   ('selected_commands != &commands', 'selected_commands == &commands'),
                   (IDENTITY + DEFER, DEFER + IDENTITY),
                   (IDENTITY + DEFER, IDENTITY.replace('return false;', 'selected_end_pending = true; return false;') + DEFER),
                   (IDENTITY + DEFER, IDENTITY.replace('return false;', '(void)commands.stop_selected(id); return false;') + DEFER),
                   (DEFER, 'if (selected_busy) { end_selected(); return true; }'),
                   (DEFER, 'if (selected_busy) { return false; }'),
                   (HAND_BACK, HAND_BACK.replace('selected_commands = nullptr;', '').replace('if (commands.stop_selected', 'selected_commands = nullptr; if (commands.stop_selected')),
                   (HAND_BACK, HAND_BACK.replace('if (commands.stop_selected(id) != egp::bridge::Status::Ok) { return false; }', '(void)commands.stop_selected(id);')))

    def test_zero_handback_requires_no_live_or_borrowed_owner(self):
        def verify(source):
            self.assertTrue(body(source, SIGNATURE).startswith(compact(IDLE + IDENTITY)))

        self.check(self.main, verify,
                   (IDLE, IDLE.replace('!selected_busy &&', '')),
                   (IDLE, IDLE.replace('!selected_end_pending &&', '')),
                   (IDLE, IDLE.replace('!selected_commands &&', '')),
                   (IDLE, IDLE.replace('!selected_run &&', '')),
                   (IDLE, IDLE.replace('!commands.selected_id() &&', '')),
                   (IDLE, IDLE.replace('&& !commands.play_epoch()', '')),
                   (IDLE, 'if (!id) { end_selected(); return true; }'))

    def test_matching_busy_request_retains_borrow_until_outer_unwind(self):
        desktop = body(self.main, DESKTOP)
        joined = self.host_variant(self.units, desktop, self.host_files, self.editor_bindings)

        release = PROJECT_RELEASE if self.project else SELECTED_RELEASE
        finish = self.project_finish if self.project else 'if (host.finish_desktop(keep_changes)) { return true; }'

        tail = release + (EDITOR_HANDBACK if joined else '') + FALLBACK
        if self.approval:
            release = release.replace(END_SELECTED, '')
            tail = release + EDITOR_HANDBACK + END_SELECTED + FALLBACK

        def verify(source):
            self.assertIn(compact(IDENTITY + DEFER + HAND_BACK), body(source, SIGNATURE))
            self.exact(source, 'void Main::end_selected()', '''
                if (selected_busy) { selected_end_pending = true; return; }
                selected_end_pending = false;
                auto *commands = selected_commands; const auto id = selected_run;
                selected_commands = nullptr; selected_run = 0;
                if (commands && commands->selected_id() == id) { (void)commands->stop_selected(id); }
            ''')
            desktop = body(source, DESKTOP)
            self.assertTrue(desktop.startswith(compact(DESKTOP_GUARD)))
            self.assertTrue(desktop.endswith(compact(tail)), 'selected release and handback order')
            if self.approval:
                callback = body(desktop, 'const auto finish_editor = [&status]()')
                self.assertIn(compact(NULL_HOST + self.exit_check + self.stop_borrow + self.exit_recheck + finish), callback)
                self.assertEqual(callback.count('end_selected();'), 1)
                if self.timeout:
                    self.assertEqual(source.count(compact(TIMEOUT_GUARD)), 1)
                    self.assertEqual(callback.count('unload_editor_addons();'), 1)
            elif joined:
                require_order(body(desktop, 'const auto finish_editor = [&status]()'),
                              'selected_busy = true;',
                              'const bool keep_changes = status != Status::Ok && node->egp_release_has_changes();',
                              'selected_busy = false;',
                              'if (selected_end_pending) { end_selected(); }',
                              finish)
            require_order(body(source, 'bool Main::iteration()'),
                          'const bool nested = selected_busy; selected_busy = true; const bool exit = iteration_impl(nullptr);',
                          'selected_busy = nested; if (!nested && selected_end_pending) { end_selected(); }')

        changes = [
            ('if (selected_busy) { selected_end_pending = true; return; }', 'if (selected_busy) { return; }'),
            (DEFER, 'if (selected_busy) { selected_commands = nullptr; end_selected(); return false; }'),
            ('if (leave || selected_end_pending)', 'if (leave)'),
            ('if (!nested && selected_end_pending)', 'if (selected_end_pending)'),
            ('commands && commands->selected_id() == id', 'commands'),
            (DESKTOP_GUARD, DESKTOP_GUARD.replace('selected_busy || ', '')),
            (DESKTOP_GUARD, DESKTOP_GUARD.replace(' || is_iterating()', '')),
            (tail, 'return false;'),
        ]
        if joined:
            changes.extend((
                (EDITOR_HANDBACK, ''),
                (EDITOR_HANDBACK, EDITOR_HANDBACK.replace('leave && drain_editor', 'drain_editor')),
                (EDITOR_HANDBACK, EDITOR_HANDBACK.replace('leave && drain_editor', 'leave')),
                (EDITOR_HANDBACK, EDITOR_HANDBACK.replace('#ifdef', '#ifndef')),
                (EDITOR_HANDBACK, EDITOR_HANDBACK.replace('return finish_editor();', '(void)finish_editor();')),
                (release + EDITOR_HANDBACK, EDITOR_HANDBACK + release),
            ))
        if self.approval:
            changes.extend((
                (EDITOR_HANDBACK + END_SELECTED, END_SELECTED + EDITOR_HANDBACK),
                (tail, release + END_SELECTED + FALLBACK + EDITOR_HANDBACK),
                (self.stop_borrow, ''),
                (self.exit_check + self.stop_borrow, self.stop_borrow + self.exit_check),
                (self.exit_check, self.exit_check.replace('selected_busy = false;', '')),
                (self.exit_check, self.exit_check.replace('host->has_unsaved()', 'false')),
                (self.exit_check, self.exit_check.replace('!node->egp_exit_current()', 'false')),
                (self.exit_check, self.exit_check.replace('node->egp_abandon_exit();', '')),
                (self.exit_recheck, ''),
                (self.exit_recheck, self.exit_recheck.replace('!node->egp_exit_pending()', 'false')),
                (self.exit_recheck, self.exit_recheck.replace('!node->egp_exit_current()', 'false')),
                (self.exit_recheck, self.exit_recheck.replace('host->has_unsaved()', 'false')),
                (self.exit_recheck, self.exit_recheck.replace('node->egp_abandon_exit();', '')),
                (self.exit_recheck + finish, finish + self.exit_recheck),
            ))
            if self.preserve:
                changes.extend((
                    (PRESERVE_TRIAL, ''),
                    (PRESERVE_TRIAL, PRESERVE_TRIAL.replace('unconfirmed && ', '')),
                    (PRESERVE_TRIAL, PRESERVE_TRIAL.replace('Release::Normal', 'Release::Blocked')),
                    (PRESERVE_TRIAL, PRESERVE_TRIAL.replace('host->has_unsaved()', 'true')),
                    (PRESERVE_TRIAL, PRESERVE_TRIAL.replace('keep_changes = true;', '')),
                    (PRESERVED_STOP, STOP_BORROW),
                    (PRESERVED_STOP, PRESERVED_STOP.replace('selected_end_pending || ', '')),
                    (PRESERVED_STOP, PRESERVED_STOP.replace('selected_commands && ', '')),
                    (PRESERVED_STOP, PRESERVED_STOP.replace('!preserve_trial', 'preserve_trial')),
                    (PRESERVED_STOP, 'selected_run = 0;' + PRESERVED_STOP),
                ))
            else:
                changes.extend((
                    (STOP_BORROW, STOP_BORROW.replace('selected_commands || ', '')),
                    (STOP_BORROW, STOP_BORROW.replace(' || selected_end_pending', '')),
                    (STOP_BORROW, PRESERVED_STOP),
                ))
            if self.timeout:
                changes.extend((
                    (TIMEOUT_CHECK, TIMEOUT_CHECK.replace(' || unconfirmed', '')),
                    (TIMEOUT_CHECK, TIMEOUT_CHECK.replace('!pending && ', '')),
                    (self.exit_recheck, EXIT_RECHECK),
                    (TIMEOUT_GUARD, TIMEOUT_GUARD.replace('return exit;', 'node->unload_editor_addons();')),
                    (TIMEOUT_GUARD, TIMEOUT_GUARD.replace(' && node->egp_documents()', '')),
                    (TIMEOUT_UNLOAD, ''),
                    (TIMEOUT_UNLOAD, TIMEOUT_UNLOAD.replace('fixed_fps == -1 && ', '')),
                    (self.project_finish, TIMEOUT_UNLOAD + PROJECT_FINISH),
                ))
        elif joined:
            changes.extend((
                (EDITOR_HANDBACK + FALLBACK, FALLBACK + EDITOR_HANDBACK),
                ('if (selected_end_pending) { end_selected(); }' + finish, finish),
                ('selected_busy = false; if (selected_end_pending) { end_selected(); }' + finish,
                 'if (selected_end_pending) { end_selected(); } selected_busy = false;' + finish),
            ))
        self.check(self.main, verify, *changes)

    def test_mixed_predecessors_refuse_before_tail_selection(self):
        desktop = body(self.main, DESKTOP)
        joined = self.host_variant(self.units, desktop, self.host_files, self.editor_bindings)
        if joined:
            other_units = tuple(unit for unit in self.units if unit != EDITOR_UNIT)
        else:
            position = self.units.index(MIXED_UNIT) + 1
            other_units = self.units[:position] + (EDITOR_UNIT,) + self.units[position:]

        for label, units, main, files, bindings in (
            ('other provider graph', other_units, desktop, self.host_files, self.editor_bindings),
            ('duplicate provider', self.units[:-1] + self.units[:1], desktop, self.host_files, self.editor_bindings),
            ('unknown provider count', self.units + ('other.cpp', 'extra.cpp'), desktop,
             self.host_files, self.editor_bindings),
            ('mixed Main', self.units, compact(EDITOR_DRAIN) if not joined else
             desktop.replace(compact(EDITOR_DRAIN), ''), self.host_files, self.editor_bindings),
            *(
                (path, self.units, desktop,
                 self.host_files[:index] + (not joined,) + self.host_files[index + 1:],
                 self.editor_bindings)
                for index, path in enumerate(HOST_FILES)
            ),
            *(
                (path, self.units, desktop, self.host_files,
                 self.editor_bindings[:index] + (not self.editor_bindings[index],) + self.editor_bindings[index + 1:])
                for index, (path, _) in enumerate(EDITOR_BINDINGS + PROJECT_EDITORS)
            ),
        ):
            with self.subTest(input=label), self.assertRaises(AssertionError):
                self.host_variant(units, main, files, bindings)

    def test_nullable_project_owner_paths(self):
        desktop = body(self.main, DESKTOP)
        self.host_variant(self.units, desktop, self.host_files, self.editor_bindings)
        if not self.project:
            return

        iteration = """
            if (drain_editor) {
                const bool exit = iteration();
                EditorNode *node = EditorNode::get_singleton();
                return (exit || (node && node->egp_exit_pending())) && finish_editor();
            }
        """
        failure = ('node->egp_abandon_exit();' if self.approval else '') + 'status = Status::Failed;'

        def verify_main(source):
            desktop = body(source, DESKTOP)
            callback = body(desktop, 'const auto finish_editor = [&status]()')
            self.assertTrue(callback.startswith(compact(
                'EditorNode *node = EditorNode::get_singleton(); if (!node) { return true; }' + NULL_HOST)))
            require_order(callback, self.project_finish, failure, 'if (host->release_mode() == Release::Blocked)',
                          'return false;')
            self.assertNotIn('egp_project', callback)
            require_order(desktop, HOST_DRAIN, 'const auto release = host->release_mode();',
                          'const auto start = host->drain_start();', 'if (!selected_commands) {',
                          iteration, 'return iteration();')

        self.check(self.main, verify_main,
                   (NULL_HOST, 'auto *host = node->egp_documents();'),
                   (NULL_HOST, NULL_HOST.replace('return true;', 'return false;')),
                   (HOST_DRAIN, HOST_DRAIN.replace('drain_editor ?', 'true ?')),
                   (iteration, iteration.replace('&& finish_editor()', '')),
                   (iteration, iteration.replace('exit ||', 'exit &&')),
                   (self.project_finish, self.project_finish.replace('if (host->finish_desktop(keep_changes))', 'if (true)')),
                   (self.project_finish + failure, self.project_finish + failure + 'egp_project_key.reset();'))

        absent = 'if (cmdline_mode || !host || !host->needs_handback()) { return false; }'
        create = 'if (_can_create_egp_project()) { egp_project_key = egp_project.create_empty(); }'
        start = 'if (auto *host = egp_documents(); host && _can_start_egp_trial()) { (void)host->request_start(); }'
        stop = """
            if (auto *host = egp_documents(); host && host->release_mode() == egp::bridge::EditorRelease::Mode::Normal) {
                host->request_stop();
            }
        """

        barrier = 'egp_held_trial' in self.editors['editor/editor_node.h']
        if barrier:
            stop = """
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

        cache_guard = """
            bool EditorNode::_is_closing_editor() const {
            #ifdef EGP_SELECTED_DESKTOP
                if (!cmdline_mode && egp_project_key && tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE) {
                    return true;
                }
                return egp::bridge::editor_quit::next_close(
        """
        retained = 'tab_closing_menu_option == TOOLS_CLEAR_PROJECT_CACHE && _is_closing_editor()'
        editor_source = self.editors['editor/editor_node.cpp']
        restart = compact(cache_guard) in editor_source

        def verify_editor(source):
            menu = body(source, 'void EditorNode::_tool_menu_option(')
            for label, action in (('NEW_PROJECT', create), ('START_TRIAL', start), ('STOP_TRIAL', stop)):
                self.assertIn(compact(f'case TOOLS_EGP_{label}: {{' + action + '} break;'), menu)
            self.assertEqual(source.count(compact('egp_project.create_empty()')), 1)
            self.assertEqual(compact(cache_guard) in source, restart)
            self.assertFalse(compact(retained) in source and not restart)
            self.assertFalse(restart and not self.approval)
            self.assertEqual(source.count('egp_project_key'), 3 if restart else 2)
            self.assertTrue(body(source, 'bool EditorNode::_defer_egp_exit(').startswith(
                compact('auto *host = egp_documents();' + absent)))

        self.check(self.editors['editor/editor_node.cpp'], verify_editor,
                   (create, create.replace('_can_create_egp_project()', 'true')),
                   (absent, absent.replace(' || !host ||', ' ||')),
                   (absent, absent.replace('return false;', 'return true;')),
                   (start, start.replace('host && ', '')),
                   (stop, stop.replace('host && ', '')),
                   (stop, stop.replace('host->request_stop();', 'egp_project_key.reset();')))
        if barrier:
            self.check(self.editors['editor/editor_node.cpp'], verify_editor,
                       (stop, stop.replace('host && ', '', 1)),
                       (stop, stop.replace('else if (host && ', 'else if (')),
                       (stop, stop.replace('egp_held_trial = {};', '')),
                       (stop, stop.replace('request_blocked_stop(held)', 'request_blocked_stop({})')))
        if restart:
            self.check(editor_source, verify_editor,
                       (cache_guard, cache_guard.replace('!cmdline_mode && ', '')),
                       (cache_guard, cache_guard.replace('egp_project_key && ', '')),
                       (cache_guard, cache_guard.replace('return true;', 'return false;')))
        borrow = PROJECT_EDITORS[1][1]
        self.check(self.editors['editor/editor_node.h'],
                   lambda source: self.exact(source, 'egp::bridge::EditorDocumentHost *egp_documents()', borrow),
                   (borrow, 'return egp_project.resolve(*egp_project_key);'))

        project = compact((ENGINE / PROJECT_HEADER).read_text(encoding='utf-8'))
        resolve = """
            if (!identity || key.origin.lock() != identity || !host.project_floor()) { return nullptr; }
            return &host;
        """
        self.check(project, lambda source: self.exact(
            source, 'EditorDocumentHost *resolve(const Key &key) & noexcept', resolve),
            (resolve, resolve.replace(' || key.origin.lock() != identity', '')),
            (resolve, resolve.replace(' || !host.project_floor()', '')))
        one_project = 'if (identity) { return {}; }'
        self.check(project, lambda source: self.assertTrue(
            body(source, 'std::optional<Key> create_empty() &').startswith(compact(one_project))),
            (one_project, ''))

        provider = compact((ENGINE / f'{BRIDGE}/provider/editor_document_host.cpp').read_text(encoding='utf-8'))
        stop_request = 'cancel_start(); if (state && state->running) { state->stop_requested = state->running; }'
        drain = """
            if (!state) { return std::nullopt; }
            if (state->dispatching) { return Status::Refused; }
            if (state->stop_requested) {
                const Tab requested = state->stop_requested;
                state->stop_requested = {};
                return stop(requested);
            }
            return state->intent.dispatch(*this);
        """
        if barrier:
            stop_request = stop_request.replace('state->running)', 'state->running && release_mode() == EditorRelease::Mode::Normal)')
            drain = drain.replace('!state)', '!state || release_mode() != EditorRelease::Mode::Normal)')
        stop_commit = """
            if (result == Status::Ok) {
                cancel_start(); state->stop_requested = {}; state->running = {};
            }
        """
        shutdown = """
            if (!state) { return true; }
            cancel_start();
            if (state->dispatching || has_unsaved()) { return false; }
            if (state->active && (stop(state->running) != Status::Ok || has_unsaved())) { return false; }
            state.reset(); return true;
        """

        # Select the contract independently of the cleanup being tested.
        caller = compact((ENGINE / f'{BRIDGE}/caller/editor_document_host.h').read_text(encoding='utf-8'))
        editor = self.editors['editor/editor_node.cpp']
        markers = (
            'confirm_discard()' in caller,
            'boolnavigate(' in caller,
            'TOOLS_EGP_DISCARD_DOCUMENT' in editor,
            'TOOLS_EGP_DOCUMENT_TABS' in editor,
            'Tabdiscard_tab;' in provider,
            'EditorDocumentHost::confirm_discard()' in provider,
            'EditorDocumentHost::navigate(' in provider,
        )
        self.assertEqual(len(set(markers)), 1, 'partial project navigation inputs')
        navigation = markers[0]
        reset = 'if (state) { state->discard_tab = {}; }'
        finish = """
            cancel_start();
            return release.finish(state && state->dispatching, [this, keep_changes]() noexcept {
                return !keep_changes && shutdown();
            });
        """
        self.assertEqual('drain_blocked_stop(' in caller, barrier)
        self.assertFalse(barrier and not navigation)
        self.assertFalse(self.approval and not barrier)
        clear_stop = ''
        if barrier:
            clear_stop = 'if (state && release_mode() == EditorRelease::Mode::Normal) { state->stop_requested = {}; }'
        expected_finish = clear_stop + reset + finish if navigation else finish

        def verify_provider(source):
            self.exact(source, 'void EditorDocumentHost::request_stop() noexcept', stop_request)
            self.exact(source, 'std::optional<Status> EditorDocumentHost::drain_start()', drain)
            require_order(body(source, 'bool EditorDocumentHost::request_start()'),
                          'if (state && state->stop_requested) { return false; }', 'state->intent.request(*this)')
            require_order(body(source, 'Status EditorDocumentHost::begin('),
                          'if (result == Status::Ok) { state->running = issuing; }')
            require_order(body(source, 'Status EditorDocumentHost::stop('),
                          'const auto result = state->documents.stop(State::native(tab));', stop_commit,
                          'state->dispatching = false; return result;')
            self.exact(source, 'bool EditorDocumentHost::finish_desktop(bool keep_changes) noexcept',
                       expected_finish)
            self.exact(source, 'bool EditorDocumentHost::shutdown() noexcept', shutdown)

        if barrier:
            self.check(provider, verify_provider,
                       (expected_finish, reset + finish),
                       (expected_finish, clear_stop.replace('Normal', 'Blocked') + reset + finish),
                       (stop_request, stop_request.replace('Normal', 'Blocked')),
                       (drain, drain.replace('Normal', 'Blocked')))
        if navigation:
            self.check(provider, verify_provider,
                       (expected_finish, clear_stop + finish),
                       (expected_finish, clear_stop + finish.replace('cancel_start();', 'cancel_start();' + reset)),
                       (expected_finish, clear_stop + finish + reset),
                       (expected_finish, clear_stop + reset + 'shutdown();' + finish),
                       (expected_finish, expected_finish.replace('state && state->dispatching', 'false')),
                       (expected_finish, expected_finish.replace('cancel_start();', '')),
                       (shutdown, shutdown.replace(' || has_unsaved()', '', 1)),
                       (shutdown, shutdown.replace(' != Status::Ok || has_unsaved()', ' != Status::Ok')))

        self.check(provider, verify_provider,
                   (stop_request, stop_request.replace('cancel_start();', '')),
                   (stop_request, stop_request.replace('= state->running;', '= {};')),
                   (drain, drain.replace('return stop(requested);', 'return Status::Ok;')),
                   ('if (state && state->stop_requested) { return false; }', ''),
                   ('if (result == Status::Ok) { state->running = issuing; }', ''),
                   (stop_commit, stop_commit.replace('if (result == Status::Ok)', 'if (true)')),
                   ('return !keep_changes && shutdown();', 'return shutdown();'),
                   (shutdown, shutdown.replace('state->dispatching || has_unsaved()', 'state->dispatching')),
                   (shutdown, shutdown.replace('stop(state->running) != Status::Ok || has_unsaved()',
                                               'stop(state->running) == Status::Ok')),
                   (shutdown, shutdown.replace('if (state->dispatching', 'state.reset(); if (state->dispatching')))

    def test_guarded_public_entry_passes_actual_address_and_serial_before_handoff(self):
        def verify_header(source):
            self.assertTrue(compact('''
                #ifdef EGP_SELECTED_DESKTOP
                [[nodiscard]] static egp::bridge::Status begin_selected(egp::bridge::PlayOwner &commands,
                        const egp::bridge::EditorLaunchInput &input) noexcept;
                [[nodiscard]] static bool desktop_iteration(egp::bridge::Status &status);
                [[nodiscard]] static bool end_selected_for(egp::bridge::PlayOwner &commands, uint64_t id) noexcept;
                static void end_selected() noexcept;
                #endif
            ''') in source, 'checked end declaration must stay inside desktop opt-in')

        def verify_entry(source):
            self.exact(source, 'Status end_project_selection(', '''
                if (!Thread::is_main_thread() || Main::is_iterating() || opened) { return Status::Refused; }
                if (!active) { return Status::Closed; }
                auto *commands = active->commands();
                if (!commands) { return Status::Refused; }
                const auto id = commands->selected_id();
                if (!Main::end_selected_for(*commands, id)) { return Status::Refused; }
                opened = std::move(active);
                return Status::Ok;
            ''')
            self.exact(source, 'Status close_selected_project(', '''
                std::unique_ptr<GuardedProject> retired;
                const auto result = end_project_selection(active, retired);
                if (result != Status::Ok) { return result; }
                retired->close(); return Status::Ok;
            ''')

        self.check(self.header, verify_header,
                   ('[[nodiscard]] static bool end_selected_for(egp::bridge::PlayOwner &commands, uint64_t id) noexcept;', ''),
                   ('[[nodiscard]] static bool desktop_iteration(egp::bridge::Status &status); [[nodiscard]] static bool end_selected_for',
                    '[[nodiscard]] static bool desktop_iteration(egp::bridge::Status &status); #endif [[nodiscard]] static bool end_selected_for'))
        self.check(self.entry, verify_entry,
                   ('const auto id = commands->selected_id();', 'const auto id = 1;'),
                   ('!Main::end_selected_for(*commands, id)', 'id && !Main::end_selected_for(*commands, id)'),
                   ('if (!Main::end_selected_for(*commands, id)) { return Status::Refused; }',
                    'if (id) { Main::end_selected(); }'),
                   ('!Main::end_selected_for(*commands, id)', '!Main::end_selected_for(*commands, id + 1)'),
                   ('if (!Main::end_selected_for(*commands, id)) { return Status::Refused; } opened = std::move(active);',
                    'opened = std::move(active); if (!Main::end_selected_for(*commands, id)) { return Status::Refused; }'),
                   ('if (result != Status::Ok) { return result; } retired->close();', 'retired->close();'))


if __name__ == '__main__':
    unittest.main()
