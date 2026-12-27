"""Offline routing checks. Model the proposed include without loading xmake."""

from itertools import product
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
JOLT = "EGP_NATIVE_JOLT_SMOKE_ONLY"
WORLD = "EGP_NATIVE_WORLD_ONLY"
PROFILES = "EGP_NATIVE_PROFILES_ONLY"
HEAVY = "EGP_ALLOW_HEAVY_JOLT_BUILD"
SMOKE = "egp-tools/xmake/native_jolt_smoke.lua"
BRANCH = f'''if os.getenv("{JOLT}") == "1" then
    includes("{SMOKE}")
    return
end'''
START = 'set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")'
END = 'add_rules("egp.pathmap")'

CHOICE = "EGP_NATIVE_SCALAR_CHOICE_ONLY"
CHOICE_FRAGMENT = "egp-tools/xmake/native_guest_scalar_choice.lua"
CHOICE_BRANCH = '''local scalar_choice_only = os.getenv("EGP_NATIVE_SCALAR_CHOICE_ONLY")
if scalar_choice_only ~= nil then
    if scalar_choice_only ~= "1" then
        raise("EGP_NATIVE_SCALAR_CHOICE_ONLY must be 1 when set")
    end
    if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1"
        or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1"
        or os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then
        raise("Select one isolated graph")
    end
    includes("egp-tools/xmake/native_guest_scalar_choice.lua")
    return
end'''


def strip_optional_scalar_choice_prefix(body: str) -> tuple[str, str]:
    """Return (exact_prefix_or_empty, stripped_tail), else raise ValueError.

    Input is the selector window after START and before END. Only Lua line
    comments and surrounding whitespace may vary. No Lua graph is evaluated.
    Reject choice tokens anywhere except one exact first prefix. Callers must
    continue validating ALL remaining prior routes, not discard the tail.
    """
    body = re.sub(r"--[^\n]*", "", body).strip()
    prefix = CHOICE_BRANCH if body.startswith(CHOICE_BRANCH) else ""
    tail = body[len(prefix):].strip()
    for token in (CHOICE, "scalar_choice_only", "native_guest_scalar_choice", "egp-guest-scalar-choice"):
        if token in tail:
            raise ValueError("unexpected or malformed optional choice prefix")
    return prefix, tail

PRE_PUMP_WORLD_SUFFIXES = (
    "extended", "systems", "runtime", "session", "dedicated", "authoring", "continuity",
    "transition", "editor_input", "mutations", "observers", "component_features", "component_switches",
    "authoring_storage", "dedicated_lifecycle", "roundtrip", "tags", "prefab", "parity", "runtime_tags",
    "authoring_edits", "references", "discard", "record", "scene_roles",
)
PUMP_SUFFIX = "session_pump"
PUMP_FRAGMENT = "egp-tools/xmake/native_world_session_pump.lua"
PUMP_TARGET = "egp-world-session-pump"
PUMP_SLOT = PRE_PUMP_WORLD_SUFFIXES.index("transition") + 1
PRE_OBSERVER_WORLD_SUFFIXES = (
    *PRE_PUMP_WORLD_SUFFIXES[:PUMP_SLOT], PUMP_SUFFIX, *PRE_PUMP_WORLD_SUFFIXES[PUMP_SLOT:],
)
OBSERVER_SUFFIX = "session_observer"
OBSERVER_FRAGMENT = "egp-tools/xmake/native_world_session_observer.lua"
OBSERVER_TARGET = "egp-world-session-observer"
OBSERVER_SLOT = PRE_OBSERVER_WORLD_SUFFIXES.index("observers") + 1
WORLD_SUFFIXES = (
    *PRE_OBSERVER_WORLD_SUFFIXES[:OBSERVER_SLOT], OBSERVER_SUFFIX,
    *PRE_OBSERVER_WORLD_SUFFIXES[OBSERVER_SLOT:],
)
WORLD_INCLUDES = ("egp-tools/xmake/native_world.lua",) + tuple(
    f"egp-tools/xmake/native_world_{suffix}.lua" for suffix in WORLD_SUFFIXES
)
WORLD_TARGETS = ("egp-world", "egp-world-headless") + tuple(
    f"egp-world-{suffix.replace('_', '-')}" for suffix in WORLD_SUFFIXES
)


def source(relative):
    return re.sub(r"--[^\n]*", "", (ROOT / relative).read_text(encoding="utf-8"))


def routes(root):
    """Accept either today's unregistered root or the exact future top-level branch."""
    before, body = root.split(START)
    body, after = body.split(END)
    if OBSERVER_FRAGMENT in before + after:
        raise ValueError("Session Observer include outside routing window")
    body = body.strip()
    prefix, body = strip_optional_scalar_choice_prefix(body)
    for token in (CHOICE, "scalar_choice_only", "native_guest_scalar_choice"):
        if token in before + after:
            raise ValueError("choice selector outside routing window")
    legacy = body.removeprefix(BRANCH).strip()
    for token in (JOLT, HEAVY, "native_jolt_smoke", "egp-jolt-smoke"):
        if token in before + legacy + after:
            raise ValueError("unexpected smoke selector outside its exclusive branch")
    return prefix + "\n" + legacy, prefix + "\n" + BRANCH + "\n" + legacy


def select(body, fragment, env):
    """Interpret only the literal routing statements up to the product boundary."""
    prefix, body = strip_optional_scalar_choice_prefix(body)
    if prefix and env.get(CHOICE) is not None:
        if env[CHOICE] != "1":
            return ("invalid_choice",)
        if any(env.get(key) == "1" for key in (JOLT, WORLD, PROFILES)):
            return ("conflict",)
        return (CHOICE_FRAGMENT,)
    active = [True]
    includes = []
    for line in map(str.strip, body.splitlines()):
        if not line:
            continue
        condition = re.fullmatch(r'if os\.getenv\("(\w+)"\) == "1" then', line)
        include = re.fullmatch(r'includes\("([^"]+)"\)', line)
        if condition:
            active.append(active[-1] and env.get(condition[1]) == "1")
        elif line == "end":
            active.pop()
        elif not active[-1]:
            continue
        elif line == "return":
            return tuple(includes)
        elif line == 'raise("Select one isolated graph")':
            return ("conflict", *includes)
        elif include:
            if include[1] == SMOKE:
                # Check the real fragment guard before modeling its target declaration.
                guard = fragment.split("local root =", 1)[0].strip()
                if guard != f'''if os.getenv("{JOLT}") ~= "1" then return end
if os.getenv("{WORLD}") == "1" or os.getenv("{PROFILES}") == "1" then
    raise("Jolt smoke requires a separate standalone graph")
end''':
                    raise ValueError("unexpected smoke guard")
                if env.get(JOLT) != "1":
                    continue
                if env.get(WORLD) == "1" or env.get(PROFILES) == "1":
                    return ("conflict", *includes)
            includes.append(include[1])
        else:
            raise ValueError(f"unknown selector statement: {line}")
    return ("product", *includes)


class NativeJoltSelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = source("xmake.lua")
        cls.fragment = source(SMOKE)
        cls.legacy, cls.proposed = routes(cls.root)

    def assert_world_targets(self, body):
        includes = select(body, self.fragment, {WORLD: "1"})
        self.assertEqual(includes, WORLD_INCLUDES, "ordinary World include order")
        declarations = tuple(
            name for path in includes for name in re.findall(r'(?m)^target\("([^"]+)"\)', source(path))
        )
        self.assertEqual(declarations, WORLD_TARGETS, "ordinary World target order")
        self.assertEqual(len(includes), 28)
        self.assertEqual(len(set(includes)), 28)
        self.assertEqual(len(declarations), 29)
        self.assertEqual(len(set(declarations)), 29)

    def test_actual_old_branch_bytes_and_optional_prefix(self):
        prefix, tail = strip_optional_scalar_choice_prefix(self.root.split(START)[1].split(END)[0])
        self.assertEqual(prefix, CHOICE_BRANCH)
        self.assertTrue(tail.startswith(BRANCH))
        self.assertEqual(tail.count(BRANCH), 1)
        self.assertEqual(strip_optional_scalar_choice_prefix(tail), ("", tail))
        legacy, proposed = routes(self.root.replace(CHOICE_BRANCH, ""))
        self.assertEqual(select(proposed, self.fragment, {WORLD: "1"}), WORLD_INCLUDES)
        self.assertNotIn(CHOICE, legacy + proposed)

    def test_choice_literal_absent_invalid_and_all_conflicts(self):
        self.assertEqual(select(self.proposed, self.fragment, {CHOICE: "1"}), (CHOICE_FRAGMENT,))
        for value in ("", "0", "true", "01", " 1", "1 "):
            with self.subTest(value=value):
                self.assertEqual(select(self.proposed, self.fragment, {CHOICE: value}), ("invalid_choice",))
        for bits in product("01", repeat=3):
            env = dict(zip((JOLT, WORLD, PROFILES), bits))
            absent = select(self.proposed, self.fragment, env)
            self.assertEqual(select(self.proposed, self.fragment, {**env, CHOICE: None}), absent)
            expected = ("conflict",) if "1" in bits else (CHOICE_FRAGMENT,)
            self.assertEqual(select(self.proposed, self.fragment, {**env, CHOICE: "1"}), expected)

    def test_reject_malformed_extra_duplicate_choice_prefix(self):
        _, tail = strip_optional_scalar_choice_prefix(self.proposed)
        mutations = (
            CHOICE_BRANCH * 2,
            CHOICE_BRANCH.replace('return', ''),
            CHOICE_BRANCH.replace('~= nil', '== nil'),
            CHOICE_BRANCH.replace('~= "1"', '== "1"'),
            CHOICE_BRANCH.replace('or os.getenv("' + WORLD + '") == "1"', ''),
            CHOICE_BRANCH.replace('or os.getenv("' + PROFILES + '") == "1"', ''),
            CHOICE_BRANCH.replace('return', 'includes("other.lua")\n    return'),
            CHOICE_BRANCH.replace('raise("Select one isolated graph")', ''),
            CHOICE_BRANCH.replace(CHOICE_FRAGMENT, 'other.lua'),
        )
        for prefix in mutations:
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                strip_optional_scalar_choice_prefix(prefix + '\n' + tail)
        for bad in ('includes("other.lua")\n' + CHOICE_BRANCH + '\n' + tail,
                    tail + '\n' + CHOICE_BRANCH,
                    CHOICE_BRANCH + '\n' + tail + '\nincludes("' + CHOICE_FRAGMENT + '")'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                strip_optional_scalar_choice_prefix(bad)

    def test_all_eight_routes(self):
        profiles = ("egp-tools/xmake/native_profiles.lua", "egp-tools/xmake/native_product_plan.lua")
        self.assert_world_targets(self.proposed)
        expected = {
            "000": ("product",), "001": profiles, "010": WORLD_INCLUDES, "011": ("conflict",),
            "100": (SMOKE,), "101": ("conflict",), "110": ("conflict",), "111": ("conflict",),
        }
        for bits in product("01", repeat=3):
            for heavy in (None, "1"):
                with self.subTest(jolt_world_profiles=bits, heavy=heavy):
                    env = dict(zip((JOLT, WORLD, PROFILES), bits))
                    env[HEAVY] = heavy
                    result = select(self.proposed, self.fragment, env)
                    self.assertEqual(result, expected["".join(bits)])
                    if bits[0] == "0":
                        self.assertEqual(result, select(self.legacy, self.fragment, env))

    def assert_roster_without(self, body, suffixes, include_count, target_count):
        expected_includes = ("egp-tools/xmake/native_world.lua",) + tuple(
            f"egp-tools/xmake/native_world_{suffix}.lua" for suffix in suffixes
        )
        expected_targets = ("egp-world", "egp-world-headless") + tuple(
            f"egp-world-{suffix.replace('_', '-')}" for suffix in suffixes
        )
        _, previous = routes(body)
        includes = select(previous, self.fragment, {WORLD: "1"})
        self.assertEqual(includes, expected_includes)
        self.assertEqual(len(includes), include_count)
        declarations = tuple(
            name for path in includes for name in re.findall(r'(?m)^target\("([^"]+)"\)', source(path))
        )
        self.assertEqual(declarations, expected_targets)
        self.assertEqual(len(declarations), target_count)
        return includes, declarations

    def test_pump_removal_recovers_previous_world_roster(self):
        pump = f'includes("{PUMP_FRAGMENT}")'
        observer = f'includes("{OBSERVER_FRAGMENT}")'
        self.assertEqual(self.root.count(pump), 1)
        self.assertEqual(self.root.count(observer), 1)
        previous = self.root.replace(observer, "", 1).replace(pump, "", 1)
        includes, declarations = self.assert_roster_without(previous, PRE_PUMP_WORLD_SUFFIXES, 26, 27)
        self.assertEqual(tuple(path for path in WORLD_INCLUDES if path not in {PUMP_FRAGMENT, OBSERVER_FRAGMENT}),
                         includes)
        self.assertEqual(tuple(name for name in WORLD_TARGETS if name not in {PUMP_TARGET, OBSERVER_TARGET}),
                         declarations)

    def test_observer_removal_recovers_seven_world_roster(self):
        observer = f'includes("{OBSERVER_FRAGMENT}")'
        self.assertEqual(self.root.count(observer), 1)
        includes, declarations = self.assert_roster_without(
            self.root.replace(observer, "", 1), PRE_OBSERVER_WORLD_SUFFIXES, 27, 28,
        )
        self.assertEqual(tuple(path for path in WORLD_INCLUDES if path != OBSERVER_FRAGMENT), includes)
        self.assertEqual(tuple(name for name in WORLD_TARGETS if name != OBSERVER_TARGET), declarations)

    def test_reject_observer_omission_duplication_or_wrong_route(self):
        observer = f'includes("{OBSERVER_FRAGMENT}")'
        previous = 'includes("egp-tools/xmake/native_world_observers.lua")'
        self.assertEqual(self.proposed.count(observer), 1)
        self.assertEqual(self.proposed.count(previous), 1)
        omitted = self.proposed.replace(observer, "", 1)
        plan = 'includes("egp-tools/xmake/native_product_plan.lua")'
        for changed in (
            omitted,
            self.proposed.replace(observer, f"{observer}\n    {observer}", 1),
            omitted.replace(previous, f"{observer}\n    {previous}", 1),
            omitted.replace(plan, f"{plan}\n    {observer}", 1),
        ):
            self.assertNotEqual(changed, self.proposed)
            with self.subTest(changed=changed.count(observer)):
                with self.assertRaisesRegex(AssertionError, "ordinary World include order"):
                    self.assert_world_targets(changed)
        for marker in (START, END):
            changed = self.root.replace(marker, f"{observer}\n{marker}" if marker == START
                                       else f"{marker}\n{observer}", 1)
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "outside routing window"):
                routes(changed)

    def test_reject_pump_omission_duplication_or_wrong_slot(self):
        transition = 'includes("egp-tools/xmake/native_world_transition.lua")'
        pump = f'includes("{PUMP_FRAGMENT}")'
        editor = 'includes("egp-tools/xmake/native_world_editor_input.lua")'
        adjacent = f"{transition}\n    {pump}\n    {editor}"
        self.assertEqual(self.proposed.count(adjacent), 1)
        plan = 'includes("egp-tools/xmake/native_product_plan.lua")'
        self.assertEqual(self.proposed.count(plan), 1)
        wrong_branch = self.proposed.replace(pump, "", 1).replace(plan, f"{plan}\n    {pump}", 1)
        self.assertEqual(select(wrong_branch, self.fragment, {PROFILES: "1"})[-1], PUMP_FRAGMENT)
        for change, candidate in (
            ("omitted", self.proposed.replace(pump, "", 1)),
            ("duplicated", self.proposed.replace(pump, f"{pump}\n    {pump}", 1)),
            ("before transition", self.proposed.replace(adjacent, f"{pump}\n    {transition}\n    {editor}", 1)),
            ("after editor input", self.proposed.replace(adjacent, f"{transition}\n    {editor}\n    {pump}", 1)),
            ("profiles branch", wrong_branch),
        ):
            with self.subTest(change=change):
                self.assertNotEqual(candidate, self.proposed)
                with self.assertRaisesRegex(AssertionError, "ordinary World include order"):
                    self.assert_world_targets(candidate)

    def test_reject_ordinary_world_tail_mutations(self):
        discard, record, scene_roles = (f'includes("{path}")' for path in WORLD_INCLUDES[-3:])
        for before in (discard, record, scene_roles):
            self.assertEqual(self.proposed.count(before), 1)
            for after in ("", f"{before}\n    {before}"):
                with self.subTest(before=before, after=after):
                    with self.assertRaisesRegex(AssertionError, "ordinary World include order"):
                        self.assert_world_targets(self.proposed.replace(before, after, 1))

        for left, right in ((discard, record), (record, scene_roles)):
            with self.subTest(swapped=(left, right)):
                swapped = self.proposed.replace(left, "LEFT_INCLUDE", 1).replace(right, left, 1)
                swapped = swapped.replace("LEFT_INCLUDE", right, 1)
                with self.assertRaisesRegex(AssertionError, "ordinary World include order"):
                    self.assert_world_targets(swapped)

        profiles = 'includes("egp-tools/xmake/native_product_plan.lua")'
        self.assertEqual(self.proposed.count(profiles), 1)
        moved = self.proposed.replace(record, "", 1).replace(profiles, f"{profiles}\n    {record}", 1)
        with self.assertRaisesRegex(AssertionError, "ordinary World include order"):
            self.assert_world_targets(moved)
        self.assertEqual(
            select(moved, self.fragment, {PROFILES: "1"}),
            ("egp-tools/xmake/native_profiles.lua", "egp-tools/xmake/native_product_plan.lua", WORLD_INCLUDES[-2]),
        )

    def test_only_literal_opt_in(self):
        for value in (None, "", "true", "01", " 1"):
            self.assertEqual(select(self.proposed, self.fragment, {JOLT: value, HEAVY: "1"}), ("product",))
        self.assertEqual(re.findall(r'set_default\((.*?)\)', self.fragment), ["false"])
        self.assertRegex(self.fragment, r'before_build\(function \(\)\s*assert\(os.getenv\("' + HEAVY + r'"\) == "1",')

    def test_reject_route_mutations(self):
        base = self.root.replace(BRANCH, "")
        for bad in (BRANCH * 2, BRANCH.replace("return", ""), BRANCH.replace("==", "~="),
                    BRANCH.replace("return", 'includes("other.lua")\n    return')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                routes(base.replace(START, START + "\n" + bad))
        with self.assertRaises(ValueError):
            routes(base.replace(END, BRANCH + "\n" + END))
        with self.assertRaisesRegex(ValueError, "smoke guard"):
            select(self.proposed, self.fragment.replace(" or ", " and ", 1), {JOLT: "1", WORLD: "1"})


if __name__ == "__main__":
    unittest.main()
