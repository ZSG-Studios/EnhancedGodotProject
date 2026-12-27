"""Portable source controls for CharacterOrigin startup and paired reopen."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class CharacterTripOriginTests(unittest.TestCase):
    def check(self, filename, verify, *mutations):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=filename, before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_origin_owns_lineage_and_values_without_borrowing_the_donor(self):
        def verify_header(source):
            private = body(source, "class CharacterOrigin").split("private:", 1)[1]
            self.assertEqual(private, compact("""
                friend class CharacterTrip;
                CharacterOrigin(const CharacterOrigin &) = default;
                CharacterOrigin &operator=(const CharacterOrigin &) = delete;
                CharacterOrigin(std::shared_ptr<const documents::History> original,
                    const documents::AuthoringReference &root, const documents::AuthoringReference &actor);
                std::shared_ptr<const documents::History> original;
                documents::AuthoringReference root;
                documents::AuthoringReference actor;
                Handle launched;
                Handle reopened;
            """))

        self.check("character_publication.h", verify_header,
                   ("std::shared_ptr<const documents::History> original;", "const documents::History &original;"),
                   ("documents::AuthoringReference actor;", "const documents::AuthoringReference &actor;"),
                   ("Handle launched;", "const Standalone *launched;"),
                   ("CharacterOrigin(const CharacterOrigin &) = default;",
                    "public: CharacterOrigin(const CharacterOrigin &) = default; private:"))

        def verify_constructor(source):
            require_order(source, """
                CharacterOrigin::CharacterOrigin(std::shared_ptr<const documents::History> before,
                    const documents::AuthoringReference &player,const documents::AuthoringReference &prior) :
                    original(std::move(before)), root(player), actor(prior) {}
            """)

        self.check("character_publication.cpp", verify_constructor,
                   ("root(player), actor(prior)", "root(player), actor(player)"))

    def test_start_recaptures_references_and_reopens_history_before_launch(self):
        def verify(source):
            self.assertEqual(body(source, "bool matches("), compact("""
                const auto live = capture_authoring_reference(draft,ref.key);
                return live && live->level == ref.level && live->id == ref.id &&
                    live->cell == ref.cell && ref.cell != Cell{};
            """))
            self.assertEqual(body(source, "bool one_placement("), compact("""
                for (const auto &row : rows) {
                    const auto member = draft.member(row.id);
                    if (!member || member->owner != root.key.scene || member->cell != root.cell ||
                        member->placed_root != root.id || (row.id == root.id) != (row.parent == 0)) {
                        return false;
                    }
                }
                return !rows.empty();
            """))
            self.assertEqual(body(source, "CharacterOrigin::start("), compact("""
                const auto &draft = before.current();
                const auto rows = draft.activation_snapshot();
                if (!rows || !matches(draft,root) || !matches(draft,actor) || root.id == actor.id ||
                    !one_placement(draft,root,*rows) || config.tags || !config.systems.empty()) { return nullptr; }
                const auto snapshot = before.save_authoring();
                if (!snapshot) { return nullptr; }
                auto retained = documents::History::reopen_authoring(*snapshot,before.retained_field_limit());
                if (!retained) { return nullptr; }
                auto origin = std::unique_ptr<CharacterOrigin>(new CharacterOrigin(std::move(retained),root,actor));
                if (!source.start(draft,root.key,std::move(config))) { return nullptr; }
                origin->launched = source.world()->find(root.id);
                return origin;
            """))

        self.check("character_publication.cpp", verify,
                   ("capture_authoring_reference(draft,ref.key)", "capture_authoring_reference(draft,{})"),
                   ("live->level == ref.level &&", ""),
                   ("live->id == ref.id &&", ""),
                   ("live->cell == ref.cell && ref.cell != Cell{}", "true"),
                   ("!matches(draft,actor) ||", ""),
                   ("member->placed_root != root.id ||", ""),
                   ("!one_placement(draft,root,*rows) ||", ""),
                   ("|| config.tags || !config.systems.empty()", ""),
                   ("*snapshot,before.retained_field_limit()", "*snapshot,0"),
                   ("if (!retained) { return nullptr; }", ""),
                   ("origin->launched = source.world()->find(root.id);", ""))

    def test_reopen_consumes_origin_only_after_the_exact_donor_pair_restores(self):
        def verify(source):
            self.assertEqual(body(source, "CharacterOrigin::reopen("), compact("""
                if (reopened.epoch || !source.world() || source.world()->find(root.id) != launched) { return nullptr; }
                auto timed = timers.capture(source);
                if (!timed || original->current().activation_snapshot() != timed->world().records) { return nullptr; }
                auto owner = CharacterReceiver::restore(
                    types,{record,root.id,actor.id,std::move(*timed)},schema,expected,workers);
                if (owner) { reopened = owner->find(root.id); }
                return owner;
            """))

        self.check("character_publication.cpp", verify,
                   ("if (reopened.epoch || !source.world()", "if (!source.world()"),
                   ("!source.world() ||", ""),
                   ("source.world()->find(root.id) != launched", "source.world()->find(root.id).slot != launched.slot"),
                   ("timers.capture(source)", "std::nullopt"),
                   ("original->current().activation_snapshot() != timed->world().records", "false"),
                   ("{record,root.id,actor.id,std::move(*timed)}", "{record,root.id,root.id,std::move(*timed)}"),
                   ("if (owner) { reopened = owner->find(root.id); }", "reopened = launched;"),
                   ("reopened = owner->find(root.id);", "reopened = launched;"))

    def test_donor_handle_and_timer_capture_use_exact_provider_identity(self):
        def verify_handle(source):
            self.assertEqual(body(source, "bool operator==(Handle other) const"), compact("""
                return epoch == other.epoch && slot == other.slot && generation == other.generation;
            """))

        self.check("world.h", verify_handle,
                   ("epoch == other.epoch &&", ""),
                   ("&& generation == other.generation", ""))

        def verify_capture(source):
            self.assertEqual(body(source, "bool can_capture("), compact("""
                return slot == owner && world == scene && clock == timer && at_barrier() &&
                    clean(*clock) && due->empty();
            """))
            require_order(body(source, "RuntimeTimers::capture(const Standalone &session)"), """
                const auto state = view.lock();
                const auto &runtime = session.runtime;
                if (!state || !state->can_capture(runtime.completion.get(),runtime.world(),runtime.clock())) {
                    return std::nullopt;
                }
            """, """
                if (!world || !timers || world->tick != timers->tick) { return std::nullopt; }
                return TimerCheckpoint(std::move(*world),std::move(*timers),state->changes);
            """)

        self.check("runtime_timers.cpp", verify_capture,
                   ("slot == owner && world == scene && clock == timer", "world == scene"),
                   ("&& due->empty();", ";"),
                   ("!state || !state->can_capture(runtime.completion.get(),runtime.world(),runtime.clock())", "!state"),
                   ("""auto world = capture_runtime_checkpoint(runtime); auto timers = state->queue->capture();
                       if (!world || !timers || world->tick != timers->tick)""",
                    """auto world = capture_runtime_checkpoint(runtime); auto timers = state->queue->capture();
                       if (!world || !timers)"""))


if __name__ == "__main__":
    unittest.main()
