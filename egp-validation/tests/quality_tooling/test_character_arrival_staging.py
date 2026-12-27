"""Source controls for the inert Character arrival and its ownership handoff."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
STAGE = "bool CharacterReceiver::stage_arrival("
CONTINUE = "CharacterArrival::continue_arrival("


class CharacterArrivalStagingTests(unittest.TestCase):
    @staticmethod
    def read(name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_preparation_is_inert_and_all_checks_precede_two_owner_moves(self):
        def verify(source):
            self.assertEqual(source, compact("""
                auto &old = *receiver.runtime;
                const auto *clock = trip_clock(types);
                if (!clock || !old.pool->started() || old.pool->joined() || !receiver.timers.can_continue(old)) {
                    return false;
                }
                arrival.runtime.reset(new RestoredRuntime(types));
                auto &next = *arrival.runtime;
                if (!next.scene.restore(image, clock->completed()) || next.scene.capture(image.tick) != image ||
                        next.completion || next.behavior || next.physics || next.pool || next.timer) {
                    return false;
                }
                auto &world = next.scene.world();
                auto &actor = arrival.binding;
                if (world.epoch() == actor.handle.epoch || world.epoch() == character.epoch) { return false; }
                actor.handle = world.find(actor.id);
                for (const auto &row : image.records) {
                    if (!world.alive(world.find(row.id))) { return false; }
                }
                const auto &store = next.scene.components();
                for (const auto &column : image.components) {
                    for (const auto &row : column.rows) {
                        const auto handle = world.find(row.owner);
                        if (store.find(handle, column.type.id) != row.value ||
                                store.activation(handle, column.type.id) != row.activation) { return false; }
                    }
                }
                auto *out = &arrival.observed;
                out->records.resize(image.records.size());
                auto publish = [clock, out](const Snapshot &view) {
                    const TickInput input{ clock->begun(), clock->duration(), view };
                    ++out->count;
                    if (input.snapshot.size() == out->records.size()) {
                        std::copy(input.snapshot.begin(), input.snapshot.end(), out->records.begin());
                        out->tick = input.tick;
                        out->delta = input.delta;
                    }
                    return Commands{};
                };
                std::vector<SystemDeclaration> declarations;
                declarations.push_back({ { egp::Phase::Publish, 1, std::move(publish) },
                        { parent_type_id, local_position_type_id }, {}, {} });
                next.graph = std::make_unique<SystemGraph>(types, std::move(declarations));
                if (next.graph->status() != GraphStatus::Ready || !world.alive(actor.handle) ||
                        arrival.destination->revision() != arrival.revision) { return false; }
                next.timer = std::move(old.timer);
                next.pool = std::move(old.pool);
                return true;
            """))

        self.check_mutations(
            body(self.read("character_arrival.cpp"), STAGE), verify,
            ("|| old.pool->joined()", ""),
            ("|| !receiver.timers.can_continue(old)", ""),
            ("|| next.scene.capture(image.tick) != image", ""),
            ("next.completion || next.behavior", "next.behavior"),
            ("|| world.epoch() == character.epoch", ""),
            ("actor.handle = world.find(actor.id);", ""),
            ("|| store.activation(handle, column.type.id) != row.activation", ""),
            ("out->records.resize(image.records.size());", ""),
            ("input.snapshot.size() == out->records.size()", "true"),
            ("egp::Phase::Publish", "egp::Phase::Read"),
            ("next.graph->status() != GraphStatus::Ready ||", ""),
            ("|| arrival.destination->revision() != arrival.revision", ""),
            ("next.timer = std::move(old.timer);", "next.timer = FixedStep::from_completed(clock->duration(), 1, image.tick);"),
            ("next.pool = std::move(old.pool);", "next.pool = std::make_unique<Scheduler>(1);"),
            ("next.pool = std::move(old.pool);", "next.pool = std::move(old.pool); next.completion = std::move(old.completion);"),
            ("next.pool = std::move(old.pool); return true;",
             "next.pool = std::move(old.pool); if (!world.alive(actor.handle)) { return false; } return true;"),
            ("next.timer = std::move(old.timer); next.pool = std::move(old.pool);",
             "next.timer = std::move(old.timer); if (arrival.destination->revision() != arrival.revision) "
             "{ return false; } next.pool = std::move(old.pool);"),
        )

    def test_failed_staging_leaves_trip_and_success_consumes_after_staging(self):
        def verify(source):
            self.assertEqual(source, compact("""
                if (!trip || !published || !trip->arrived || trip->pending || trip->active != published) {
                    return nullptr;
                }
                auto &owner = *trip->applied;
                const auto *clock = owner.trip_clock(types);
                if (!clock || trip->levels.action_clock() != clock) { return nullptr; }
                const auto &saved = trip->settled;
                const auto live = owner.capture();
                if (!live || live->player != saved.player || live->character != saved.character ||
                        live->record.key != saved.record.key || live->record.value != saved.record.value ||
                        live->timed.world() != saved.timed.world() || live->timed.timers() != saved.timed.timers() ||
                        !saved.timed.timers().pending.empty() || saved.timed.timers().duration != clock->duration() ||
                        saved.timed.timers().tick != clock->completed() || saved.timed.world().tick != clock->completed()) {
                    return nullptr;
                }
                auto actor = trip->resolve(published);
                const auto image = trip->capture();
                if (!actor || actor->handle.epoch != published || actor->player.key != saved.record.key ||
                        actor->player.value != saved.record.value || !image || image->tick != clock->completed() ||
                        !mapped(trip->destination->current(), *actor, saved, owner.columns, *image)) { return nullptr; }
                auto arrival = std::unique_ptr<CharacterArrival>(new CharacterArrival(*trip, std::move(*actor)));
                if (!owner.stage_arrival(*arrival, types, *image)) { return nullptr; }
                trip.reset();
                return arrival;
            """))

        source = self.read("character_arrival.cpp")
        require_order(
            source,
            "settled(trip.settled), destination(trip.destination), revision(destination->revision()), binding(std::move(actor))",
        )
        self.check_mutations(
            body(source, CONTINUE), verify,
            ("|| trip->pending", ""),
            ("|| trip->levels.action_clock() != clock", ""),
            ("|| live->timed.timers() != saved.timed.timers()", ""),
            ("actor->handle.epoch != published", "false"),
            ("!mapped(trip->destination->current(), *actor, saved, owner.columns, *image)", "false"),
            ("if (!owner.stage_arrival(*arrival, types, *image)) { return nullptr; }",
             "if (!owner.stage_arrival(*arrival, types, *image)) { trip.reset(); return nullptr; }"),
            ("if (!owner.stage_arrival(*arrival, types, *image)) { return nullptr; } trip.reset();",
             "trip.reset(); if (!owner.stage_arrival(*arrival, types, *image)) { return nullptr; }"),
            ("trip.reset(); return arrival;", "if (!arrival->current()) { return nullptr; } trip.reset(); return arrival;"),
        )

    def test_same_owner_observation_uses_clock_and_pool_addresses(self):
        header = self.read("character_arrival.h")
        require_order(
            header,
            "continue_arrival(std::unique_ptr<CharacterTrip> &trip, CharacterTrip::Ticket published, TypeRegistry &types);",
            "ArrivalObservation observed;",
            "std::unique_ptr<RestoredRuntime> runtime;",
        )

        def same_owners(source):
            self.assertEqual(source, compact("""
                return clock_id && pool_id && clock_id == other.clock_id && pool_id == other.pool_id;
            """))

        def state(source):
            require_order(
                source,
                "const auto &clock = runtime.clock();",
                "result.clock_id = reinterpret_cast<std::uintptr_t>(&clock);",
                "result.pool_id = reinterpret_cast<std::uintptr_t>(runtime.pool.get());",
                "result.completion_attached = runtime.completion != nullptr;",
                "if (runtime.pool) { result.started = runtime.pool->started(); result.joined = runtime.pool->joined(); }",
                "return result;",
            )

        self.check_mutations(
            body(header, "bool same_owners("), same_owners,
            ("&& pool_id == other.pool_id", ""),
            ("return clock_id && pool_id &&", "return"),
        )
        source = self.read("character_arrival.cpp")
        require_order(
            source,
            "CharacterArrival::inspect(const CharacterTrip &trip) { "
            "return CharacterReceiver::arrival_state(*trip.applied->receiver.runtime); }",
            "CharacterArrival::state() const { return CharacterReceiver::arrival_state(*runtime); }",
        )
        self.check_mutations(
            body(source, "ArrivalState CharacterReceiver::arrival_state("), state,
            ("runtime.pool.get()", "&runtime"),
            ("runtime.completion != nullptr", "false"),
        )

    def test_original_applied_owner_must_be_at_clean_barrier(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const auto &runtime = *receiver.runtime;
                if (phase != Phase::Applied || output || !barrier() || &runtime.scene.types() != &types ||
                        runtime.dispatch != RestoredRuntime::DispatchState::Started || tick() != due.tick) {
                    return nullptr;
                }
                return runtime.timer.get();
            """))

        self.check_mutations(
            body(self.read("character_publication.cpp"), "FixedStep *CharacterReceiver::trip_clock("), verify,
            ("phase != Phase::Applied", "phase == Phase::Failed"),
            ("|| !barrier()", ""),
            ("|| &runtime.scene.types() != &types", ""),
            ("return runtime.timer.get();", "return nullptr;"),
        )


    def test_continuation_access_stays_private_and_preserves_claim_prefix(self):
        def receiver(source):
            layout = body(source, "class CharacterReceiver")
            public, separator, private = layout.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotRegex(private, r"public:|protected:")
            for name in ("stage_arrival", "arrival_state", "friendclassCharacterArrival"):
                self.assertNotIn(name, public)
            require_order(
                source, "namespace egp { class CharacterArrival; struct ArrivalState;",
                "struct CharacterCheckpoint",
            )
            require_order(
                private,
                "friend class CharacterTrip; FixedStep *trip_clock(const TypeRegistry &types) const;",
                "bool barrier() const; friend class CharacterArrival;",
                "bool stage_arrival(CharacterArrival &arrival, TypeRegistry &types, const WorldCheckpoint &image);",
                "static ArrivalState arrival_state(const RestoredRuntime &runtime); TimedReceiver receiver;",
            )

        def trip(source):
            require_order(source, "namespace egp { class CharacterArrival;", "class CharacterOrigin")
            self.assertNotIn("friendclassCharacterArrival;", body(source, "class CharacterOrigin"))
            definition = body(
                source.split("friendclassCharacterTrip;", 1)[-1], "class CharacterTrip"
            )
            public, separator, private = definition.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotRegex(private, r"public:|protected:")
            self.assertNotIn("friendclassCharacterArrival;", public)
            self.assertTrue(private.startswith(compact("friend class CharacterArrival; CharacterTrip(")))

        def timers(source):
            definition = body(source.split("friendclassRuntimeTimers;", 1)[-1], "class RuntimeTimers")
            public, separator, private = definition.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotRegex(private, r"public:|protected:")
            self.assertNotIn("can_continue", public)
            self.assertEqual(private.count("friendclassCharacterReceiver;"), 1)
            self.assertTrue(private.startswith(compact("""
                friend class CharacterReceiver;
                [[nodiscard]] bool claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
                        std::optional<TimerDelivery> &out) const noexcept;
                struct State;
                struct Batch;
                class Completion;
                [[nodiscard]] bool can_continue(const RestoredRuntime &runtime) const noexcept;
            """)))

        self.check_mutations(
            self.read("character_receiver.h"), receiver,
            ("class CharacterArrival; struct ArrivalState;", "class CharacterArrival;"),
            ("bool barrier() const; friend class CharacterArrival;", "bool barrier() const;"),
            ("bool barrier() const; friend class CharacterArrival;", "bool barrier() const; public: friend class CharacterArrival;"),
            ("const WorldCheckpoint &image);", "const WorldCheckpoint &image) noexcept;"),
            ("static ArrivalState arrival_state", "ArrivalState arrival_state"),
        )
        self.check_mutations(
            self.read("character_publication.h"), trip,
            ("namespace egp { class CharacterArrival;", "namespace egp { class CharacterReceiver;"),
            ("private: friend class CharacterArrival;", "friend class CharacterArrival; private:"),
        )
        self.check_mutations(
            self.read("runtime_timers.h"), timers,
            ("class Completion; [[nodiscard]] bool can_continue", "class Completion; public: [[nodiscard]] bool can_continue"),
            ("bool can_continue(const RestoredRuntime &runtime) const noexcept;",
             "bool can_continue(const RestoredRuntime &runtime) const;"),
            ("class Completion; [[nodiscard]] bool can_continue(const RestoredRuntime &runtime) const noexcept;",
             "[[nodiscard]] bool can_continue(const RestoredRuntime &runtime) const noexcept; class Completion;"),
        )

    def test_continuation_requires_live_empty_binding_and_one_full_step(self):
        def verify(source):
            self.assertEqual(source, compact("""
                if (!runtime.running() || runtime.dispatch != RestoredRuntime::DispatchState::Started ||
                        !runtime.timer || !runtime.completion) { return false; }
                const auto state = view.lock();
                const auto &clock = runtime.clock();
                if (!state || !deliveries || state->due != deliveries || state->unread ||
                        !state->can_capture(runtime.completion.get(), runtime.world(), &clock)) { return false; }
                const auto &queue = *state->queue;
                if (&queue.world != state->world || &queue.clock != &clock || !queue.at_boundary() ||
                        queue.tick != state->last || queue.pending_count()) { return false; }
                return clock.completed() < maximum &&
                        (!clock.elapsed_room || *clock.elapsed_room >= clock.duration());
            """))

        self.check_mutations(
            body(self.read("runtime_timers.cpp"), "bool RuntimeTimers::can_continue(const RestoredRuntime &runtime) const noexcept"),
            verify,
            ("!runtime.running() ||", ""),
            ("runtime.dispatch != RestoredRuntime::DispatchState::Started",
             "runtime.dispatch != RestoredRuntime::DispatchState::Ready"),
            ("|| !runtime.timer", ""),
            ("|| !runtime.completion", ""),
            ("|| !deliveries", ""),
            ("|| state->due != deliveries", ""),
            ("|| state->unread", ""),
            ("runtime.completion.get(), runtime.world(), &clock", "state->slot, runtime.world(), &clock"),
            ("runtime.completion.get(), runtime.world(), &clock", "runtime.completion.get(), state->world, &clock"),
            ("runtime.world(), &clock", "runtime.world(), state->clock"),
            ("&queue.world != state->world", "&queue.world != runtime.world() && false"),
            ("|| &queue.clock != &clock", ""),
            ("|| !queue.at_boundary()", ""),
            ("queue.tick != state->last", "queue.tick > state->last"),
            ("|| queue.pending_count()", ""),
            ("clock.completed() < maximum", "clock.completed() <= maximum"),
            ("*clock.elapsed_room >= clock.duration()", "*clock.elapsed_room + 1 >= clock.duration()"),
            ("*clock.elapsed_room >= clock.duration()", "*clock.elapsed_room > clock.duration()"),
            ("!clock.elapsed_room ||", "clock.elapsed_room &&"),
            ("return clock.completed() < maximum", "state->unread = 0; return clock.completed() < maximum"),
            ("return clock.completed() < maximum", "runtime.advance(clock.duration()); return clock.completed() < maximum"),
        )

    def test_shared_capture_and_queue_gates_check_clean_current_identity(self):
        def clean(source):
            self.assertEqual(source, compact("""
                return clock.valid() && !clock.paused() && clock.begun() == clock.completed() &&
                        !clock.outstanding() && !clock.remainder();
            """))

        def capture(source):
            self.assertEqual(source, compact("""
                return slot == owner && world == scene && clock == timer && at_barrier() && clean(*clock) && due->empty();
            """))

        def queue(source):
            self.assertEqual(source, compact("""
                return epoch && world.epoch() == epoch && clock.valid() &&
                        clock.begun() == clock.completed() && clock.completed() >= tick;
            """))

        source = self.read("runtime_timers.cpp")
        state = body(source, "struct RuntimeTimers::State")
        self.assertEqual(body(state, "bool at_barrier() const"), compact("""
            return queue && clock->begun() == last && clock->completed() == last;
        """))
        self.assertEqual(body(self.read("timers.h"), "std::size_t pending_count() const noexcept"), "returnentries.size();")
        self.check_mutations(
            body(source, "bool clean("), clean,
            ("&& !clock.remainder()", ""),
            ("&& !clock.outstanding()", ""),
            ("&& !clock.paused()", ""),
        )
        self.check_mutations(
            body(state, "bool can_capture("), capture,
            ("slot == owner &&", ""),
            ("world == scene &&", ""),
            ("clock == timer &&", ""),
            ("&& due->empty()", ""),
        )
        self.check_mutations(
            body(self.read("timers.cpp"), "bool TimerQueue::at_boundary() const"), queue,
            ("&& world.epoch() == epoch", ""),
            ("clock.begun() == clock.completed()", "clock.begun() >= clock.completed()"),
        )


if __name__ == "__main__":
    unittest.main()
