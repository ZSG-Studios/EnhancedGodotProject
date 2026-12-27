"""Portable source controls for the typed authored character histories."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


SOURCE = Path(__file__).resolve().parents[1] / "native_world/character_authored_source.h"


class CharacterAuthoredSourceTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(SOURCE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_three_independent_histories_use_the_actual_roundtrip(self):
        def verify(source):
            self.assertEqual(body(source, "std::unique_ptr<History> reopen("), compact("""
                if (!draft) { return {}; }
                const History authored(std::move(*draft));
                const auto saved = authored.save_authoring();
                return saved ? History::reopen_authoring(*saved) : nullptr;
            """))
            make = body(source, "std::optional<AuthoredSource> make()")
            self.assertEqual(make.count("reopen(Draft::rehydrate("), 3)
            require_order(make,
                          "const Instance host{ 9 }, away{ 19 };",
                          "const Pin first{ Doc{ 1 }, 1 }, second{ Doc{ 1 }, 2 }, next{ Doc{ 2 }, 1 };",
                          "auto before = reopen(Draft::rehydrate(std::move(initial), { { p, 10 }, { a, 20 }, { peer, 30 } }, {}, 30));",
                          "auto after = reopen(Draft::rehydrate(std::move(settled), { { p, 10 }, { peer, 30 }, { b, 40 } }, {}, 40, 2));",
                          "auto target = reopen(Draft::rehydrate(std::move(destination), { { root, 110 }, { actor, 140 }, { other, 130 } }, {}, 140));",
                          """
                if (!before || !after || !target) { return {}; }
                const auto &old = before->current();
                const auto &from = after->current();
                const auto &to = target->current();
            """,
                          "return AuthoredSource{ std::move(before), std::move(after), std::move(target), *prior, *selected, *arrival, std::move(selection) };")

        self.check(verify,
                   ("authored.save_authoring()", "nullptr"),
                   ("History::reopen_authoring(*saved)", "std::make_unique<History>(std::move(*draft))"),
                   ("std::move(initial), { { p, 10 }, { a, 20 }, { peer, 30 } }",
                    "std::move(initial), { { p, 10 }, { a, 20 }, { a, 20 }, { peer, 30 } }"),
                   ("!before || !after || !target", "!before || !after"),
                   ("const auto &from = after->current();", "const auto &from = before->current();"),
                   ("std::move(before), std::move(after), std::move(target)",
                    "std::move(before), std::move(after), std::move(before)"))

    def test_settled_source_preserves_player_and_peer_but_uses_fresh_actor(self):
        def verify(source):
            require_order(body(source, "std::optional<AuthoredSource> make()"), """
                const Key p{ host, {}, Object{ 1 } }, a{ host, {}, Object{ 2 } };
                const Key peer{ host, {}, Object{ 3 } }, b{ host, {}, Object{ 4 } };
            """, """
                Scene initial{ first, host, { { first, {
                    { p.object, {}, { 2, 0, 0 }, "Player" },
                    { a.object, p.object, { 0, 3, 0 }, "Character" },
                    { peer.object, p.object, { 0, 0, 7 }, "Peer" },
                }, {} } } };
            """, """
                Scene settled{ second, host, { { second, {
                    { p.object, {}, { 2, 0, 0 }, "Player" },
                    { peer.object, p.object, { 0, 0, 7 }, "Peer" },
                    { b.object, p.object, { 0, 3, 0 }, "Character" },
                }, {} } } };
                settled.roles = SceneRoles{
                    { { p, "player_root", SceneNodeRole::scene_root, {} },
                      { b, "new_actor", SceneNodeRole::behavior_player, SceneTreeId{ "departure" } } },
                    { { SceneTreeId{ "departure" }, SceneSequenceId{ "leave" }, {}, {} } },
                    { { SceneSequenceId{ "leave" }, {}, {} } },
                };
            """, """
                if (old.high_water() != 30 || from.high_water() != 40 || to.high_water() != 140 ||
                    old.id(p) != 10 || old.id(peer) != 30 || old.id(b) || from.id(a) || from.member(20) ||
                    from.revision() != 2 || !old.activation_snapshot() || !from.activation_snapshot() || !to.activation_snapshot()) {
                    return {};
                }
                const auto prior = capture_authoring_reference(old, a);
                const auto player = capture_authoring_reference(from, p);
                const auto current = capture_authoring_reference(from, b);
                const auto survivor = capture_authoring_reference(from, peer);
            """,
                          "!prior || prior->id != 20 || !player || player->id != 10 || !current || current->id != 40",
                          "current->id <= old.high_water() || !survivor || survivor->id != 30")

        self.check(verify,
                   ("b{ host, {}, Object{ 4 } }", "b{ host, {}, Object{ 2 } }"),
                   ("{ b.object, p.object, { 0, 3, 0 }, \"Character\" }",
                    "{ a.object, p.object, { 0, 3, 0 }, \"Character\" }"),
                   ("{ b, \"new_actor\", SceneNodeRole::behavior_player", "{ a, \"new_actor\", SceneNodeRole::behavior_player"),
                   ("from.id(a) || ", ""),
                   ("from.member(20) || ", ""),
                   ("!from.activation_snapshot() || ", ""),
                   ("capture_authoring_reference(from, b)", "capture_authoring_reference(old, a)"),
                   ("capture_authoring_reference(from, peer)", "capture_authoring_reference(from, p)"),
                   ("current->id <= old.high_water() || ", ""))

    def test_reversed_destination_selects_by_key_and_preserves_opaque_classification(self):
        def verify(source):
            require_order(body(source, "std::optional<AuthoredSource> make()"), """
                Scene destination{ next, away, { { next, {
                    { root.object, {}, { 12, 0, 0 }, "Player" },
                    { actor.object, root.object, { 0, 5, 0 }, "Character" },
                    { other.object, root.object, { 0, 0, 9 }, "Peer" },
                }, {} } } };
                destination.roles = SceneRoles{
                    { { root, "destination_root", SceneNodeRole::scene_root, {} },
                      { actor, "arrival_actor", SceneNodeRole::behavior_player, SceneTreeId{ "arrival" } } },
                    { { SceneTreeId{ "arrival" }, SceneSequenceId{ "enter" }, {}, {} } },
                    { { SceneSequenceId{ "enter" }, {}, {} } },
                };
            """, """
                const auto landing = capture_authoring_reference(to, root);
                const auto arrived = capture_authoring_reference(to, actor);
                const auto companion = capture_authoring_reference(to, other);
            """, "!landing || landing->id != 110 || !arrived || arrived->id != 140 || !companion || companion->id != 130", """
                const auto select = [](const Draft &draft, const AuthoringReference &ref) -> std::optional<SceneNodeBinding> {
                    if (const auto &roles = draft.scene().roles) {
                        for (const auto &node : roles->nodes) {
                            if (node.role == SceneNodeRole::behavior_player && node.behavior_tree &&
                                !(node.key < ref.key) && !(ref.key < node.key)) { return node; }
                        }
                    }
                    return {};
                };
                const auto selected = select(from, *current);
                const auto arrival = select(to, *arrived);
                if (!selected || !arrival) { return {}; }
                PersistentSelection selection{ { *player, *landing }, { { *current, *arrived }, { *survivor, *companion } }, { 43 } };
            """)

        self.check(verify,
                   ('''{ actor.object, root.object, { 0, 5, 0 }, "Character" },
                       { other.object, root.object, { 0, 0, 9 }, "Peer" },''',
                    '''{ other.object, root.object, { 0, 0, 9 }, "Peer" },
                       { actor.object, root.object, { 0, 5, 0 }, "Character" },'''),
                   ('{ actor, "arrival_actor", SceneNodeRole::behavior_player', '{ other, "arrival_actor", SceneNodeRole::behavior_player'),
                   ("node.behavior_tree && ", ""),
                   ("&& !(ref.key < node.key)", ""),
                   ("select(to, *arrived)", "select(to, *companion)"),
                   ("select(from, *current)", "select(from, *prior)"),
                   ("!selected || !arrival", "!selected"),
                   ("{ { *current, *arrived }, { *survivor, *companion } }", "{ { *current, *arrived }, { *current, *arrived } }"),
                   ("{ { *current, *arrived }, { *survivor, *companion } }", "{ { *prior, *arrived }, { *survivor, *companion } }"),
                   ("{ *survivor, *companion } }, { 43 }", "{ *survivor, *companion } }, { 41, 43 }"))


if __name__ == "__main__":
    unittest.main()
