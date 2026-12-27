"""Portable source controls for the character donor's real capture and reopen path."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


DONOR = Path(__file__).resolve().parents[1] / "native_world/character_authored_donor.h"


class CharacterAuthoredDonorTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(DONOR.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_authored_lineage_and_owner_destruction_order(self):
        def verify(source):
            self.assertIn(compact("""
                struct Donor {
                    character_authored_source::AuthoredSource authored;
                    Startup startup;
                    std::uint64_t source_revision;
                    TypeRegistry types;
                    std::unique_ptr<CharacterOrigin> origin;
                    std::optional<f::Donor> initial;
                    std::optional<CharacterCheckpoint> settled;
                    std::unique_ptr<CharacterReceiver> applied;

                    Donor(character_authored_source::AuthoredSource input, Startup retained) :
                        authored(std::move(input)), startup(std::move(retained)), source_revision(authored.after->revision()) {}
                };
            """), source)
            require_order(body(source, "std::unique_ptr<Donor> make("), """
                auto input = character_authored_source::make();
                if (!input || input->selection.members.size() != 2) { return {}; }
                const auto &draft = input->before->current();
                const auto root = capture_authoring_reference(draft, input->selection.root.source.key);
                const auto actor = capture_authoring_reference(draft, input->prior_actor.key);
                const auto peer = capture_authoring_reference(draft, input->selection.members[1].source.key);
                const auto fresh = input->after->current().id(input->selected.key);
                if (!root || !actor || !peer || root->id != f::player || actor->id != f::original || peer->id != f::peer ||
                    !fresh || *fresh != f::replacement || *fresh <= draft.high_water() || draft.id(input->selected.key) ||
                    input->selection.members.front().source.id != *fresh) { return {}; }
                Startup startup{ draft, *root, *actor, *peer, draft.high_water() };
                auto donor = std::make_unique<Donor>(std::move(*input), std::move(startup));
            """, "if (!launch(*donor, workers) || !donor->initial) { return {}; }")
            self.assertEqual(body(source, "bool run_character_authored_donor_cases()"), compact("""
                namespace cases = egp::native_world_test::character_authored_donor;
                const bool serial = static_cast<bool>(cases::make(1));
                const bool parallel = static_cast<bool>(cases::make(2));
                return serial && parallel;
            """))

        self.check(verify,
                   ("input->before->current()", "input->after->current()"),
                   ("input->prior_actor.key", "input->selected.key"),
                   ("const auto fresh = input->after->current().id(input->selected.key);",
                    "const auto fresh = std::optional<StableId>{ f::replacement };"),
                   ("*fresh <= draft.high_water() || draft.id(input->selected.key) || ", ""),
                   ("source_revision(authored.after->revision())", "source_revision(authored.after->current().revision())"),
                   ("TypeRegistry types; std::unique_ptr<CharacterOrigin> origin;",
                    "std::unique_ptr<CharacterOrigin> origin; TypeRegistry types;"),
                   ("std::optional<CharacterCheckpoint> settled; std::unique_ptr<CharacterReceiver> applied;",
                    "std::unique_ptr<CharacterReceiver> applied; std::optional<CharacterCheckpoint> settled;"),
                   ("return serial && parallel;", "return serial;"))

    def test_live_start_schedules_at_zero_and_reopens_the_captured_pair_at_twenty(self):
        def verify(source):
            require_order(body(source, "bool launch("),
                          "const auto &origin = donor.startup;",
                          "config.duration = 100; config.max_ticks_per_batch = 1; config.workers = workers;", """
                config.components = {
                    { origin.root.id, f::schema.link.id, origin.actor.id },
                    { origin.actor.id, f::schema.vector.id, f::motion },
                    { origin.actor.id, f::schema.opaque.id, origin.actor.id, f::disabled },
                    { origin.peer.id, f::schema.opaque.id, origin.actor.id },
                };
                Standalone source;
                donor.origin = CharacterOrigin::start(source, *donor.authored.before, origin.root, origin.actor, std::move(config));
                if (!donor.origin) { return false; }
                const auto timers = RuntimeTimers::attach_bounded(source, 1);
                if (!timers || timers->schedule(origin.root.id, origin.actor.id, f::event.version, f::event.cause, 50) != f::event.id) {
                    return false;
                }
                for (unsigned tick = 1; tick <= 20; ++tick) {
                    if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) { return false; }
                }
                const auto saved = timers->capture(source);
                if (!saved || saved->world().tick != 20 || origin.draft.activation_snapshot() != saved->world().records ||
                    saved->timers() != TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } }) { return false; }
                donor.initial = f::Donor{ { f::record, origin.root.id, origin.actor.id, *saved }, source.world()->find(origin.root.id),
                    source.world()->find(origin.actor.id), source.world()->find(origin.peer.id) };
                donor.applied = donor.origin->reopen(source, *timers, donor.types, f::record, f::schema, f::event, workers);
                return donor.applied != nullptr;
            """)
            require_order(body(source, "std::unique_ptr<Donor> make("),
                          "if (!launch(*donor, workers) || !donor->initial) { return {}; }", """
                auto &receiver = donor->applied;
                const auto reopened = receiver->capture();
                if (!reopened || receiver->tick() != 20 || receiver->held() ||
                    reopened->timed.world() != donor->initial->saved.timed.world() ||
                    reopened->timed.timers() != donor->initial->saved.timed.timers()) { return {}; }
            """, "p.epoch == donor->initial->owner.epoch")

        advances = """
            for (unsigned tick = 1; tick <= 20; ++tick) {
                if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) { return false; }
            }
        """
        capture = "const auto saved = timers->capture(source);"
        self.check(verify,
                   (f"{advances} {capture}", f"{capture} {advances}"),
                   ("*donor.authored.before, origin.root", "*donor.authored.after, origin.root"),
                   ("RuntimeTimers::attach_bounded(source, 1)", "RuntimeTimers::attach_bounded(source, 2)"),
                   ("for (unsigned tick = 1; tick <= 20; ++tick)", "for (unsigned tick = 0; tick <= 20; ++tick)"),
                   ("!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}",
                    "!source.advance(100)"),
                   ("const auto saved = timers->capture(source);", "const auto saved = reconstructed_checkpoint();"),
                   ("origin.actor.id, *saved },", "origin.actor.id, reconstructed_checkpoint() },"),
                   ("donor.origin->reopen(source, *timers, donor.types,", "donor.origin->reopen(source, donor.types,"),
                   ("reopened->timed.world() != donor->initial->saved.timed.world() || ", ""),
                   ("reopened->timed.timers() != donor->initial->saved.timed.timers()", "false"),
                   ("p.epoch == donor->initial->owner.epoch || ", ""))

    def test_tick_fifty_refusal_preserves_state_before_same_tick_replacement(self):
        def verify(source):
            require_order(body(source, "std::unique_ptr<Donor> make("), """
                auto journal = receiver->events();
                const auto unchanged = [&] {
                    return receiver->find(root->id) == p && receiver->find(actor->id) == a && receiver->find(peer->id) == q &&
                        receiver->find(*fresh) == Handle{} && f::same_record(receiver->record()) && receiver->events() == journal &&
                        receiver->rows(41) == std::vector<ComponentRow>{ { root->id, p, actor->id } } &&
                        receiver->rows(42) == std::vector<ComponentRow>{ { actor->id, a, f::motion } } &&
                        receiver->rows(43) == std::vector<ComponentRow>{ { actor->id, a, actor->id, f::disabled }, { peer->id, q, actor->id } };
                };
                for (FixedStep::Count tick = 21; tick < 50; ++tick) {
                    if (!receiver->step_one() || receiver->tick() != tick || receiver->held() || !unchanged()) { return {}; }
                }
                const auto held = [&] {
                    return receiver->tick() == 50 && receiver->held() == TimerDelivery{ 50, f::event } && unchanged();
                };
                if (!receiver->step_one() || !held() || receiver->retry_replace(peer->id) || !held() ||
                    receiver->capture() || receiver->step_one() || !held() || !receiver->retry_replace(*fresh)) { return {}; }
                const auto b = receiver->find(*fresh);
                journal.push_back({ EventKind::Created, *fresh, root->id });
                journal.push_back({ EventKind::Destroyed, actor->id, root->id });
                if (b.epoch != p.epoch || b.slot == a.slot || receiver->find(actor->id) != Handle{} ||
                    receiver->find(root->id) != p || receiver->find(peer->id) != q || receiver->events() != journal ||
                    receiver->held() || receiver->tick() != 50 || !f::same_record(receiver->record())) { return {}; }
                donor->settled = receiver->capture();
            """)

        self.check(verify,
                   ("receiver->events() == journal && ", ""),
                   ("receiver->held() || !unchanged()", "!unchanged()"),
                   ("TimerDelivery{ 50, f::event } && unchanged()", "TimerDelivery{ 49, f::event } && unchanged()"),
                   ("receiver->retry_replace(peer->id) || !held() || ", ""),
                   ("receiver->capture() || receiver->step_one() || !held()", "!held()"),
                   ("|| !receiver->retry_replace(*fresh)", ""),
                   ("""journal.push_back({ EventKind::Created, *fresh, root->id });
                       journal.push_back({ EventKind::Destroyed, actor->id, root->id });""",
                    """journal.push_back({ EventKind::Destroyed, actor->id, root->id });
                       journal.push_back({ EventKind::Created, *fresh, root->id });"""),
                   ("receiver->events() != journal || ", ""),
                   ("donor->settled = receiver->capture();", "donor->settled = donor->initial->saved;"))

    def test_settled_capture_keeps_retired_id_disabled_payload_and_watermark(self):
        def verify(source):
            require_order(body(source, "std::unique_ptr<Donor> make("), """
                donor->settled = receiver->capture();
                const auto &settled = donor->settled;
                const auto rows = donor->authored.after->current().activation_snapshot();
                if (!settled || !rows || !f::same_record(settled->record) || settled->player != root->id || settled->character != *fresh ||
                    settled->timed.timers() != TimerSnapshot{ 50, 100, 1, {} } ||
                    settled->timed.world() != WorldCheckpoint{ 50, *rows,
                        { { f::schema.link, { { root->id, *fresh } } }, { f::schema.vector, { { *fresh, f::motion } } },
                          { f::schema.opaque, { { peer->id, actor->id }, { *fresh, actor->id, f::disabled } } } },
                        { actor->id } }) { return {}; }
                return donor;
            """)

        self.check(verify,
                   ("donor->authored.after->current().activation_snapshot()", "donor->startup.draft.activation_snapshot()"),
                   ("settled->character != *fresh", "settled->character != actor->id"),
                   ("TimerSnapshot{ 50, 100, 1, {} }", "TimerSnapshot{ 50, 100, 0, {} }"),
                   ("{ *fresh, actor->id, f::disabled }", "{ *fresh, *fresh, f::disabled }"),
                   ("{ *fresh, actor->id, f::disabled }", "{ *fresh, actor->id }"),
                   ("{ actor->id } })", "{} })"))


if __name__ == "__main__":
    unittest.main()
