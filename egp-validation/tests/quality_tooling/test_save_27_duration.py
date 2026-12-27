"""Source controls for paired fixed-duration resident reconstruction."""
from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"


class SaveDurationCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.duration = cls.header("save_duration_cases.h")
        cls.reconstruct = cls.header("save_reconstruct_cases.h")
        cls.resident = cls.header("save_reconstruct_negative_cases.h")

    @staticmethod
    def header(name):
        return compact((NATIVE / name).read_text(encoding="utf-8"))

    def reject(self, original, verify, *mutations):
        verify(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                token = compact(before)
                self.assertEqual(original.count(token), 1)
                modified = original.replace(token, compact(after), 1)
                self.assertNotEqual(original, modified)
                with self.assertRaises(AssertionError):
                    verify(modified)

    def test_s_and_t_each_use_distinct_ten_and_eleven_donors(self):
        def verify(source):
            require_order(body(source, "inline bool pair("),
                "const auto scene = fixture_scene(); const Draft base(scene, west_root);",
                "const auto ten = replay::capture_from(stage, scene, 10);",
                "const auto eleven = replay::capture_from(stage, scene, 11);",
                "!ten || !eleven || ten->value.checkpoint() != eleven->value.checkpoint() || "
                "ten->value.outcomes() != eleven->value.outcomes() || "
                "ten->value.active_cells() != eleven->value.active_cells() || "
                "!replay::same_authored_dependencies(ten->value.draft(), eleven->value.draft(), true)",
                "const bool first = receiver(*ten, base, stage, 10, 11);",
                "const bool second = receiver(*eleven, base, stage, 11, 10);",
                "const bool ten_clocks = clock_refusals(*ten, base, stage, 10);",
                "const bool eleven_clocks = clock_refusals(*eleven, base, stage, 11);",
                "return first && second && ten_clocks && eleven_clocks;")
            wrapper = body(source, "inline bool run_save_duration_cases()")
            self.assertEqual(wrapper, compact("""
                namespace duration_cases = egp::native_world_test::save_duration_cases;
                const bool elapsed = duration_cases::elapsed();
                const bool s = duration_cases::pair(duration_cases::Stage::S);
                const bool t = duration_cases::pair(duration_cases::Stage::T);
                return elapsed && s && t;
            """))
        self.reject(self.duration, verify,
            ("replay::capture_from(stage, scene, 11)", "replay::capture_from(stage, scene, 10)"),
            ("ten->value.checkpoint() != eleven->value.checkpoint() ||", ""),
            ("receiver(*eleven, base, stage, 11, 10)", "receiver(*ten, base, stage, 11, 10)"),
            ("receiver(*eleven, base, stage, 11, 10)", "receiver(*eleven, base, stage, 10, 11)"),
            ("return first && second && ten_clocks && eleven_clocks;", "return first && ten_clocks && eleven_clocks;"),
            ("clock_refusals(*ten, base, stage, 10)", "clock_refusals(*eleven, base, stage, 10)"),
            ("clock_refusals(*eleven, base, stage, 11)", "clock_refusals(*eleven, base, stage, 10)"),
            ("return first && second && ten_clocks && eleven_clocks;", "return first && second && ten_clocks;"),
            ("duration_cases::pair(duration_cases::Stage::T)", "duration_cases::pair(duration_cases::Stage::S)"),
            ("return elapsed && s && t;", "return elapsed && s;"))

    def test_crossed_expected_and_receiver_checks_keep_the_same_donor(self):
        def verify(source):
            receiver = body(source, "inline bool receiver(")
            require_order(receiver,
                "const auto clean = FixedStep::from_completed(required, 2, 7);",
                "const auto crossed = FixedStep::from_completed(other, 2, 7);",
                "cut.value.duration() != required || !cut.image.expired() || !cut.value.matches(cut.selected)",
                "return replay::reconstruct_with(cut, cut.selected, &base, stage, expected, clock);",
                "if (attempt(other, *clean) || attempt(required, *crossed) || attempt(other, *crossed) || "
                "!replay::at_cut(*clean, required, 7) || !replay::at_cut(*crossed, other, 7) || "
                "!attempt(required, *clean)) { return false; }")
        self.reject(self.duration, verify,
            ("FixedStep::from_completed(other, 2, 7)", "FixedStep::from_completed(required, 2, 7)"),
            ("cut.value.duration() != required || !cut.image.expired()", "!cut.image.expired()"),
            ("reconstruct_with(cut, cut.selected, &base, stage, expected, clock)",
             "reconstruct_with(cut, cut.selected, &base, stage, required, clock)"),
            ("attempt(other, *clean) ||", ""),
            ("attempt(required, *crossed) ||", ""),
            ("attempt(other, *crossed) ||", ""),
            ("!attempt(required, *clean)) { return false; }", "false) { return false; }"))

    def test_fraction_is_refused_and_the_original_clean_receiver_retries(self):
        def verify(source):
            receiver = body(source, "inline bool receiver(")
            require_order(receiver,
                "const auto partial = FixedStep::from_completed(required, 2, 7);",
                "!partial->advance(1)",
                "!attempt(required, *clean)) { return false; }",
                "return !replay::at_cut(*partial, required, 7) && !attempt(required, *partial) && "
                "partial->valid() && !partial->paused() && partial->duration() == required && "
                "partial->scheduled() == 7 && partial->begun() == 7 && partial->completed() == 7 && "
                "partial->outstanding() == 0 && partial->remainder() == 1 && "
                "attempt(required, *clean) && replay::at_cut(*clean, required, 7) && "
                "cut.value.matches(cut.selected) && cut.value.duration() == required;")
        self.reject(self.duration, verify,
            ("!partial->advance(1)", "false"),
            ("!replay::at_cut(*partial, required, 7) &&", ""),
            ("!attempt(required, *partial) &&", ""),
            ("partial->begun() == 7 &&", ""),
            ("partial->remainder() == 1", "partial->remainder() == 0"),
            ("attempt(required, *clean) && replay::at_cut(*clean, required, 7)", "true"),
            ("cut.value.matches(cut.selected) && cut.value.duration() == required", "true"))

    def test_capture_and_rebuild_keep_actual_duration_at_the_same_cut(self):
        def verify(source):
            require_order(body(source, "inline std::optional<Cut> capture_from("),
                "FixedStep::from_completed(duration, 2, 7)",
                "CellMoveValue::staged(*slot, *ticket, writer, move.request)",
                "staged->duration() != duration || slot->publish(*ticket, writer, true) != move.receipt",
                "const auto value = CellMoveValue::selected(*slot, writer);",
                "value->duration() != duration || !selected",
                "return Cut{ *value, *selected, Observation(*slot->world()).handles, slot->selected_image() };")
            require_order(body(source, "inline bool reconstruct_with("),
                "!required || value.duration() != required || !at_cut(clock, required, value.checkpoint().tick)",
                "CellMoveSave::create(registry, clock, writer, 9, 23, *base, saved, policy)",
                "const auto rebuilt = CellMoveValue::selected(*slot, writer);",
                "rebuilt->duration() != required",
                "const auto peer = capture_from(stage, base->scene(), required);",
                "!peer || !peer->image.expired() || peer->value.duration() != required",
                "peer->value.checkpoint() != saved || peer->value.active_cells() != value.active_cells()",
                "!same_authored_dependencies(peer->value.draft(), rebuilt->draft(), true)")
        self.reject(self.reconstruct, verify,
            ("FixedStep::from_completed(duration, 2, 7)", "FixedStep::from_completed(10, 2, 7)"),
            ("staged->duration() != duration ||", ""),
            ("value->duration() != duration ||", ""),
            ("!required || value.duration() != required || !at_cut", "!required || !at_cut"),
            ("!at_cut(clock, required, value.checkpoint().tick) ||", ""),
            ("rebuilt->duration() != required ||", ""),
            ("capture_from(stage, base->scene(), required)", "capture_from(stage, base->scene())"),
            ("!peer->image.expired() || peer->value.duration() != required", "!peer->image.expired()"))

    def test_elapsed_distinction_and_independent_resident_positive(self):
        def elapsed(source):
            self.assertEqual(body(source, "inline bool elapsed()"), compact("""
                const auto ten = FixedStep::from_completed(10, 2, 7);
                const auto eleven = FixedStep::from_completed(11, 2, 7);
                return ten && eleven && ten->advance(10) && eleven->advance(10) &&
                    ten->scheduled() == 8 && !ten->remainder() && ten->begin_tick() == 8 &&
                    eleven->scheduled() == 7 && eleven->remainder() == 10 && !eleven->begin_tick() &&
                    ten->completed() == 7 && eleven->completed() == 7;
            """))
        self.reject(self.duration, elapsed,
            ("eleven->advance(10)", "eleven->advance(11)"),
            ("ten->begin_tick() == 8 &&", ""),
            ("eleven->completed() == 7", "eleven->completed() == 8"))

        def resident(source):
            require_order(body(source, "inline bool dependencies("),
                "const auto changed = FixedStep::from_completed(11, 2, 7);",
                "CellMovePublication::recover(types, *earlier, writer, t, policy)",
                "auto reader = CellMovePublication::recover(types, *changed, writer, t, policy);",
                "!reader || !prior::recovered(*reader, Stage::T, first.request, second.request)",
                "changed->duration() != 11 || changed->completed() != 7 || changed->remainder()",
                "return !CellMoveValue::selected(*slot, writer) && slot->detach(writer) && "
                "slot->recover_latest(writer, t) && !CellMoveValue::selected(*slot, writer) && "
                "CellMoveValue::selection(*slot, writer) == selected_t && slot->selected_image() == t",
                "clock->remainder() == 1 && clock->scheduled() == 7 && clock->begun() == 7 && clock->completed() == 7;")
        self.reject(self.resident, resident,
            ("CellMovePublication::recover(types, *changed, writer, t, policy)",
             "CellMovePublication::recover(types, *clock, writer, t, policy)"),
            ("changed->duration() != 11 ||", ""),
            ("slot->recover_latest(writer, t) && !CellMoveValue::selected(*slot, writer)",
             "slot->recover_latest(writer, t) && CellMoveValue::selected(*slot, writer)"))


if __name__ == "__main__":
    unittest.main()
