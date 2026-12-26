"""Portable source controls for CellMoveSave. No native execution or model publisher."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class CellMoveOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner = compact((WORLD / "cell_move_owner.h").read_text(encoding="utf-8"))
        cls.api = compact((WORLD / "cell_move.h").read_text(encoding="utf-8"))

    def control(self, verify, *edits):
        verify(self.owner)
        for old, new in edits:
            with self.subTest(before=old, after=new):
                needle = compact(old)
                self.assertEqual(self.owner.count(needle), 1)
                changed = self.owner.replace(needle, compact(new), 1)
                self.assertNotEqual(self.owner, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_slot_owns_selection_independently_of_transient_publisher(self):
        require_order(self.api, "using Image = std::shared_ptr<const Generation>;",
                      "Image published() const { return active; }")

        def verify(source):
            require_order(source, "using Image = CellMovePublication::Image;",
                          "CellMoveSave(const CellMoveSave &) = delete;",
                          "CellMoveSave &operator=(const CellMoveSave &) = delete;",
                          "auto publisher = CellMovePublication::create(registry, clock, identity, generation, tail, draft, checkpoint, policy);",
                          "if (!publisher) { return nullptr; }",
                          "Image selected_image() const noexcept { return selected; }",
                          "const World *world() const { return live ? &live->world() : nullptr; }",
                          "const CellLifecycle *cells() const { return live ? &live->cells() : nullptr; }",
                          "private:", "const CellSaveIdentity scope;", "Image selected;",
                          "const std::weak_ptr<Image::element_type> original;",
                          "std::unique_ptr<CellMovePublication> live;",
                          "selected(publisher->published()), original(selected), live(std::move(publisher))")
            self.assertEqual(body(source, "bool detach("), compact("""
                if (writer != scope || !live) { return false; }
                live.reset();
                return true;
            """))

        self.control(verify, ("Image selected;", "Image &selected;"),
                     ("original(selected)", "original()"),
                     ("return selected;", "return live->published();"),
                     ("const World *world()", "World *world()"),
                     ("writer != scope || !live", "!live"),
                     ("live.reset();", "selected.reset(); live.reset();"))

    def test_latest_requires_nonnull_address_and_control_block_and_detached_scope(self):
        def verify(source):
            self.assertEqual(body(source, "static bool same_image("), compact(
                "return a && a == b && !a.owner_before(b) && !b.owner_before(a);"))
            self.assertEqual(body(source, "bool recover_latest("), compact("""
                if (live || writer != scope || !same_image(selected, supplied)) { return false; }
                auto replacement = CellMovePublication::recover(registry, clock, scope, selected, policy);
                if (!replacement) { return false; }
                live = std::move(replacement);
                return true;
            """))

        # Aliased shared_ptr values can agree on only the pointer or only the owner.
        self.control(verify, ("a && a == b", "a == b"),
                     ("a && a == b", "a"),
                     ("!a.owner_before(b) && !b.owner_before(a)", "true"),
                     ("!a.owner_before(b)", "true"), ("!b.owner_before(a)", "true"),
                     ("live || writer != scope || !same_image", "writer != scope || !same_image"),
                     ("writer != scope || !same_image", "writer.term < scope.term || !same_image"),
                     ("!same_image(selected, supplied)", "!supplied"),
                     ("!same_image(selected, supplied)", "!same_image(supplied, supplied)"),
                     ("clock, scope, selected, policy", "clock, scope, supplied, policy"),
                     ("if (!replacement) { return false; }", "if (!replacement) { selected.reset(); return false; }"))

    def test_only_successful_current_publication_advances_selection(self):
        def verify(source):
            self.assertEqual(body(source, "bool current() const"), compact(
                "return live && same_image(selected, live->published());"))
            self.assertEqual(body(source, "CellMoveReceipt> receipt("), compact("""
                if (writer != scope || request.identity != scope || !current()) { return {}; }
                return live->receipt(request);
            """))
            self.assertEqual(body(source, "CellMoveTicket> prepare("), compact("""
                if (request.identity != scope || !current()) { return {}; }
                return live->prepare(request, destination_ready);
            """))
            self.assertEqual(body(source, "bool cancel("), compact(
                "return writer == scope && current() && live->cancel(ticket);"))
            self.assertEqual(body(source, "CellMoveReceipt> publish("), compact("""
                if (!current()) { return {}; }
                auto result = live->publish(ticket, writer, destination_ready);
                if (result) { selected = live->published(); }
                return result;
            """))
            self.assertEqual(source.count("selected="), 1)

        self.control(verify, ("same_image(selected, live->published())", "true"),
                     ("writer != scope || request.identity != scope || !current()", "!current()"),
                     ("live->prepare(request, destination_ready)", "live->prepare(request, true)"),
                     ("writer == scope && current()", "current()"),
                     ("live->publish(ticket, writer, destination_ready)", "live->publish(ticket, scope, true)"),
                     ("if (result) { selected = live->published(); }", ""),
                     ("if (result) { selected = live->published(); }", "selected = live->published();"),
                     ("selected = live->published();", "selected = original.lock();"))

    def test_history_is_a_copy_and_cannot_promote_parent(self):
        def verify(source):
            self.assertEqual(body(source, "struct HistoricalView"), compact("""
                Snapshot records;
                std::map<StableId, documents::Member> membership;
                std::optional<CellMoveReceipt> receipt;
            """))
            self.assertEqual(body(source, "HistoricalView> inspect_parent("), compact("""
                if (live || writer != scope || request.identity != scope) { return {}; }
                auto parent = original.lock();
                if (!parent || same_image(parent, selected)) { return {}; }
                auto historical = CellMovePublication::recover(registry, clock, scope, std::move(parent), policy);
                if (!historical) { return {}; }
                HistoricalView view{ historical->world().snapshot(), {}, historical->receipt(request) };
                for (const auto &record : view.records) {
                    const auto member = historical->cells().member(record.id);
                    if (!member || !view.membership.emplace(record.id, *member).second) { return {}; }
                }
                return view;
            """))

        self.control(verify, ("Snapshot records;", "CellMovePublication *publisher; Snapshot records;"),
                     ("live || writer != scope || request.identity != scope", "writer != scope"),
                     ("auto parent = original.lock();", "auto parent = selected;"),
                     ("!parent || same_image(parent, selected)", "!parent"),
                     ("std::move(parent), policy", "selected, policy"),
                     ("return view;", "selected = historical->published(); return view;"),
                     ("return view;", "live = std::move(historical); return view;"))


if __name__ == "__main__":
    unittest.main()
