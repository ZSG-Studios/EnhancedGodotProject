"""Portable controls for Main's checked and deferred selected-owner handback."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ENGINE = Path(__file__).resolve().parents[3] / 'egp-engine'
MAIN = ENGINE / 'main'
ENTRY = ENGINE / 'core/egp_world/bridge/provider/project_entry.cpp'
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
        def verify(source):
            self.assertIn(compact(IDENTITY + DEFER + HAND_BACK), body(source, SIGNATURE))
            self.exact(source, 'void Main::end_selected()', '''
                if (selected_busy) { selected_end_pending = true; return; }
                selected_end_pending = false;
                auto *commands = selected_commands; const auto id = selected_run;
                selected_commands = nullptr; selected_run = 0;
                if (commands && commands->selected_id() == id) { (void)commands->stop_selected(id); }
            ''')
            require_order(body(source, 'bool Main::desktop_iteration('),
                          'const bool exit = iteration_impl(&pass); selected_busy = false;',
                          'if (leave || selected_end_pending) { end_selected(); } return leave;')
            require_order(body(source, 'bool Main::iteration()'),
                          'const bool nested = selected_busy; selected_busy = true; const bool exit = iteration_impl(nullptr);',
                          'selected_busy = nested; if (!nested && selected_end_pending) { end_selected(); }')

        self.check(self.main, verify,
                   ('if (selected_busy) { selected_end_pending = true; return; }', 'if (selected_busy) { return; }'),
                   (DEFER, 'if (selected_busy) { selected_commands = nullptr; end_selected(); return false; }'),
                   ('if (leave || selected_end_pending)', 'if (leave)'),
                   ('if (!nested && selected_end_pending)', 'if (selected_end_pending)'),
                   ('commands && commands->selected_id() == id', 'commands'))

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
