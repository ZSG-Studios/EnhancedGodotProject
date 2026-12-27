"""Source checks for consuming a single typed timer delivery."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
CONSUME = "SwitchResult RuntimeTimers::consume_switch_impl("
WRITE = "const auto result = store.set_enabled(request.target, id, request.enabled);"


class TimerSwitchProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = self.read("runtime_timers.cpp")
        self.transaction = body(self.provider, CONSUME)

    def read(self, name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def rejects_changes(self, source, check, changes):
        for old, new in changes:
            with self.subTest(removed=old, replacement=new):
                before = compact(old)
                self.assertEqual(source.count(before), 1)
                changed = source.replace(before, compact(new), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_positional_request_and_exact_live_owner_adapters(self):
        header = self.read("runtime_timers.h")
        self.assertEqual(body(header, "struct TimerSwitch"), compact("""
            TimerDelivery expected; Handle owner; Handle target; TypeDescriptor type;
            StableId scalar; ComponentSwitch before; bool enabled;
        """))
        definition = header[header.index("classRuntimeTimers{"):]
        public = body(definition, "class RuntimeTimers").split("private:", 1)[0]
        adapters = (
            ("Standalone &session", "WorldRuntime", "auto &runtime = session.runtime;",
             "*runtime.world(), *runtime.clock(), *runtime.registry(), *runtime.store"),
            ("RestoredRuntime &runtime", "RestoredRuntime", "",
             "runtime.scene.world(), runtime.clock(), runtime.scene.types(), runtime.scene.components()"),
        )
        for parameter, owner, setup, operands in adapters:
            with self.subTest(owner=owner):
                signature = f"consume_switch({parameter}, const TimerSwitch &request) const"
                self.assertIn(compact(f"[[nodiscard]] SwitchResult {signature};"), public)
                adapter = body(self.provider, f"SwitchResult RuntimeTimers::{signature}")
                guard = f"!runtime.running() || runtime.dispatch != {owner}::DispatchState::Started"
                expected = compact(f"""
                    {setup}
                    if ({guard}) {{ return SwitchResult::Rejected; }}
                    return consume_switch_impl(runtime.completion.get(), {operands}, request);
                """)
                self.assertEqual(adapter, expected)
                self.rejects_changes(adapter, lambda changed: self.assertEqual(changed, expected), (
                    (guard, "!runtime.running()"),
                    ("runtime.completion.get()", "nullptr"),
                    (operands, "other_world, other_clock, other_types, other_store"),
                ))

    def assert_preflight(self, transaction):
        prefix, write, _ = transaction.partition(compact(WRITE))
        self.assertTrue(write, "expected the requested target write")
        self.assertEqual(prefix, compact("""
            const auto state = view.lock();
            if (!state || !slot || state->slot != slot || state->world != &world || state->clock != &clock ||
                    state->due != deliveries || !state->at_barrier() || !clean(clock) ||
                    !state->queue->at_boundary() || state->queue->tick != state->last) {
                return SwitchResult::Rejected;
            }
            if (state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u)) {
                return SwitchResult::Rejected;
            }
            const auto &batch = state->due->front();
            if (!batch.tick || batch.tick != state->last || batch.tick != request.expected.tick ||
                    batch.events.size() != 1 || batch.events.front() != request.expected.event) {
                return SwitchResult::Rejected;
            }
            const auto &event = batch.events.front();
            if (!world.alive(request.owner) || world.find(event.owner) != request.owner ||
                    !world.alive(request.target) || world.find(event.target) != request.target) {
                return SwitchResult::Rejected;
            }
            const auto id = request.type.id;
            const auto *type = types.find(id);
            const ComponentValue value{ request.scalar };
            if (!types.frozen() || !type || *type != request.type || type->kind != ValueKind::StableId ||
                    !store.accepts(id, value) || store.find(request.target, id) != value ||
                    store.activation(request.target, id) != request.before) {
                return SwitchResult::Rejected;
            }
        """))

    def test_all_preflight_rejections_leave_delivery_and_store_untouched(self):
        self.assert_preflight(self.transaction)
        omissions = (
            "!slot ||", "state->slot != slot ||", "state->world != &world ||", "state->clock != &clock ||",
            "state->due != deliveries ||", "!state->at_barrier() ||", "!clean(clock) ||",
            "!state->queue->at_boundary() ||", "|| state->queue->tick != state->last",
            "state->due->size() != 1 ||", "|| state->unread != (state->limit ? 1u : 0u)",
            "!batch.tick ||", "batch.tick != state->last ||", "batch.tick != request.expected.tick ||",
            "batch.events.size() != 1 ||", "|| batch.events.front() != request.expected.event",
            "!world.alive(request.owner) ||", "world.find(event.owner) != request.owner ||",
            "!world.alive(request.target) ||", "|| world.find(event.target) != request.target",
            "!types.frozen() ||", "!type ||", "*type != request.type ||", "type->kind != ValueKind::StableId ||",
            "!store.accepts(id, value) ||", "store.find(request.target, id) != value ||",
            "|| store.activation(request.target, id) != request.before",
        )
        self.rejects_changes(self.transaction, self.assert_preflight, (
            *((fragment, "") for fragment in omissions),
            ("const auto state = view.lock();", "const auto state = view.lock(); " + WRITE),
            ("const auto &batch = state->due->front();", "const auto batch = state->due->front();"),
            ("const auto &event = batch.events.front();", "const auto event = batch.events.front();"),
        ))

    def assert_acknowledgement(self, transaction):
        _, write, tail = transaction.partition(compact(WRITE))
        self.assertTrue(write, "expected the requested target write")
        self.assertEqual(tail, compact("""
            if (result != SwitchResult::Rejected) {
                state->due->clear();
                state->unread = 0;
            }
            return result;
        """))

    def test_changed_and_unchanged_release_the_same_batch_and_credit_once(self):
        self.assert_acknowledgement(self.transaction)
        self.rejects_changes(self.transaction, self.assert_acknowledgement, (
            ("state->unread = 0;", ""),
            ("state->unread = 0;", "state->limit.reset();"),
            ("state->due->clear();", ""),
            ("state->due->clear();", "state->due = std::make_shared<std::vector<Batch>>();"),
            ("state->due->clear();", "take_due();"),
            ("state->due->clear();", "auto copied = *state->due; state->due->clear();"),
            ("if (result != SwitchResult::Rejected)", "if (result == SwitchResult::Changed)"),
            ("if (result != SwitchResult::Rejected)", "if (result == SwitchResult::Unchanged)"),
            ("if (result != SwitchResult::Rejected)", "if (result == SwitchResult::Rejected)"),
            ("if (result != SwitchResult::Rejected)", ""),
            (WRITE, WRITE + WRITE),
            ("return result;", "return SwitchResult::Changed;"),
        ))
        setter = body(self.read("component_store.cpp"), "SwitchResult ComponentStore::set_enabled(")
        self.assertEqual(setter, compact("""
            const auto it = live_entry(entries, world, owner, type);
            if (it == entries.end()) { return SwitchResult::Rejected; }
            return it->second.activation.set_enabled(enabled) ? SwitchResult::Changed : SwitchResult::Unchanged;
        """))
        self.assertIn(compact("state->queue->pending_count() >= *state->limit - state->unread"),
                      body(self.provider, "TimerId RuntimeTimers::schedule("))

    def test_consuming_completed_delivery_needs_no_future_time_or_history(self):
        clean = body(self.provider, "bool clean(const FixedStep &clock)")
        expected = compact("""
            return clock.valid() && !clock.paused() && clock.begun() == clock.completed() &&
                    !clock.outstanding() && !clock.remainder();
        """)
        self.assertEqual(clean, expected)
        self.rejects_changes(clean, lambda changed: self.assertEqual(changed, expected), (
            ("!clock.remainder()", "!clock.remainder() && clock.elapsed_room != 0"),
            ("!clock.remainder()", "!clock.remainder() && clock.completed() < max_tick"),
        ))
        self.assert_preflight(self.transaction)
        self.rejects_changes(self.transaction, self.assert_preflight, (
            ("!clean(clock)", "!clean(clock) || state->changes.size() == state->max_changes"),
            ("!clean(clock)", "!clean(clock) || clock.elapsed_room == 0"),
            ("!clean(clock)", "!clean(clock) || clock.completed() == max_tick"),
        ))


if __name__ == "__main__":
    unittest.main()
