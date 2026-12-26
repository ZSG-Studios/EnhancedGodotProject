"""Verify the authored scene-role goldens and fixture assertions from C++ source."""

from pathlib import Path
import re
import unittest


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/scene_role_writer_cases.h"
DEFINITIONS = (
    '"scene":{"entry":{"doc":31,"revision":4},"instance":9,"definitions":['
    '{"pin":{"doc":31,"revision":4},"nodes":['
    '{"id":40,"local":{"x":2,"y":0,"z":0},"label":"Game"},'
    '{"id":7,"parent":40,"local":{"x":0,"y":3,"z":0},"label":"Player"}],"placements":[]}]'
)
ROLES = (
    '"roles":{"nodes":['
    '{"key":{"scene":9,"path":[],"object":40},"identity":"root","role":1},'
    '{"key":{"scene":9,"path":[],"object":7},"identity":"actor","role":2,"behavior_tree":"tree"}],'
    '"trees":[{"identity":"tree","root_task":"seq","child_ids":["leaf"],"override_names":["z","a"]}],'
    '"sequences":[{"identity":"seq","child_ids":["leaf"],"override_names":["step"]},'
    '{"identity":"leaf","child_ids":[],"override_names":[]}]}'
)
BINDINGS = (
    '"revision":1,"high_water":100,"bindings":['
    '{"key":{"scene":9,"path":[],"object":7},"id":19},'
    '{"key":{"scene":9,"path":[],"object":40},"id":71}],"overrides":[],"retained":[]}'
)
EXPECTED = {
    "v1": '{"version":1,' + DEFINITIONS + "}," + BINDINGS,
    "v2": '{"version":2,' + DEFINITIONS + "," + ROLES + "}," + BINDINGS,
}
RAW_LITERAL = r'R"\((.*?)\)"'
CPP_TEXT = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')


def compact(source):
    code = CPP_TEXT.sub(lambda match: match[0] if match[0].startswith('"') else "", source)
    return re.sub(r"\s+", "", code)


class SceneRoleWriterFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def block(self, source, declaration):
        blocks = re.findall(rf"(?ms)^{re.escape(declaration)}\s*\{{(.*?)^\}}", source)
        self.assertEqual(len(blocks), 1, declaration)
        return compact(blocks[0])

    def assert_goldens(self, source):
        for name, expected in EXPECTED.items():
            assignments = re.findall(rf"(?ms)^inline constexpr std::string_view {name}\s*=\s*(.*?);", source)
            self.assertEqual(len(assignments), 1, name)
            self.assertRegex(assignments[0], rf"(?s)\A(?:{RAW_LITERAL}\s*)+\Z")
            self.assertEqual("".join(re.findall(RAW_LITERAL, assignments[0], re.S)), expected, name)

    def assert_authored_order(self, source):
        self.assertEqual(self.block(source, "inline SceneRoles graph()"), compact("""
            return {
                { { root, "root", SceneNodeRole::scene_root, {} },
                  { player, "actor", SceneNodeRole::behavior_player, SceneTreeId{ "tree" } } },
                { { { "tree" }, { "seq" }, { "leaf" }, { "z", "a" } } },
                { { { "seq" }, { "leaf" }, { "step" } }, { { "leaf" }, {}, {} } },
            };
        """))

    def assert_positive_paths(self, source):
        project = self.block(source, "inline std::optional<AuthoringImage> project(std::optional<SceneRoles> roles)")
        self.assertIn("},std::move(roles)};", project)
        self.assertIn("Draft::rehydrate(std::move(scene),{{root,71},{player,19}},{},100);", project)
        self.assertIn("if(!draft){return{};}returnencode_authoring(History(std::move(*draft)));", project)
        run = self.block(source, "inline bool run()")
        self.assertTrue(run.startswith(compact(r"""
            const auto legacy = project(std::nullopt);
            const auto current = project(graph());
            if (!check(legacy && current, "project both valid authored scenes")) { return false; }
            const auto old_text = write_authoring_json(*legacy);
            const auto text = write_authoring_json(*current);
        """)))
        self.assertRegex(
            run,
            r'if\(!check\(old_text&&\*old_text==v1&&old_text->find\('
            r'"\\"roles\\""\)==std::string::npos,[^;]+\|\|'
            r'!check\(text&&\*text==v2,[^;]+\)\)\{returnfalse;\}',
        )

    def assert_refusal_paths(self, source):
        run = self.block(source, "inline bool run()")
        boundary = compact("""
            auto dangling = graph();
            dangling.nodes.back().behavior_tree = SceneTreeId{ "missing" };
            auto wrong_kind = graph();
            wrong_kind.trees.front().root_task = SceneSequenceId{ "tree" };
            if (!check(!project(dangling), "reject missing player tree before writing") ||
                !check(!project(wrong_kind), "reject tree as sequence before writing")) {
                return false;
            }
            const auto refuses = [&](auto change, const char *description) {
                auto bad = *current;
                change(bad);
                return check(!write_authoring_json(bad), description);
            };
        """)
        self.assertIn(boundary, run)
        mutations = (
            'bad.version=1;', 'bad.version=3;', 'bad.scene.roles.reset();',
            'bad.scene.roles.emplace();', 'bad.scene.roles->nodes.clear();',
            'bad.scene.definitions.front().nodes.front().local.x=std::numeric_limits<double>::infinity();',
        )
        chain = r"\|\|".join(r'!refuses\(\[\]\(auto&bad\)\{' + re.escape(mutation) +
                              r'\},"[^"]+"\)' for mutation in mutations)
        self.assertRegex(run, r"if\(" + chain + r"\)\{returnfalse;\}")
        self.assertTrue(run.endswith('check(write_authoring_json(*legacy)==old_text&&'
                                     'write_authoring_json(*current)==text,"repeatbothvalidoutputsafterrefusals");'))
        self.assertTrue(self.block(source, "inline bool check(bool ok, const char *description)").endswith("returnok;"))
        self.assertEqual(self.block(source, "inline bool run_scene_role_writer_cases()"),
                         "returnegp::native_world_test::scene_role_writer_cases::run();")

    def rejects(self, check, mutations):
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                self.assertEqual(self.source.count(before), 1, "mutation must change one source location")
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    check(self.source.replace(before, after, 1))

    def test_distinct_independent_v1_and_v2_literals(self):
        self.assert_goldens(self.source)
        self.rejects(self.assert_goldens, (
            ('inline constexpr std::string_view v1 =', 'inline constexpr auto v1 ='),
            ('R"({"version":1,', 'R"({"version":2,'),
            ('R"("roles":{"nodes":[)"', 'R"("roles":{"trees":[)"'),
            ('"role":1}', '"role":1,"behavior_tree":null}'),
            ('"override_names":["z","a"]', '"override_names":["a","z"]'),
            ('"identity":"leaf","child_ids":[],"override_names":[]', '"identity":"leaf","child_ids":[]'),
            ('R"({"version":2,', 'write_authoring_json(*current) + R"({"version":2,'),
        ))

    def test_typed_role_rows_keep_the_independent_authored_order(self):
        self.assert_authored_order(self.source)
        self.rejects(self.assert_authored_order, (
            ('{ "z", "a" }', '{ "a", "z" }'),
            ('{ { "seq" }, { "leaf" }, { "step" } }, { { "leaf" }, {}, {} }',
             '{ { "leaf" }, {}, {} }, { { "seq" }, { "leaf" }, { "step" } }'),
            ('SceneNodeRole::scene_root, {}', 'SceneNodeRole::scene_root, SceneTreeId{ "tree" }'),
        ))

    def test_both_authored_images_must_match_their_goldens(self):
        self.assert_positive_paths(self.source)
        self.rejects(self.assert_positive_paths, (
            ("project(std::nullopt)", "project(graph())"),
            ("const auto current = project(graph());", "const auto current = legacy;"),
            ("*old_text == v1", "*old_text == *old_text"),
            ("*text == v2", "*text == *write_authoring_json(*current)"),
            (' && old_text->find("\\"roles\\"") == std::string::npos', ""),
            ("std::move(roles)", "std::nullopt"),
        ))

    def test_wrong_envelopes_and_projection_failures_propagate(self):
        self.assert_refusal_paths(self.source)
        self.rejects(self.assert_refusal_paths, (
            ("!project(dangling)", "true"),
            ('SceneSequenceId{ "tree" }', 'SceneSequenceId{ "seq" }'),
            ("!write_authoring_json(bad)", "true"),
            ("auto bad = *current;", "auto bad = *legacy;"),
            ("bad.version = 1;", "bad.version = 2;"),
            ("bad.version = 3;", "bad.version = 2;"),
            ("bad.scene.roles.reset();", "bad.scene.roles = graph();"),
            ("bad.scene.roles.emplace();", "bad.scene.roles = graph();"),
            ("bad.scene.roles->nodes.clear();", "bad.scene.roles->nodes.reserve(2);"),
            ('}, "v2 without roles") ||', '}, "v2 without roles") &&'),
            ("write_authoring_json(*current) == text,", "true,"),
            ("return ok;", "return true;"),
            ("return egp::native_world_test::scene_role_writer_cases::run();", "return true;"),
        ))


if __name__ == "__main__":
    unittest.main()
