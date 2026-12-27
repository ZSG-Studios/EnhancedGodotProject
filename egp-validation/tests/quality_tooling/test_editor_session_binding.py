"""Source-only checks for the EditorSession side of C++23 Play ownership.

Run from the integration root with the guarded sources at their ordinary paths.
"""

from pathlib import Path
import re
import unittest


from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
WORLD = ROOT / "egp-engine/core/egp_world"
CALLER = WORLD / "bridge/caller"
PROVIDER = WORLD / "bridge/provider"
PROOF = ROOT / "egp-validation/world-play-guard-proof"


class EditorBindingSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = (WORLD / "editor_session.h").read_text(encoding="utf-8")
        cls.editor = (WORLD / "editor_session.cpp").read_text(encoding="utf-8")
        cls.owner = (PROVIDER / "editor_play_owner.h").read_text(encoding="utf-8")
        cls.commands = (CALLER / "play_owner.h").read_text(encoding="utf-8")
        cls.setup = (PROOF / "provider/setup.cpp").read_text(encoding="utf-8")

    def mutations(self, verify, text, *substitutions):
        source = compact(text)
        verify(source)
        for before, after in substitutions:
            with self.subTest(before=before, after=after):
                before, after = compact(before), compact(after)
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_public_start_checks_binding_before_any_play_side_effect(self):
        def verify(source):
            self.assertEqual(body(source, "bool EditorSession::start_play()"),
                             "return!play_bound&&start_play_impl();")
            self.assertEqual(body(source, "bool EditorSession::start_play_impl()"), compact("""
                if (playing()) { return false; }
                drag.reset();
                if (!play.start(author)) { return false; }
                displayed.reset();
                projection.reset();
                return true;
            """))

        self.mutations(
            verify, self.editor,
            ("return !play_bound && start_play_impl();", "return start_play_impl();"),
            ("return !play_bound && start_play_impl();", "return start_play_impl() && !play_bound;"),
            ("return !play_bound && start_play_impl();", "drag.reset(); return !play_bound && start_play_impl();"),
        )

    def test_public_stop_checks_binding_before_exact_epoch_cancel(self):
        def verify(source):
            self.assertEqual(body(source, "bool EditorSession::stop_play(std::uint64_t epoch)"),
                             "return!play_bound&&stop_play_impl(epoch);")
            self.assertEqual(body(source, "bool EditorSession::stop_play_impl(std::uint64_t epoch)"), compact("""
                if (!play.cancel(epoch)) { return false; }
                const auto selected = tree.selection();
                if (selected && !tree.select(author.revision(), selected->root.row.id, scope)) {
                    tree.clear();
                }
                return true;
            """))

        self.mutations(
            verify, self.editor,
            ("return !play_bound && stop_play_impl(epoch);", "return stop_play_impl(epoch);"),
            ("return !play_bound && stop_play_impl(epoch);", "return stop_play_impl(epoch) && !play_bound;"),
            ("if (!play.cancel(epoch))", "if (!play.cancel(runtime().epoch()))"),
            ("if (!play.cancel(epoch)) { return false; }", "play.cancel(epoch);"),
        )

    def test_only_the_friend_owner_can_reach_the_private_editor_bodies(self):
        def verify(source):
            private, public = body(source, "class EditorSession").split("public:", 1)
            require_order(private, "friend class egp::bridge::EditorPlayOwner;",
                          "bool play_bound = false;", "bool start_play_impl();", "bool stop_play_impl(std::uint64_t epoch);")
            self.assertEqual(re.findall(r"friendclass[^;]+;", private), ["friendclassegp::bridge::EditorPlayOwner;"])
            self.assertNotRegex(public, r"(?:play_bound|start_play_impl|stop_play_impl)")
            require_order(public, "bool start_play();", "bool stop_play(std::uint64_t epoch);")

        self.mutations(
            verify, self.header,
            ("friend class egp::bridge::EditorPlayOwner;", ""),
            ("bool play_bound = false;", "bool play_bound = true;"),
            ("bool start_play_impl();", "public: bool start_play_impl();"),
            ("bool stop_play_impl(std::uint64_t epoch);", "public: bool stop_play_impl(std::uint64_t epoch);"),
            ("friend class egp::bridge::EditorPlayOwner;",
             "friend class egp::bridge::EditorPlayOwner; friend class PlaySession;"),
        )

    def test_binding_is_unique_and_committed_only_after_construction(self):
        def verify(source):
            owner = body(source, "class EditorPlayOwner final")
            self.assertIn(compact("explicit EditorPlayOwner(documents::EditorSession &editor) noexcept : port(editor), owner(port) { "
                                  "editor.play_bound = true; }"), owner.split("public:", 1)[0])
            self.assertEqual(body(owner, "static std::unique_ptr<EditorPlayOwner> acquire("), compact("""
                if (editor.play_bound || editor.playing()) { return {}; }
                return std::unique_ptr<EditorPlayOwner>(new (std::nothrow) EditorPlayOwner(editor));
            """))
            for declaration in (
                "EditorPlayOwner(const EditorPlayOwner &) = delete;",
                "EditorPlayOwner &operator=(const EditorPlayOwner &) = delete;",
                "EditorPlayOwner(EditorPlayOwner &&) = delete;",
                "EditorPlayOwner &operator=(EditorPlayOwner &&) = delete;",
            ):
                self.assertIn(compact(declaration), owner)
            self.assertEqual(re.findall(r"\beditor\.play_bound(?==)", owner), ["editor.play_bound"])
            self.assertEqual(compact(self.editor).count("play_bound"), 2)

        self.mutations(
            verify, self.owner,
            ("editor.play_bound || editor.playing()", "editor.playing()"),
            ("editor.play_bound || editor.playing()", "editor.play_bound"),
            ("new (std::nothrow) EditorPlayOwner(editor)", "new EditorPlayOwner(editor)"),
            ("editor.play_bound = true;", "editor.play_bound = false;"),
            ("explicit EditorPlayOwner(documents::EditorSession &editor)", "public: explicit EditorPlayOwner(documents::EditorSession &editor)"),
            ("EditorPlayOwner(EditorPlayOwner &&) = delete;", "EditorPlayOwner(EditorPlayOwner &&) = default;"),
            ("EditorPlayOwner &operator=(const EditorPlayOwner &) = delete;",
             "EditorPlayOwner &operator=(const EditorPlayOwner &) = default;"),
        )

    def test_teardown_keeps_port_alive_and_routes_the_matching_epoch(self):
        def verify(source):
            owner = body(source, "class EditorPlayOwner final")
            port = body(owner, "struct Port final : PlayOwner::Editor")
            require_order(owner, "Port port;", "PlayOwner owner;",
                          "explicit EditorPlayOwner(documents::EditorSession &editor) noexcept : port(editor), owner(port)")
            self.assertEqual(body(port, "std::uint64_t epoch() const noexcept override"),
                             "returneditor.runtime().epoch();")
            self.assertEqual(body(port, "Status start() noexcept override"),
                             compact("return invoke([&] { return editor.start_play_impl(); });"))
            self.assertEqual(body(port, "Status stop(std::uint64_t value) noexcept override"),
                             compact("return invoke([&] { return editor.stop_play_impl(value); });"))
            self.assertNotRegex(owner, r"\bplay_bound=false|\b~EditorPlayOwner\(")

        self.mutations(
            verify, self.owner,
            ("Port port;\n\tPlayOwner owner; // Destroy first, while the editor port is still alive.",
             "PlayOwner owner;\n\tPort port;"),
            ("editor.start_play_impl()", "editor.start_play()"),
            ("editor.stop_play_impl(value)", "editor.stop_play(value)"),
            ("editor.stop_play_impl(value)", "editor.stop_play_impl(epoch())"),
            ("public:\n\t// Single editor barrier.", "~EditorPlayOwner() { editor.play_bound = false; }\npublic:"),
        )


    def test_destructor_releases_loop_and_stops_the_ports_current_epoch(self):
        def verify(source):
            self.assertEqual(body(source, "~PlayOwner() noexcept"), "shutdown();")
            self.assertEqual(body(source, "void shutdown() noexcept"), compact("""
                if (!closed) {
                    closed = true;
                    if (!busy) { release(); }
                }
            """))
            self.assertEqual(body(source, "void release() noexcept"), compact("""
                loop.reset();
                if (const auto epoch = editor.epoch()) { (void)editor.stop(epoch); }
            """))

        self.mutations(
            verify, self.commands,
            ("~PlayOwner() noexcept { shutdown(); }", "~PlayOwner() noexcept {}"),
            ("loop.reset();\n\t\tif (const auto epoch = editor.epoch()) {\n\t\t\t(void)editor.stop(epoch);\n\t\t}",
             "if (const auto epoch = editor.epoch()) { (void)editor.stop(epoch); } loop.reset();"),
            ("(void)editor.stop(epoch);", "(void)editor.stop(0);"),
            ("if (!busy) { release(); }", "release();"),
        )

    def test_minimal_proof_exercises_both_retained_aliases_and_distinct_owners(self):
        def verify(source):
            run = body(source, "static bool run(Copy &old, Copy &fresh)")
            require_order(run,
                          "auto owner = EditorPlayOwner::acquire(*editor);",
                          "auto foreign = EditorPlayOwner::acquire(*peer);",
                          "if (!owner || !foreign || EditorPlayOwner::acquire(*editor) || editor->start_play()) { return false; }",
                          "auto &p = owner->commands();", "auto &q = foreign->commands();",
                          "p.start_play() != Status::Ok)",
                          "const auto epoch = p.play_epoch();",
                          "if (!local(*editor, epoch) || editor->stop_play(epoch) || current() != Status::Refused || p.selected_id() || "
                          "!local(*editor, epoch) || !history.unchanged() || p.stop_play(epoch) != Status::Ok ||")

        self.mutations(
            verify, self.setup,
            ("auto foreign = EditorPlayOwner::acquire(*peer);", "auto foreign = EditorPlayOwner::acquire(*editor);"),
            (" || EditorPlayOwner::acquire(*editor)", ""),
            (" || editor->start_play()", ""),
            (" || editor->stop_play(epoch)", ""),
            ("p.stop_play(epoch) != Status::Ok", "editor->stop_play(epoch)"),
        )


if __name__ == "__main__":
    unittest.main()
