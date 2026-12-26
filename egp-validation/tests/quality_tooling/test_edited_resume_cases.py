"""Focused source controls for the edited dormant generation in References."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED, body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
CASE = "inline bool edited_dormant_generation()"
WRAPPER = "inline bool run_edited_resume_cases()"
NAMESPACE = "egp::native_world_test::edited_resume_cases"


def checked(expression):
    # Match a rejecting guard, without tying the contract to its diagnostic.
    return f'if (!check({expression}, "")) {{ return false; }}'


class EditedResumeCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (FIXTURES / "edited_resume_cases.h").read_text(encoding="utf-8")
        cls.roles = (FIXTURES / "scene_role_record_cases.h").read_text(encoding="utf-8")

    def controls(self, verify, *mutations):
        def inspect(text):
            code = re.sub(QUOTED, '""', compact(text))
            self.assertNotIn("returntrue;", code)
            self.assertNotRegex(code, r"#(?:if|else|elif)")
            verify(code)

        inspect(self.source)
        for old, new in mutations:
            with self.subTest(remove=old, substitute=new):
                self.assertEqual(self.source.count(old), 1)
                with self.assertRaises(AssertionError):
                    inspect(self.source.replace(old, new, 1))

    def test_independent_eighth_wrapper(self):
        def verify(code):
            self.assertEqual(code.count(compact(CASE)), 1)
            self.assertEqual(code.count(compact(WRAPPER)), 1)
            self.assertIn(compact(CASE), body(code, f"namespace {NAMESPACE}"))
            self.assertEqual(body(code, WRAPPER), f"return{NAMESPACE}::edited_dormant_generation();")

        self.controls(verify,
                      ("return egp::native_world_test::edited_resume_cases::edited_dormant_generation();",
                       "return run_resume_publication_cases();"),
                      ("::edited_dormant_generation();", "::edited_dormant_generation() || true;"),
                      ("namespace egp::native_world_test::edited_resume_cases {", "namespace other {"))

    def test_edit_then_qualified_unload_then_later_edit(self):
        require_order(compact(self.roles), "Instance instance{9}", "Vec3 edited{0,4,0}",
                      "draft.explicit_value(local) == edited", "player.object, game.object, {0,3,0}",
                      "Property{local, std::nullopt, edited}")

        def verify(code):
            require_order(body(code, CASE),
                          "constexpr Cell cell{1}; constexpr Instance other{10};",
                          "constexpr Vec3 saved_local{1,5,0}; constexpr Vec3 later{-2,6,1};",
                          "const Snapshot expected{{19,71,saved_local},{71,0,{2,0,0}}};",
                          "const std::vector<StableId> reserved{19,71};",
                          "auto clock = FixedStep::from_completed(10,1,7);",
                          "const auto record = roles::author();",
                          "const auto image = record ? make_authoring_image(*record) : std::nullopt;",
                          checked("clock && types.freeze() && image && roles::roles_match(image->scene,{})"),
                          "{ auto source = decode_authoring(*image);",
                          checked("""source && roles::membership(source->current()) &&
                              source->commit(source->revision(), {Property{roles::local,roles::edited,saved_local}}) &&
                              source->current().activation_snapshot() == expected &&
                              roles::roles_match(source->current().scene(),{})"""),
                          "AuthoringPublisher first(*source,levels);",
                          "const auto reference = capture_authoring_reference(source->current(),roles::player);",
                          "issued = first.prepare({cell});",
                          checked("reference && reference->id == 19 && issued && first.publish(issued) && levels.world()"),
                          "original = levels.world()->find(19);",
                          "const auto receipt = first.resolve(*source,levels,issued);",
                          "const auto view = receipt ? observe_authoring_availability(*receipt,*reference) : std::nullopt;",
                          checked("""view && resolve_authoring_reference(*source,*reference,*view) == ReferenceDecision::Resolved &&
                              levels.world()->alive(original) && levels.world()->snapshot() == expected"""),
                          checked("""levels.deactivate_for_resume(cell) && !levels.world()->alive(original) &&
                              levels.world()->size() == 0 && levels.world()->retired_ids() == reserved"""),
                          "const auto receipt = first.resolve(*source,levels,issued); const auto proof = levels.capture_resume();",
                          checked("receipt && !observe_authoring_availability(*receipt,*reference) && proof && proof->tick() == 7"),
                          "saved.emplace(*proof);",
                          checked("""source->commit(source->revision(), {Property{roles::local,saved_local,later}}) &&
                              source->current().explicit_value(roles::local) == later && !first.resolve(*source,levels,issued)"""))

        self.controls(verify,
                      ("saved_local{ 1, 5, 0 }", "saved_local{ 0, 4, 0 }"),
                      ("later{ -2, 6, 1 }", "later{ 1, 5, 0 }"),
                      ("Property{ roles::local, roles::edited, saved_local }", "Property{ roles::local, std::nullopt, saved_local }"),
                      ("levels.deactivate_for_resume(cell)", "levels.cells()->deactivate(cell)"),
                      ("deactivate_for_resume(cell) && !levels.world()->alive(original)", "deactivate_for_resume(cell)"),
                      ("!observe_authoring_availability(*receipt, *reference)", "true"),
                      ("saved.emplace(*proof);", "/* saved.emplace(*proof); */"),
                      ("== later && !first.resolve(*source, levels, issued)", "== later"),
                      ("roles::local, saved_local, later", "roles::local, saved_local, saved_local"))

    def test_replacement_and_donor_lifetime(self):
        def verify(code):
            run = body(code, CASE)
            require_order(run, "Scene scene = image->scene; scene.instance = other;",
                          "for (auto &node : scene.roles->nodes) { node.key.scene = other; }",
                          "const Key player{other,{},roles::player.object}; const Key game{other,{},roles::game.object};",
                          "auto draft = Draft::rehydrate(std::move(scene),{{player,19},{game,71}},{},100);",
                          "History replacement(std::move(*draft)); LevelTransition levels(types,*clock);",
                          "AuthoringPublisher next(replacement,levels);",
                          "const auto target = capture_authoring_reference(replacement.current(),player);")
            donor = body(run, "LevelTransition::Ticket successor = 0;")
            self.assertTrue(donor.startswith(compact("auto source = decode_authoring(*image);")))
            require_order(donor, "saved.emplace(*proof);", "explicit_value(roles::local) == later",
                          "successor = next.prepare({cell});",
                          checked("""target && target->id == 19 && successor && successor != issued && next.publish(successor) &&
                              levels.instance() == other && levels.world() && !first.resolve(*source,levels,issued)"""))
            require_order(run, "{" + donor + "} const auto peer = levels.world()->find(19);",
                          "const auto peer_image = levels.capture();",
                          """const auto peer_resolves = [&]() {
                              const auto receipt = next.resolve(replacement,levels,successor);
                              const auto view = receipt ? observe_authoring_availability(*receipt,*target) : std::nullopt;
                              return view && resolve_authoring_reference(replacement,*target,*view) == ReferenceDecision::Resolved;
                          };""",
                          checked("""peer_image && peer_resolves() && levels.world()->alive(peer) && !levels.world()->alive(original) &&
                              levels.world()->local_position(peer) == Vec3{0,3,0}"""),
                          "LevelTransition resumed(types,*clock);")

        self.controls(verify,
                      ("node.key.scene = other;", ""),
                      ("auto source = decode_authoring(*image);", "auto source = decode_authoring(*other_image);"),
                      ("{ player, 19 }", "{ player, 20 }"),
                      ("next.publish(successor)", "true"),
                      ("levels.instance() == other", "true"),
                      ("const auto peer_image = levels.capture();", "const auto peer_image = std::nullopt;"),
                      ("next.resolve(replacement, levels, successor)", "std::nullopt"),
                      ("local_position(peer) == Vec3{ 0, 3, 0 }", "local_position(peer) == saved_local"))

    def test_recovered_value_authority_and_peer_isolation(self):
        def verify(code):
            run = body(code, CASE)
            require_order(run, "AuthoringPublisher observer(replacement,resumed);",
                          "const auto ticket = resumed.prepare_resume(*saved); saved.reset();",
                          checked("""ticket && ticket != issued && ticket != successor && !resumed.world() && resumed.publish(ticket) &&
                              resumed.instance() == roles::instance && resumed.world() && resumed.cells() && resumed.cells()->valid() &&
                              !resumed.cells()->active(cell) && resumed.world()->size() == 0 && resumed.world()->retired_ids() == reserved"""),
                          "const auto reload = resumed.cells()->prepare(cell);",
                          checked("reload && resumed.cells()->activate(reload) && !resumed.cells()->activate(reload)"),
                          "auto matching = decode_authoring(*image);",
                          "const Property replay{roles::local,roles::edited,saved_local};",
                          checked("""matching && matching->commit(matching->revision(), {replay}) &&
                              matching->current().scene().instance == resumed.instance() &&
                              matching->current().id(roles::player) == 19 && matching->current().activation_snapshot() == expected &&
                              resumed.world()->epoch() == ticket"""),
                          "AuthoringPublisher unissued(*matching,resumed);" +
                          checked("!unissued.resolve(*matching,resumed,ticket)"),
                          "const auto member = resumed.cells()->member(19); const auto child = resumed.world()->find(19);",
                          """return check(member && member->owner == roles::instance && member->placed_root == 71 && member->cell == cell &&
                              resumed.world()->alive(child) && resumed.world()->snapshot() == expected &&
                              resumed.world()->world_position(child) == Vec3{3,5,0} && resumed.world()->retired_ids().empty() &&
                              !resumed.world()->alive(original) && !resumed.world()->alive(peer) && !levels.world()->alive(child) &&
                              !next.resolve(replacement,resumed,successor) && !observer.resolve(replacement,resumed,ticket) &&
                              levels.world()->find(19) == peer && levels.world()->alive(peer) && levels.capture() == peer_image && peer_resolves() &&
                              clock->begun() == 7 && clock->completed() == 7, "");""")

        self.controls(verify,
                      ("saved.reset();", ""),
                      ("!resumed.world() && resumed.publish(ticket)", "true"),
                      ("!resumed.cells()->activate(reload)", "true"),
                      ("auto matching = decode_authoring(*image);", "auto matching = nullptr;"),
                      ("matching->commit(matching->revision(), { replay })", "true"),
                      ("matching->current().scene().instance == resumed.instance()", "true"),
                      ("matching->current().activation_snapshot() == expected", "true"),
                      ("resumed.world()->epoch() == ticket", "true"),
                      ("AuthoringPublisher unissued(*matching, resumed);", "AuthoringPublisher unissued(replacement, resumed);"),
                      ("!unissued.resolve(*matching, resumed, ticket)", "true"),
                      ("levels.world()->find(19) == peer && ", ""),
                      ("member->placed_root == 71", "true"),
                      ("resumed.world()->snapshot() == expected", "true"),
                      ("Vec3{ 3, 5, 0 }", "later"),
                      ("!resumed.world()->alive(original)", "true"),
                      ("!resumed.world()->alive(peer)", "true"),
                      ("!levels.world()->alive(child)", "true"),
                      ("!next.resolve(replacement, resumed, successor)", "true"),
                      ("!observer.resolve(replacement, resumed, ticket)", "true"),
                      ("levels.capture() == peer_image", "true"),
                      ("== peer_image && peer_resolves()", "== peer_image"))


if __name__ == "__main__":
    unittest.main()
