"""Portable source controls for stale cancellation after a second Play edit."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "play_restart_cases.h"


def check_restart(source):
    case = body(source, "inline bool stale_cancel_preserves_edited_restart()")
    if "returntrue;" in case:
        raise AssertionError("Play restart reports success before checking the reopened draft")
    require_order(
        case,
        """
        const auto &issued = entry->get()->product;
        const auto picked = entry->get()->picked;
        const auto baseline = fixture::expected_rows(fixture::pose_b);
        const auto original = saved.image;
        const auto unchanged = [&](const History &history) {
            const auto image = encode_authoring(history);
            const auto &roles = history.current().scene().roles;
            return image && authoring_image_cases::same_image(*image, original) &&
                    authoring_image_cases::same_image(saved.image, original) && roles && entry->matches(issued, *roles) &&
                    entries::rows_match(*entry, "same") && fixture::matches_product(issued, fixture::pose_b);
        };
        PlaySession play;
        auto &runtime = play.runtime();
        const auto closed = [&] {
            return !play.active() && !play.source_revision() && !runtime.epoch() && runtime.snapshot().empty();
        };
        """,
        """
        constexpr StableId temporary = 99;
        Handle first;
        {
            const auto author = decode_authoring(saved.image, saved.field_limit);
            if (!author || !unchanged(*author) || !play.start(*author) || runtime.snapshot() != baseline) {
                return false;
            }
            first = runtime.create(runtime.epoch(), temporary, { 1, 0, 0 }, runtime.find(picked));
            auto edited = baseline;
            edited.push_back({ temporary, picked, { 1, 0, 0 } });
            if (!runtime.alive(first) || runtime.snapshot() != edited || !play.cancel(first.epoch) ||
                    !closed() || runtime.alive(first) || !unchanged(*author)) {
                return false;
            }
        }
        {
            const auto author = decode_authoring(saved.image, saved.field_limit);
            if (!author || !play.start(*author) || runtime.epoch() == first.epoch ||
                    runtime.snapshot() != baseline || runtime.find(temporary) != Handle{}) {
                return false;
            }
            const auto actor = runtime.find(picked);
            const auto second = runtime.create(runtime.epoch(), temporary, { 0, 0, 2 }, actor);
            auto edited = baseline;
            edited.push_back({ temporary, picked, { 0, 0, 2 } });
            if (!runtime.alive(second) || runtime.alive(first) || runtime.snapshot() != edited ||
                    play.cancel(first.epoch) || !play.active() || play.source_revision() != author->revision() ||
                    runtime.epoch() != second.epoch || runtime.find(picked) != actor || runtime.find(temporary) != second ||
                    !runtime.alive(second) || runtime.snapshot() != edited || !unchanged(*author) ||
                    !play.cancel(second.epoch) || !closed() || runtime.alive(second) || !unchanged(*author)) {
                return false;
            }
        }
        const auto reopened = decode_authoring(saved.image, saved.field_limit);
        return reopened && unchanged(*reopened) && reopened->current().activation_snapshot() == baseline &&
                reopened->current().id(cooked_scene_cases::actor) == picked;
        """,
    )
    dispatch = body(source, "inline bool run_play_restart_cases()")
    if dispatch != compact("return egp::native_world_test::play_restart_cases::stale_cancel_preserves_edited_restart();"):
        raise AssertionError("fixture entry must return the restart result")


class PlayRestartCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def require_rejected(self, mutations):
        check_restart(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    check_restart(self.source.replace(needle, compact(replacement), 1))

    def test_restarts_clean_before_making_a_distinct_edit(self):
        self.require_rejected((
            (" || !play.cancel(first.epoch)", ""),
            ("runtime.epoch() == first.epoch ||", ""),
            ("runtime.snapshot() != baseline || runtime.find(temporary) != Handle{}", "false"),
            ("runtime.create(runtime.epoch(), temporary, { 0, 0, 2 }, actor)",
             "runtime.create(runtime.epoch(), temporary, { 1, 0, 0 }, actor)"),
            ("edited.push_back({ temporary, picked, { 0, 0, 2 } });", ""),
        ))

    def test_refuses_the_old_epoch_after_the_second_edit(self):
        stale = "play.cancel(first.epoch) || !play.active()"
        creation = "const auto second = runtime.create(runtime.epoch(), temporary, { 0, 0, 2 }, actor);"
        self.require_rejected((
            (stale, "!play.active()"),
            (stale, "!play.cancel(first.epoch) || !play.active()"),
            (stale, "play.cancel(second.epoch) || !play.active()"),
            (f"{creation} auto edited = baseline; edited.push_back({{ temporary, picked, {{ 0, 0, 2 }} }}); "
             f"if (!runtime.alive(second) || runtime.alive(first) || runtime.snapshot() != edited || {stale}",
             f"if (play.cancel(first.epoch)) {{ return false; }} {creation} "
             "auto edited = baseline; edited.push_back({ temporary, picked, { 0, 0, 2 } }); "
             "if (!runtime.alive(second) || runtime.alive(first) || runtime.snapshot() != edited || !play.active()"),
        ))

    def test_preserves_the_edited_runtime_on_refusal(self):
        self.require_rejected((
            ("!play.active() || play.source_revision() != author->revision() ||", "!play.active() ||"),
            ("runtime.epoch() != second.epoch ||", ""),
            ("runtime.find(picked) != actor ||", ""),
            ("runtime.find(temporary) != second ||", ""),
            ("!runtime.alive(second) || runtime.snapshot() != edited || !unchanged(*author) ||",
             "runtime.snapshot() != edited || !unchanged(*author) ||"),
            ("!runtime.alive(second) || runtime.snapshot() != edited || !unchanged(*author) ||",
             "!runtime.alive(second) || !unchanged(*author) ||"),
        ))

    def test_discards_and_reopens_the_same_saved_authoring(self):
        self.require_rejected((
            ("!play.cancel(second.epoch) || !closed() || runtime.alive(second)", "!play.cancel(second.epoch)"),
            ("&& runtime.snapshot().empty()", ""),
            ("authoring_image_cases::same_image(*image, original) &&", ""),
            ("authoring_image_cases::same_image(saved.image, original) &&", ""),
            ("entry->matches(issued, *roles) &&", ""),
            (" && reopened->current().activation_snapshot() == baseline", ""),
            (" && reopened->current().id(cooked_scene_cases::actor) == picked", ""),
            ("const auto reopened = decode_authoring", "return true; const auto reopened = decode_authoring"),
            ("return egp::native_world_test::play_restart_cases::stale_cancel_preserves_edited_restart();",
             "return true;"),
        ))


if __name__ == "__main__":
    unittest.main()
