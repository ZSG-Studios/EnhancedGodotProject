"""Source and mutation controls for the resumed publication fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/resume_publication_cases.h"
CASE = "inline bool resumed_epoch_provenance()"


class ResumePublicationCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations):
        original = compact(self.source)
        check(body(original, CASE))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                changed = compact(self.source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(body(changed, CASE))

    def test_active_resume_refusal_preserves_issued_resolution(self):
        def check(run):
            require_order(run, """
                auto clock = FixedStep::from_completed(10, 1, 7);
            """, """
                History host{Draft(fixture::fixture_scene(), fixture::west_root)};
                const auto revision = host.revision();
                const Key key{fixture::instance, {Placement{1}}, Object{2}};
                const auto target = capture_authoring_reference(host.current(), key);
                LevelTransition levels(types, *clock);
                AuthoringPublisher publisher(host, levels);
                const auto issued = publisher.prepare({fixture::west});
                if (!fixture::check(target && target->id == fixture::west_child && issued && publisher.publish(issued) &&
                        levels.world() && levels.world()->epoch() == issued,
                        "issue west through the authoring coordinator")) { return false; }
                const auto resolves = [&](const AuthoringPublisher &owner, LevelTransition &destination, LevelTransition::Ticket ticket) {
                    const auto receipt = owner.resolve(host, destination, ticket);
                    if (!receipt || receipt->ticket != ticket || receipt->revision != revision) { return false; }
                    const auto view = observe_authoring_availability(*receipt, *target);
                    return view && resolve_authoring_reference(host, *target, *view) == ReferenceDecision::Resolved;
                };
                const auto original = levels.world()->find(target->id);
                const auto saved = levels.capture_resume();
                const auto image = levels.capture();
                const auto unchanged = [&]() {
                    return levels.world() && levels.world()->alive(original) && levels.capture() == image &&
                        resolves(publisher, levels, issued);
                };
                if (!fixture::check(saved && image && saved->tick() == 7 && unchanged() &&
                        !levels.prepare_resume(*saved) && unchanged(),
                        "active resume refusal preserves the original handle and issued reference")) { return false; }
            """)

        self.assert_controls(check, ("target->id == fixture::west_child", "true"),
                             ("publisher.publish(issued)", "true"),
                             ("receipt->revision != revision", "false"),
                             ("resolve_authoring_reference(host, *target, *view) == ReferenceDecision::Resolved", "true"),
                             ("levels.world()->alive(original) && levels.capture() == image", "levels.capture() == image"),
                             ("resolves(publisher, levels, issued);", "true;"),
                             ("!levels.prepare_resume(*saved) && unchanged()", "!levels.prepare_resume(*saved)"),
                             ("!levels.prepare_resume(*saved)", "true"))

    def test_cancel_keeps_old_authority_until_direct_replacement(self):
        def check(run):
            require_order(run, """
                const auto cancelled = levels.prepare(host.current(), {fixture::west});
                if (!fixture::check(cancelled && cancelled != issued && unchanged() &&
                        !publisher.resolve(host, levels, cancelled) && levels.cancel(cancelled) && unchanged() &&
                        !levels.publish(cancelled) && unchanged(),
                        "ordinary preparation and cancellation leave the issued owner intact")) { return false; }
                const auto replacement = levels.prepare(host.current(), {fixture::west});
                if (!fixture::check(replacement && replacement != cancelled && replacement != issued && levels.publish(replacement) &&
                        levels.world() && levels.cells() && levels.components() && levels.cells()->valid() &&
                        levels.world()->epoch() == replacement && levels.capture() == image &&
                        !levels.world()->alive(original) && levels.world()->alive(levels.world()->find(target->id)) &&
                        !publisher.resolve(host, levels, issued) && !publisher.resolve(host, levels, replacement),
                        "direct replacement preserves the authored ID but invalidates the handle and publication")) { return false; }
                const auto replaced = levels.world()->find(target->id);
            """)

        self.assert_controls(check, ("!publisher.resolve(host, levels, cancelled)", "true"),
                             ("levels.cancel(cancelled) && unchanged()", "levels.cancel(cancelled)"),
                             ("!levels.publish(cancelled) && unchanged()", "!levels.publish(cancelled)"),
                             ("levels.world()->epoch() == replacement", "true"),
                             ("!levels.world()->alive(original)", "true"),
                             ("!publisher.resolve(host, levels, issued)", "true"),
                             ("!publisher.resolve(host, levels, replacement)", "true"))

    def test_fresh_resume_requires_independent_explicit_publication(self):
        def check(run):
            self.assertTrue(run.endswith(compact("""
                LevelTransition resumed(types, *clock);
                AuthoringPublisher fresh(host, resumed);
                const auto hidden = [&]() {
                    return !resumed.world() && !resumed.cells() && !resumed.components() && !resumed.capture();
                };
                const auto abandoned = resumed.prepare_resume(*saved);
                if (!fixture::check(abandoned && hidden() && !fresh.resolve(host, resumed, abandoned) &&
                        resumed.cancel(abandoned) && hidden() && !resumed.publish(abandoned) && hidden(),
                        "cancelled resume exposes neither a level nor an authoring receipt")) { return false; }
                const auto restored = resumed.prepare_resume(*saved);
                if (!fixture::check(restored && restored != abandoned && restored != replacement && restored != issued &&
                        hidden() && !resumed.publish(abandoned) && hidden() && resumed.publish(restored) &&
                        resumed.world() && resumed.cells() && resumed.components() && resumed.cells()->valid() &&
                        resumed.world()->epoch() == restored && resumed.capture() == image &&
                        fixture::owns(*resumed.cells(), target->id, fixture::west_root, fixture::west) &&
                        !resumed.world()->alive(original) && !resumed.world()->alive(replaced) &&
                        levels.world()->alive(replaced) && !publisher.resolve(host, resumed, issued) &&
                        !fresh.resolve(host, resumed, issued) && !fresh.resolve(host, resumed, restored),
                        "fresh resumed residency cannot inherit either prior handle or issue an authoring receipt")) { return false; }
                const auto child = resumed.world()->find(target->id);
                if (!fixture::check(resumed.world()->alive(child) && !levels.world()->alive(child),
                        "the same stable child has a handle local to its resumed World")) { return false; }
                const auto authorized = fresh.prepare({fixture::west});
                return fixture::check(authorized && authorized != restored && !fresh.resolve(host, resumed, authorized) &&
                        fresh.publish(authorized) && resolves(fresh, resumed, authorized) &&
                        !fresh.resolve(host, resumed, restored) && !resumed.world()->alive(child) &&
                        host.revision() == revision && clock->begun() == 7 && clock->completed() == 7,
                        "only an explicit authoring publication resolves the child at the unchanged revision and tick");
            """)))

        self.assert_controls(check, ("resumed.cancel(abandoned) && hidden()", "resumed.cancel(abandoned)"),
                             ("resumed.world()->epoch() == restored", "true"),
                             ("hidden() && !resumed.publish(abandoned) && hidden() && resumed.publish(restored)",
                              "hidden() && resumed.publish(restored)"),
                             ("!resumed.world()->alive(original) && !resumed.world()->alive(replaced)", "true"),
                             ("!levels.world()->alive(child)", "true"),
                             ("!publisher.resolve(host, resumed, issued)", "true"),
                             ("!fresh.resolve(host, resumed, issued)", "true"),
                             ("!fresh.resolve(host, resumed, restored),", "true,"),
                             ("fresh.publish(authorized) && resolves(fresh, resumed, authorized)", "true"),
                             ("!resumed.world()->alive(child)", "true"),
                             ("host.revision() == revision && clock->begun() == 7 && clock->completed() == 7", "true"))


if __name__ == "__main__":
    unittest.main()
