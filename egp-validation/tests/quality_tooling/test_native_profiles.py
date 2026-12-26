"""Offline source contracts for the current opt-in native module candidates."""

import ast
from collections import deque
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
PROFILE_ROWS = {
    "native_editor": ("true", "true", "nil", "true"),
    "native_template_debug": ("false", "true", '"debug"', "true"),
    "native_template_release": ("false", "false", '"release"', "true"),
    "native_dedicated": ("false", "false", '"release"', "false"),
}
RUNTIME_MODULES = set("""
    astcenc basis_universal bcdec bmp csg dds etcpak fbx freetype glslang gltf
    gridmap hdr interactive_music jolt_physics jpg ktx meshoptimizer mp3 msdfgen
    navigation_2d navigation_3d noise ogg raycast svg text_server_adv
    texture_streaming tga theora tinyexr vhacd visual_shader vorbis webp
""".split())
TOOL_MODULES = {"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}
DEBUG_MODULES = {"objectdb_profiler"}


def read(path):
    return path.read_text(encoding="utf-8-sig")


def lua_names(literal):
    """Read only the simple quoted name arrays used by these declarations."""
    names = re.findall(r'"([a-z][a-z0-9_]*)"', literal)
    if re.sub(r'"[a-z][a-z0-9_]*"|[\s,]', "", literal):
        raise ValueError(f"Expected literal module names: {literal}")
    return names


def registration_order(names, dependencies):
    """Model the documented descending traversal and deferred retries."""
    pending = deque(sorted(names, reverse=True))
    ordered = []
    while pending:
        for _ in range(len(pending)):
            name = pending.popleft()
            if all(provider in ordered for provider in dependencies[name]):
                ordered.append(name)
                break
            pending.append(name)
        else:
            raise ValueError(f"Cannot order remaining modules: {list(pending)}")
    return ordered


def reviewed_service_metadata():
    """Read only the reviewed membership and platform source literals."""
    policy = read(ENGINE / "xmake/native_service_profiles.lua")
    reserved = lua_names(re.search(r"reserved_modules = graphical and \{([^{}]*)\}", policy)[1])
    platform_sources = re.search(r"camera_sources = graphical and \{(.*?)\}\s+or \{\}", policy, re.S)[1]
    camera = {
        platform: re.findall(r'"([a-z_]+\.cpp)"', files)
        for platform, files in re.findall(r"(windows|linux)\s*=\s*\{([^{}]*)\}", platform_sources)
    }
    return policy, reserved, camera

def root_selector_body(source, selector):
    """Find the authored root-level branch, excluding indented guards."""
    branches = re.findall(
        rf'^if os.getenv\("{re.escape(selector)}"\) == "1" then[ \t]*\n(.*?)^end[ \t]*$',
        source, re.MULTILINE | re.DOTALL,
    )
    if len(branches) != 1:
        raise ValueError(f"Expected one root-level {selector} branch")
    body = branches[0]
    if not body.strip() or body.rstrip().splitlines()[-1].strip() != "return":
        raise ValueError(f"Expected early return from {selector}")
    return body


class NativeProfileSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = read(ENGINE / "xmake/native_profiles.lua")
        cls.selector = read(ENGINE / "xmake/native_module_graph.lua")
        tree = ast.parse(read(ENGINE / "xmake/generate.py"))
        cls.generator = next(node for node in tree.body
                             if isinstance(node, ast.FunctionDef) and node.name == "graph")

    def test_explicit_profile_names_and_modes(self):
        rows = re.findall(r'^\s*(native_\w+)\s*=\s*candidate\("([a-z_]+)",\s*([^)]*)\)',
                          self.policy, re.MULTILINE)
        self.assertEqual(len(rows), len(PROFILE_ROWS))
        self.assertEqual({key: tuple(field.strip() for field in fields.split(",")) for key, _, fields in rows}, PROFILE_ROWS)
        self.assertEqual([key for key, _, _ in rows], [name for _, name, _ in rows])

    def test_graphical_module_membership(self):
        runtime = lua_names(re.search(r"local names = \{([^{}]*)\}", self.policy)[1])
        tools = lua_names(re.search(r"if tools then\s*for _, name in ipairs\(\{([^{}]*)\}\)",
                                   self.policy)[1])
        debug = re.search(r'if debug_features then\s*table.insert\(names, "([a-z_]+)"\)',
                          self.policy)[1]
        self.assertCountEqual(runtime, RUNTIME_MODULES)
        self.assertCountEqual(tools, TOOL_MODULES)
        self.assertEqual({debug}, DEBUG_MODULES)
        self.assertIn("modules = graphical and graphical_modules(tools, debug_features) or {}", self.policy)

        for name, (has_tools, has_debug, _, graphical) in PROFILE_ROWS.items():
            with self.subTest(profile=name):
                selected = list(runtime) if graphical == "true" else []
                if has_tools == "true":
                    selected.extend(tools)
                if has_debug == "true":
                    selected.append(debug)
                self.assertEqual(len(selected), len(set(selected)))
                for module in selected:
                    folder = ENGINE / "modules" / module
                    for marker in ("config.py", "register_types.h"):
                        self.assertTrue((folder / marker).is_file(), f"{module}/{marker}")

    def test_registration_policy_matches_generator(self):
        graph_edges = {
            name: lua_names(providers) for name, providers in
            re.findall(r'^\s*([a-z][a-z0-9_]*)\s*=\s*\{("[^{}]*)\},?\s*$',
                       self.selector, re.MULTILINE)
        }
        edge_free = lua_names(re.search(r"for _, name in ipairs\(\{([^{}]*)\}\)", self.selector)[1])
        self.assertCountEqual([*graph_edges, *edge_free], RUNTIME_MODULES | TOOL_MODULES | DEBUG_MODULES)
        generator_edges = next(ast.literal_eval(node.value) for node in self.generator.body
                               if isinstance(node, ast.Assign)
                               and ast.unparse(node.targets[0]) == "dependencies")
        self.assertEqual(graph_edges, generator_edges)
        generator_statements = {ast.unparse(node) for node in ast.walk(self.generator)}
        for step in ("frontier, ordered = (sorted(modules), [])", "current = frontier.pop()",
                     "frontier.insert(0, current)"):
            self.assertIn(step, generator_statements)
        self.assertRegex(self.selector, r"(?s)table.sort\(pending\).*table.remove\(pending\).*"
                         r"table.insert\(pending, 1, name\)")
        self.assertIn("modules = ordered", self.selector)

        for extra in (TOOL_MODULES | DEBUG_MODULES, DEBUG_MODULES, set()):
            names = RUNTIME_MODULES | extra
            with self.subTest(modules=len(names)):
                graph_order = registration_order(names, graph_edges | dict.fromkeys(edge_free, ()))
                generator_order = registration_order(names, {name: generator_edges.get(name, ()) for name in names})
                self.assertEqual(graph_order, generator_order)
                self.assertCountEqual(graph_order, names)
                for consumer, providers in graph_edges.items():
                    for provider in providers:
                        self.assertLess(graph_order.index(provider), graph_order.index(consumer))

    def test_reviewed_full_membership_and_generator_order(self):
        policy, reserved, _ = reviewed_service_metadata()
        runtime = lua_names(re.search(r"local names = \{([^{}]*)\}", policy)[1])
        tools = lua_names(re.search(r"if tools then\s*for _, name in ipairs\(\{([^{}]*)\}\)", policy)[1])
        debug = re.search(r'if debug_features then\s*table.insert\(names, "([a-z_]+)"\)', policy)[1]
        self.assertCountEqual(runtime, [*RUNTIME_MODULES, *reserved])
        self.assertEqual(len(set(reserved)), 5)
        self.assertTrue(set(reserved).isdisjoint(RUNTIME_MODULES))
        self.assertCountEqual(tools, TOOL_MODULES)
        self.assertEqual({debug}, DEBUG_MODULES)
        rows = re.findall(r'^\s*(native_\w+)\s*=\s*candidate\("([a-z_]+)",\s*([^)]*)\)',
                          policy, re.MULTILINE)
        self.assertEqual([(key, key, flags) for key, flags in PROFILE_ROWS.items()],
                         [(key, name, tuple(field.strip() for field in flags.split(",")))
                          for key, name, flags in rows])

        adapter = read(ENGINE / "xmake/native_generate.py")
        editor_order = re.search(r'_EDITOR_ORDER = """(.*?)"""\.split\(\)', adapter, re.S)[1].split()
        edges = next(ast.literal_eval(node.value) for node in self.generator.body
                     if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "dependencies")
        for count, extra in ((45, tools + [debug]), (41, [debug]), (40, [])):
            with self.subTest(modules=count):
                names = runtime + extra
                self.assertEqual(len(names), count)
                actual = [module for module in editor_order if module not in (TOOL_MODULES | DEBUG_MODULES) - set(extra)]
                self.assertEqual(actual, registration_order(names, {name: edges.get(name, ()) for name in names}))

    def test_nonreserved_selector_contract(self):
        self.assertRegex(self.selector, r"(?s)local services, reserved = nil, \{\}.*?"
                         r"registration_order\(\(services or profile\)\.modules, reserved\)")
        self.assertRegex(self.selector, r"(?s)table.sort\(sources\)\s*return \{\s*"
                         r"enabled = services == nil,\s*module_inputs_ready = true,")
        self.assertIn("product_enabled = false", self.selector)
        self.assertIn("sources = sources", self.selector)

    def test_generator_jobs_share_ordered_module_mapping(self):
        statements = [ast.unparse(node) for node in self.generator.body]
        self.assertIn("modules = ordered", statements)
        self.assertIn("modpaths = {name: 'modules/' + name for name in modules}", statements)
        for name in ("modules_enabled", "modules_registration"):
            with self.subTest(job=name):
                job = next(statement for statement in statements if statement.startswith(f"add('{name}',"))
                self.assertTrue(job.endswith("values=[modpaths])"), job)

    def test_standalone_has_no_legacy_module_lane(self):
        self.assertRegex(self.selector, r'if #profile.modules == 0 then\s*return disabled\(')
        root = read(ROOT / "xmake.lua")
        proof_branch = root_selector_body(root, "EGP_NATIVE_WORLD_ONLY")
        self.assertIn('includes("egp-tools/xmake/native_world.lua")', proof_branch)
        self.assertNotIn('includes("egp-tools/xmake/native_profiles.lua")', proof_branch)
        for recipe in re.findall(r'includes\("([^"]+)"\)', proof_branch):
            with self.subTest(recipe=recipe):
                self.assertNotRegex(read(ROOT / recipe), r"native_module_graph|generate\.py|register_module_types")

    def test_profile_and_world_selectors_are_separate(self):
        root = read(ROOT / "xmake.lua")
        profiles = root_selector_body(root, "EGP_NATIVE_PROFILES_ONLY")
        world = root_selector_body(root, "EGP_NATIVE_WORLD_ONLY")
        self.assertEqual(re.findall(r'includes\("([^"]+)"\)', profiles), ["egp-tools/xmake/native_profiles.lua", "egp-tools/xmake/native_product_plan.lua"])
        self.assertNotIn("native_profiles.lua", world)
        self.assertRegex(profiles, r'if os.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\s*'
                         r'raise\("Select one isolated graph"\)\s*end\s*includes\(')
        legacy = root.index('add_rules("egp.pathmap")')
        for body in (profiles, world):
            self.assertLess(root.index(body), legacy)
        self.assertIn('set_allowedmodes("debug", "release")', root)
        recipe = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        self.assertIn('set_values("native_editor", "native_template_debug", "native_template_release")', recipe)
        self.assertRegex(recipe, r'\(mode == "debug" or mode == "release"\).*?'
                         r'\(name == "native_editor"\s*or name == "native_template_" \.\. mode\)')

    def test_profile_bridge_requires_explicit_generate_action(self):
        bridge = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        options = dict(re.findall(r'option\("([^"]+)"\)(.*?)option_end\(\)', bridge, re.S))
        self.assertIn('set_default("modules_only")', options["egp_engine_target"])
        self.assertEqual(re.findall(r'"([^"]+)"', re.search(r"set_values\(([^)]*)\)", options["egp_engine_target"])[1]),
                         ["modules_only", "editor", "template_debug", "template_release"])
        self.assertIn('set_default("plan")', options["egp_core_action"])
        self.assertIn('set_values("plan", "generate", "full")', options["egp_core_action"])
        self.assertRegex(bridge, r'assert\(not generate or \(comparison and comparison ~= "modules_only"\),')
        self.assertIn('assert(name == "native_" .. comparison, "Mismatched comparison profile")', bridge)

        target = bridge.index('target("egp-native-profiles")')
        self.assertRegex(bridge[target:], r'set_kind\("phony"\)\s*set_default\(false\)')
        self.assertEqual(re.findall(r'^target\("([^"]+)"\)', bridge, re.M), ["egp-native-profiles"])
        self.assertNotRegex(bridge, r"(?m)^\s*(includes|add_deps|on_run)\s*\(")
        self.assertRegex(bridge, r'if comparison and comparison ~= "modules_only" then\s*'
                         r'receipt.comparison = comparison\s*receipt.stage = generate and "core_generation" or "core_plan"')
        self.assertIn('{"-B", "-c", core_action, engine, output, inventory, commit, stamp, action}', bridge)

    def test_profile_bridge_keeps_plan_and_generation_receipts_separate(self):
        bridge = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        script = re.search(r"local core_action = \[\[\n(.*?)\n\]\]", bridge, re.S)[1]
        branch = next(node for node in ast.parse(script).body if isinstance(node, ast.If))
        self.assertEqual(ast.unparse(branch.test), "sys.argv[6] in ('generate', 'full')")
        plan_body = [ast.unparse(node) for node in branch.orelse]
        self.assertEqual(ast.unparse(branch.body[0]), "from native_core_inputs import generate")
        full = branch.body[1]
        self.assertEqual(ast.unparse(full.test), "sys.argv[6] == 'full'")
        self.assertEqual([ast.unparse(node) for node in full.body],
                         ["receipt = generate(engine, output, selection, commit, inventory, full=True)"])
        self.assertEqual([ast.unparse(node) for node in full.orelse],
                         ["receipt = generate(engine, output, selection, commit, inventory)"])
        self.assertEqual(plan_body, ["from native_core_inputs import plan",
                                    '_, _, receipt = plan(engine, output, selection, commit, inventory)',
                                    "print(json.dumps(receipt, sort_keys=True))"])
        self.assertEqual([ast.unparse(node.test) for node in branch.body[2:] if isinstance(node, ast.If)], [
            "not receipt['produced_outputs'] or bool(receipt['missing_outputs']) != bool(receipt['deferred_jobs'])",
            "receipt != json.loads((output / 'core-generation.json').read_text(encoding='utf-8'))",
        ])
        self.assertRegex(bridge, r'(?s)if generate then\s+candidate = json.loadfile\(path.join\(output, '
                         r'"core-generation.json"\)\).*?\n\s*else\s+candidate = json.decode\(data\)')
        self.assertRegex(bridge, r'if generate then\s+receipt.core_status = core and core.generation_status or "failed"'
                         r'\s+if problem then raise\("%s", tostring\(problem\)\) end\s+else\s+'
                         r'receipt.core_status = core and "planned" or "unavailable"\s+'
                         r'json.savefile\(path.join\(output, "core-inputs.json"\)')

    def test_profile_bridge_preserves_partial_status_and_disabled_product(self):
        bridge = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        generation_guard = re.search(r'assert\((candidate.generation_status == "[^"]+" or '
                                     r'candidate.generation_status == "[^"]+"),', bridge)[1]
        accepted = re.findall(r'== "([^"]+)"', generation_guard)
        manifest_guard = re.search(r'assert\(manifest.parity and \(([^)]+)\),', bridge)[1]
        listed = re.findall(r'== "([^"]+)"', manifest_guard)
        self.assertEqual(accepted, ["partial", "complete"])
        self.assertEqual(listed, ["missing_generated", "listed_inputs_present"])
        for generation, inventory, parity, expected in (
            ("partial", "missing_generated", True, "partial"),
            ("complete", "missing_generated", True, "partial"),
            ("partial", "listed_inputs_present", True, "partial"),
            ("complete", "listed_inputs_present", True, "generated"),
            ("incomplete", "listed_inputs_present", True, "failed"),
            ("failed", "listed_inputs_present", True, "failed"),
            (None, "listed_inputs_present", True, "failed"),
            ("partial", "missing_core_plan", True, "failed"),
            ("partial", "missing_authored", True, "failed"),
            ("complete", "listed_inputs_present", False, "failed"),
        ):
            with self.subTest(generation=generation, inventory=inventory, parity=parity):
                if generation not in accepted or inventory not in listed or not parity:
                    result = "failed"
                elif generation != "complete" or inventory != "listed_inputs_present":
                    result = "partial"
                else:
                    result = "generated"
                self.assertEqual(result, expected)

        self.assertRegex(bridge, r'enabled = false, product_enabled = false, status = "incomplete"')
        self.assertIn("and candidate.product_enabled == false", bridge)
        self.assertIn("assert(manifest.enabled == false and manifest.product_enabled == false,", bridge)
        self.assertIn("assert(manifest.startup_verified == false", bridge)
        self.assertIn("manifest.core_configuration_id == core.configuration_id", bridge)
        self.assertIn("manifest.core_produced_count == #core.produced_outputs", bridge)
        self.assertIn("manifest.core_missing_count == #core.missing_outputs", bridge)
        self.assertRegex(bridge, r'receipt.status, receipt.stage = "generated", "complete"\s*'
                         r'if generate and \(receipt.core_status ~= "complete" or '
                         r'receipt.source_manifest_status ~= "listed_inputs_present"\) then\s*'
                         r'receipt.status = "partial"')
        self.assertNotRegex(bridge, r'receipt\.(?:enabled|product_enabled|startup_verified)\s*=\s*true')

    def test_full_and_wayland_option_matrix(self):
        bridge = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        header = bridge[:bridge.index("local layout =")]
        for guard in (
            'local action = get_config("egp_core_action") or "plan"',
            'local generate = action == "generate" or action == "full"',
            'assert(action == "plan" or generate, "Unknown core action")',
            'assert(not generate or (comparison and comparison ~= "modules_only"),',
            'assert(name == "native_" .. comparison, "Mismatched comparison profile")',
            'local wayland_action = get_config("egp_wayland_action") or "skip"',
            'assert(wayland_action == "skip" or wayland_action == "generate", "Unknown Wayland action")',
            'assert(wayland_action == "skip" or plat == "linux",',
        ):
            self.assertIn(guard, header)
        self.assertRegex(bridge, r'option\("egp_wayland_action"\)[\s\S]*?set_default\("skip"\)\s*'
                         r'set_values\("skip", "generate"\)\s*option_end\(\)')
        self.assertIn('if action == "full" then receipt.core_action = action end', bridge)
        self.assertIn('assert(output and path.is_absolute(output),', bridge)
        self.assertIn('assert(python and path.is_absolute(python) and os.isfile(python),', bridge)
        cases = (
            ("linux", "native_editor", "debug", None, None, None, "modules_only"),
            ("linux", "native_editor", "debug", None, None, "generate", "modules_only+wayland"),
            ("linux", "native_editor", "debug", "editor", None, "generate", "plan+wayland"),
            ("windows", "native_editor", "release", "editor", "full", None, "full"),
            ("linux", "native_template_debug", "debug", "template_debug", "full", "generate", "full+wayland"),
            ("linux", "native_template_release", "release", "template_release", "generate", "generate", "generate+wayland"),
            ("windows", "native_template_release", "release", "template_release", "generate", "generate", "reject"),
            ("linux", "native_template_debug", "release", "template_debug", "full", None, "reject"),
            ("linux", "native_template_release", "release", "editor", "full", None, "reject"),
            ("linux", "native_editor", "debug", None, "full", None, "reject"),
            ("linux", "native_editor", "debug", "modules_only", "generate", None, "reject"),
            ("linux", "native_editor", "debug", "editor", "generate-full", None, "reject"),
            ("linux", "native_editor", "debug", "editor", "plan", "auto", "reject"),
            ("linux", None, "debug", "editor", "full", None, "reject"),
            ("macos", "native_editor", "debug", "editor", "full", None, "reject"),
        )
        for platform, name, mode, comparison, action, wayland, expected in cases:
            with self.subTest(case=(platform, name, mode, comparison, action, wayland)):
                action = action or "plan"
                wayland = wayland or "skip"
                core = comparison not in (None, "modules_only")
                valid = (
                    platform in ("windows", "linux") and mode in ("debug", "release")
                    and name in ("native_editor", f"native_template_{mode}")
                    and action in ("plan", "generate", "full") and (core or action == "plan")
                    and (not core or name == f"native_{comparison}")
                    and (wayland == "skip" or (wayland == "generate" and platform == "linux"))
                )
                result = (action if core else "modules_only") + ("+wayland" if wayland == "generate" else "")
                self.assertEqual(result if valid else "reject", expected)

    def test_wayland_dispatch_uses_shared_spec_and_requires_verified_output(self):
        bridge = read(ROOT / "egp-tools/xmake/native_profiles.lua")
        start = bridge.index('if wayland_action == "generate" then')
        end = bridge.index('if comparison and comparison ~= "modules_only" then', start)
        branch = bridge[start:end]
        self.assertEqual(bridge.count("wayland.generate(python, output, spec)"), 1)
        self.assertLess(branch.index('receipt.stage = "wayland_generation"'),
                        branch.index('assert(os.isfile(path.join(helpers, "native_wayland_inputs.lua"))'))
        self.assertLess(branch.index("spec = describe_platform()"), branch.index("wayland.generate("))
        self.assertIn("spec = spec or describe_platform()", bridge[end:])
        self.assertIn("bridge.describe(engine, selection, spec, output, core)", bridge[end:])
        self.assertRegex(branch, r'protocol.enabled == false and protocol.product_enabled == false\s+'
                         r'and protocol.startup_verified == false')
        self.assertIn("source_count > 0 and header_count == source_count and source_count == #spec.generated_sources",
                      branch)
        self.assertIn("receipt_sha256 = hash.sha256(protocol.receipt):lower()", branch)
        self.assertLess(branch.index('"Incomplete Wayland output counts"'), branch.index("receipt.wayland = {"))
        self.assertNotRegex(branch, r'(?:enabled|product_enabled|startup_verified)\s*=\s*true')

    def test_nested_guard_cannot_replace_world_selector(self):
        nested_only = (
            'if os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1" then\n'
            '    if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then\n'
            '        raise("Select one isolated graph")\n'
            '    end\n'
            '    includes("egp-tools/xmake/native_profiles.lua")\n'
            '    return\n'
            'end\n'
        )
        self.assertIn("native_profiles.lua", root_selector_body(nested_only, "EGP_NATIVE_PROFILES_ONLY"))
        with self.assertRaisesRegex(ValueError, "root-level EGP_NATIVE_WORLD_ONLY"):
            root_selector_body(nested_only, "EGP_NATIVE_WORLD_ONLY")

        without_return = (
            'if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then\n'
            '    includes("egp-tools/xmake/native_world.lua")\n'
            'end\n'
        )
        with self.assertRaisesRegex(ValueError, "early return"):
            root_selector_body(nested_only + without_return, "EGP_NATIVE_WORLD_ONLY")


if __name__ == "__main__":
    unittest.main()
