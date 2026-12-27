"""Source regressions for the privately restored, one-shot character receiver."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"


class CharacterReceiverTests(unittest.TestCase):
    @staticmethod
    def read(name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def rejects(self, source, check, changes):
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_local_value_binding_and_private_friend(self):
        def check_header(source):
            checkpoint = body(source, "struct CharacterCheckpoint")
            schema = body(source, "struct CharacterSchema")
            self.assertEqual(checkpoint, compact("""
                documents::LocalPlayerRecord record;
                StableId player;
                StableId character;
                TimerCheckpoint timed;
            """))
            self.assertEqual(schema, compact("TypeDescriptor link; TypeDescriptor vector; TypeDescriptor opaque;"))
            require_order(
                body(source, "class CharacterReceiver"),
                "documents::LocalPlayerRecord record() const { return player_record; }",
                "private: friend class CharacterTrip;",
                "FixedStep *trip_clock(const TypeRegistry &types) const;",
                "enum class Phase { Ready, Held, Applied, Failed };",
                "TimedReceiver receiver;",
                "const documents::LocalPlayerRecord player_record;",
                "const CharacterSchema columns;",
                "const TimerDelivery due;",
                "const RuntimeCompletion *const completion;",
                "const Handle player;",
                "Handle character;",
                "StableId current;",
                "Phase phase = Phase::Ready;",
                "std::optional<TimerDelivery> output;",
            )

        def check_friend(source):
            runtime = body(source, "class RestoredRuntime")
            self.assertEqual(runtime.count("friendclassCharacterReceiver;"), 1)
            require_order(runtime, "private: friend class RestoredSequence; friend class RuntimeTimers;",
                          "friend class CharacterReceiver;", "static std::unique_ptr<RestoredRuntime> create_impl")

        header = self.read("character_receiver.h")
        check_header(header)
        self.rejects(header, check_header, (
            ("TimerCheckpoint timed;", "const TimerCheckpoint &timed;"),
            ("std::optional<TimerDelivery> output;", "std::optional<std::vector<TimerDelivery>> output;"),
            ("private: friend class CharacterTrip;", "public: friend class CharacterTrip;"),
            ("enum class Phase { Ready, Held, Applied, Failed };", "enum class Phase { Ready, Held, Applied };"),
            ("const documents::LocalPlayerRecord player_record;", "const documents::LocalPlayerRecord &player_record;"),
            ("documents::LocalPlayerRecord record() const", "const documents::LocalPlayerRecord &record() const"),
        ))
        restore_header = self.read("runtime_restore.h")
        check_friend(restore_header)
        self.rejects(restore_header, check_friend, (
            ("friend class CharacterReceiver;", ""),
            ("private: friend class RestoredSequence;", "public: friend class RestoredSequence;"),
        ))

    def test_complete_descriptors_and_supported_leaf(self):
        def check_registry(source):
            self.assertEqual(body(source, "struct TypeDescriptor"), compact("""
                TypeId id;
                std::string name;
                std::uint32_t version;
                ValueKind kind;
                bool operator==(const TypeDescriptor &) const = default;
            """))

        def check(source):
            require_order(
                body(source, "bool matches_schema"),
                "const auto *actual = registry.find(type.id);",
                "return actual && *actual == type && type.kind == kind && "
                "type.id != parent_type_id && type.id != local_position_type_id;",
                "return registry.frozen() && schema.link.id != schema.opaque.id && "
                "matches(schema.link, ValueKind::StableId) && matches(schema.vector, ValueKind::Vec3) && "
                "matches(schema.opaque, ValueKind::StableId);",
            )
            require_order(
                body(source, "bool supported_leaf"),
                "if (image.tags || image.components.size() != 3) { return false; }",
                "if (entity.parent == saved.character) { return false; }",
                "if (column.type == schema.link)",
                "if (row.owner == saved.character || (row.owner != saved.player && "
                "row.value == ComponentValue{ saved.character })) { return false; }",
                "else if (column.type != schema.vector && column.type != schema.opaque) { return false; }",
            )

        registry = self.read("type_registry.h")
        check_registry(registry)
        self.rejects(registry, check_registry, (
            ("bool operator==(const TypeDescriptor &) const = default;",
             "bool operator==(const TypeDescriptor &other) const { return id == other.id; }"),
        ))
        source = self.read("character_receiver.cpp")
        check(source)
        self.rejects(source, check, (
            ("*actual == type", "actual->id == type.id"),
            ("registry.frozen() && schema.link.id != schema.opaque.id", "registry.frozen()"),
            ("column.type == schema.link", "column.type.id == schema.link.id"),
            ("column.type != schema.vector && column.type != schema.opaque",
             "column.type.id != schema.vector.id && column.type.id != schema.opaque.id"),
            ("row.owner != saved.player && row.value == ComponentValue{ saved.character }",
             "row.owner != saved.player && row.enabled && row.value == ComponentValue{ saved.character }"),
        ))

    def test_restore_validates_before_publishing_owned_pair(self):
        def check(source):
            require_order(
                source,
                "receiver(std::move(source)), player_record(record), columns(schema), due(expected),",
                "completion(receiver.runtime->completion.get()),",
                "player(receiver.runtime->world()->find(due.event.owner)),",
                "character(receiver.runtime->world()->find(due.event.target)), current(due.event.target)",
            )
            require_order(
                body(source, "CharacterReceiver::restore"),
                "const auto &timers = saved.timed.timers();",
                "if (!saved.record.key || !saved.player || !saved.character || saved.player == saved.character || "
                "expected.owner != saved.player || expected.target != saved.character || "
                "timers.pending.size() != 1 || timers.pending.front().event != expected || "
                "!timers.duration || !timers.pending.front().remaining || !matches_schema(registry, schema) || "
                "!supported_leaf(saved, schema)) { return nullptr; }",
                "const auto delay = 1 + (timers.pending.front().remaining - 1) / timers.duration;",
                "if (delay > (std::numeric_limits<FixedStep::Count>::max)() - timers.tick) { return nullptr; }",
                "auto clock = FixedStep::from_completed(timers.duration, 1, timers.tick);",
                "auto source = RuntimeTimers::restore_bounded(registry, saved.timed, clock, workers, {}, 1);",
                "if (!source) { return nullptr; }",
                "auto owner = std::unique_ptr<CharacterReceiver>(new CharacterReceiver(std::move(*source), "
                "saved.record, schema, { timers.tick + delay, expected }));",
                "if (!owner->barrier()) { return nullptr; } return owner;",
            )
            require_order(
                body(source, "bool CharacterReceiver::barrier() const"),
                "if (phase == Phase::Failed || !runtime.running() || !completion || "
                "runtime.completion.get() != completion || runtime.physics || runtime.behavior || runtime.tags() || "
                "(runtime.dispatch != RestoredRuntime::DispatchState::Ready && "
                "runtime.dispatch != RestoredRuntime::DispatchState::Started)) { return false; }",
                "const auto link = store.activation(player, columns.link.id);",
                "return clock.valid() && !clock.paused() && !clock.outstanding() && !clock.remainder() && "
                "clock.begun() == clock.completed() && matches_schema(runtime.scene.types(), columns) && "
                "world.id(player) == due.event.owner && world.id(character) == current && "
                "link && link->enabled() && store.find(player, columns.link.id) == ComponentValue{ current } && "
                "store.find(character, columns.vector.id) && store.find(character, columns.opaque.id);",
            )

        source = self.read("character_receiver.cpp")
        check(source)
        self.rejects(source, check, (
            ("timers.pending.front().event != expected", "timers.pending.front().event.owner != expected.owner"),
            ("workers, {}, 1);", "workers, {}, 2);"),
            ("store.find(player, columns.link.id) == ComponentValue{ current }", "store.find(player, columns.link.id)"),
            ("if (!owner->barrier()) { return nullptr; } return owner;",
             "return owner; if (!owner->barrier()) { return nullptr; }"),
        ))

    def test_single_claim_is_private_and_vector_drain_remains_public(self):
        def check(source):
            public, separator, private = body(source.split("classRuntimeTimers;", 1)[-1], "class RuntimeTimers").partition("private:")
            self.assertEqual(separator, "private:")
            self.assertIn(compact("std::optional<std::vector<TimerDelivery>> take_due() const;"), public)
            self.assertNotIn("claim_single", public)
            self.assertNotIn("friendclassCharacterReceiver;", public)
            self.assertEqual(private.count("claim_single("), 1)
            self.assertEqual(private.count("friendclassCharacterReceiver;"), 1)
            self.assertTrue(private.startswith(compact("""
                friend class CharacterReceiver;
                [[nodiscard]] bool claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
                        std::optional<TimerDelivery> &out) const noexcept;
                struct State;
            """)))

        signature = """[[nodiscard]] bool claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
                       std::optional<TimerDelivery> &out) const noexcept;"""
        source = self.read("runtime_timers.h")
        self.rejects(source, check, (
            ("friend class CharacterReceiver;", "friend class CharacterTrip;"),
            ("private: friend class CharacterReceiver;", "friend class CharacterReceiver;"),
            (signature, signature.replace(" noexcept", "")),
            (signature, signature + signature),
            ("std::optional<std::vector<TimerDelivery>> take_due() const;",
             "std::optional<TimerDelivery> take_due() const;"),
        ))

    def test_acknowledges_once_before_claim_and_only_delivery_enters_held(self):
        def check(source):
            self.assertEqual(source, compact("""
                if (phase != Phase::Ready || !barrier()) { return false; }
                auto &runtime = *receiver.runtime;
                const auto before = tick();
                if (before >= due.tick || !runtime.advance(runtime.clock().duration()) ||
                        runtime.dispatch != RestoredRuntime::DispatchState::Started || tick() != before + 1 ||
                        !barrier() || !receiver.timers.claim_single(runtime, due, output)) {
                    phase = Phase::Failed;
                    return false;
                }
                phase = output ? Phase::Held : Phase::Ready;
                return true;
            """))

        source = body(self.read("character_receiver.cpp"), "bool CharacterReceiver::step_one()")
        self.rejects(source, check, (
            ("phase != Phase::Ready || !barrier()", "phase == Phase::Applied || !barrier()"),
            ("|| !runtime.advance(runtime.clock().duration())", ""),
            ("|| runtime.dispatch != RestoredRuntime::DispatchState::Started", ""),
            ("tick() != before + 1", "tick() < before + 1"),
            ("!barrier() || !receiver.timers.claim_single(runtime, due, output)",
             "!receiver.timers.claim_single(runtime, due, output) || !barrier()"),
            ("!receiver.timers.claim_single(runtime, due, output)",
             "!receiver.timers.claim_single(runtime, due, output) || !receiver.timers.claim_single(runtime, due, output)"),
            ("!receiver.timers.claim_single(runtime, due, output)", "receiver.timers.take_due().has_value()"),
            ("phase = Phase::Failed; return false;", "phase = Phase::Ready; return true;"),
            ("output ? Phase::Held : Phase::Ready", "output ? Phase::Ready : Phase::Held"),
            ("output ? Phase::Held : Phase::Ready", "Phase::Ready"),
        ))
    def test_drain_materializes_before_releasing_credit(self):
        def check(source):
            require_order(
                source,
                "const auto state = view.lock(); "
                "if (!deliveries || (state ? !state->at_barrier() : deliveries->empty())) { return std::nullopt; } "
                "std::vector<TimerDelivery> result;",
                "for (const auto &batch : *deliveries) { for (const auto &event : batch.events) { "
                "result.push_back({ batch.tick, event }); } }",
                "deliveries->clear(); if (state) { state->unread = 0; } return result;",
            )

        drain = body(self.read("runtime_timers.cpp"), "RuntimeTimers::take_due() const")
        check(drain)
        self.rejects(drain, check, (
            ("std::vector<TimerDelivery> result;", "if (state) { state->unread = 0; } std::vector<TimerDelivery> result;"),
            ("deliveries->clear(); if (state) { state->unread = 0; } return result;", "return result;"),
        ))

    def test_same_tick_collision_retry_and_infallible_publication(self):
        def check(source):
            self.assertEqual(body(source, "bool CharacterReceiver::retry_replace"), compact("""
                if (phase != Phase::Held || !barrier() || tick() != due.tick || !output || *output != due ||
                    current != due.event.target ||
                    receiver.runtime->dispatch != RestoredRuntime::DispatchState::Started) {
                    return false;
                }
                auto &scene = receiver.runtime->scene;
                const LeafReplacement request{ player, character, fresh, columns.link.id,
                    { columns.vector.id, columns.opaque.id }, { columns.opaque.id },
                    LeafParticipants::WorldAndComponentsOnly };
                const Handle next = StructuralCommit::replace_leaf(scene.world(), scene.components(), request);
                if (!next.epoch) { return false; }
                character = next;
                current = fresh;
                output.reset();
                phase = Phase::Applied;
                return true;
            """))
            require_order(
                body(source, "CharacterReceiver::capture() const"),
                "if ((phase != Phase::Ready && phase != Phase::Applied) || !barrier()) { return std::nullopt; }",
                "auto timed = receiver.timers.capture(*receiver.runtime);",
                "if (!timed) { return std::nullopt; }",
                "return CharacterCheckpoint{ player_record, due.event.owner, current, std::move(*timed) };",
            )
            self.assertEqual(body(source, "CharacterReceiver::held() const"), compact("""
                if (phase != Phase::Held) { return std::nullopt; }
                return output;
            """))

        source = self.read("character_receiver.cpp")
        check(source)
        self.rejects(source, check, (
            ("tick() != due.tick", "tick() < due.tick"),
            ("*output != due", "output->tick != due.tick"),
            ("phase != Phase::Held || !barrier()", "phase == Phase::Failed || !barrier()"),
            ("output.reset();", ""),
            ("if (phase != Phase::Held) { return std::nullopt; }", ""),
            ("player, character, fresh, columns.link.id", "character, player, fresh, columns.link.id"),
            ("{ columns.opaque.id }, LeafParticipants::WorldAndComponentsOnly",
             "{ columns.vector.id }, LeafParticipants::WorldAndComponentsOnly"),
            ("if (!next.epoch) { return false; }", "if (!next.epoch) { output.reset(); return false; }"),
            ("character = next;", "if (!barrier()) { return false; } character = next;"),
            ("phase != Phase::Ready && phase != Phase::Applied", "phase != Phase::Ready && phase != Phase::Held"),
        ))
