"""Read trusted source snapshots only. No builder or renderer invocation."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import forward_shadow_label_recipe as recipe


class PrivateLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = Path(__file__).resolve().parents[3] / "egp-engine"
        cls.engine = engine
        cls.sources = {key: (engine / key).read_bytes() for key in recipe.INPUTS}

    def plan(self, sources=None, **changes):
        rows = (("receiver", frozenset({"MODE_UNSHADED"})), ("caster", frozenset()))
        options = dict(profile="editor", engine_tests=True,
                       source_name=recipe.PRIVATE_SCENE, shader_class=recipe.PRIVATE_CLASS,
                       group=recipe.BaseGroup(frozenset({"receiver", "caster"}), rows, True,
                                              recipe.PRIVATE_CLASS, ("receiver", "caster"), bytes(range(32))),
                       defines=frozenset({"TESTS_ENABLED", "EGP_VALIDATE_FORWARD_SHADOW_LABELS"}),
                       validation_only=True, cache_disabled=True, fresh_output=True)
        return recipe.plan_private_label(self.sources if sources is None else sources, **(options | changes))

    def test_editor_tests_only(self):
        for profile in ("template_debug", "template_release", "unknown", None):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                self.plan(profile=profile)
        with self.assertRaises(ValueError):
            self.plan(engine_tests=False)
        with self.assertRaises(ValueError):
            self.plan(engine_tests=None)

    def test_private_group_and_exact_roles(self):
        group = self.plan().group
        for invalid in (
            None, replace(group, versions=frozenset(), rows=()), replace(group, sealed=False),
            replace(group, owner="SceneForwardClusteredShaderRD"), replace(group, owner="SHADER_GROUP_BASE"),
            replace(group, role_versions=("receiver", "receiver")),
            replace(group, versions=group.versions | {"ordinary"}, rows=group.rows + (("ordinary", frozenset()),)),
            replace(group, rows=group.rows[1:]), replace(group, rows=group.rows + group.rows[:1]),
            replace(group, rows=group.rows + (("foreign", frozenset()),)),
            replace(group, manifest_digest=bytes(32)), replace(group, manifest_digest=b""),
        ):
            with self.subTest(group=invalid), self.assertRaises(ValueError):
                self.plan(group=invalid)
        shared = replace(group, versions=frozenset({"receiver"}), rows=group.rows[:1],
                         role_versions=("receiver", "receiver"), manifest_digest=bytes(range(1, 33)))
        self.assertNotEqual(self.plan(group=shared).namespace, self.plan().namespace)

    def test_refuse_stock_and_mismatched_names(self):
        for changes in (
            dict(source_name=None), dict(shader_class=None),
            dict(source_name=recipe.SCENE), dict(shader_class="SceneForwardClusteredShaderRD"),
            dict(source_name=recipe.SCENE, shader_class="SceneForwardClusteredShaderRD"),
            dict(source_name="other/scene_forward_clustered_validation.glsl"),
            dict(source_name=recipe.PRIVATE_SCENE.replace("_validation", ".validation")),
            dict(shader_class="OtherShaderRD"),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.plan(**changes)
        renamed = dict(self.sources)
        renamed[recipe.PRIVATE_SCENE] = renamed.pop(recipe.SCENE)
        with self.assertRaises(ValueError):
            self.plan(renamed)

    def test_stock_consumer_stays_distinct(self):
        header = self.engine / "servers/rendering/renderer_rd/forward_clustered/scene_shader_forward_clustered.h"
        stock = header.read_text(encoding="utf-8")
        self.assertIn(f'#include "{recipe.SCENE}.gen.h"', stock)
        self.assertIn("SceneForwardClusteredShaderRD shader;", stock)
        self.assertNotIn(recipe.PRIVATE_CLASS, stock)
        self.assertNotIn(recipe.PRIVATE_SCENE, stock)
        self.assertNotIn("EGP_SHADOW_RECEIVER_LABEL", self.sources[recipe.SCENE].decode())

    def test_each_guard_rejects_a_private_material(self):
        # Only the receiver version changes.
        plan = self.plan()
        guard = plan.template.split("#ifdef EGP_SHADOW_RECEIVER_LABEL\n", 1)[1].split("#endif\n\n", 1)[0]
        blocked = set(re.findall(r"defined\((\w+)\)", guard))
        self.assertIn("DEPTH_USED", blocked)
        self.assertEqual(len(blocked), 20)
        for macro in sorted(blocked | {plan.variant_define, "#define DEPTH_USED", "DEPTH_USED=0"}):
            rows = (("receiver", frozenset({macro})), plan.group.rows[1])
            with self.subTest(macro=macro), self.assertRaises(ValueError):
                self.plan(group=replace(plan.group, rows=rows))

    def test_private_overlay(self):
        plan = self.plan(dict(reversed(self.sources.items())))
        self.assertEqual(plan, self.plan())
        self.assertEqual((plan.helper, plan.function), ("glsl_builders.py", "build_rd_header"))
        main = "servers/rendering/renderer_rd/shaders/forward_clustered/scene_forward_clustered_validation.glsl"
        self.assertEqual(plan.inputs, (main,))
        self.assertEqual(plan.name, "shader_" + main)
        self.assertTrue(plan.namespace.startswith("validation/forward-shadow/private-owner-v1/"))
        self.assertTrue(plan.namespace.endswith("/" + plan.group.manifest_digest.hex()))
        self.assertEqual(plan.source, plan.namespace + "/src/" + main)
        self.assertEqual(plan.header, plan.namespace + "/include/egp_shadow_private/" + main + ".gen.h")
        self.assertEqual(plan.shader_class, "SceneForwardClusteredValidationShaderRD")
        self.assertEqual(plan.local_variant, 0)
        self.assertNotIn(recipe.SCENE, dict(plan.extra))
        self.assertEqual(list(plan.extra), sorted(plan.extra))
        self.assertEqual(plan.variant_define, "EGP_SHADOW_RECEIVER_LABEL")
        self.assertEqual(plan.abi, 1)
        self.assertFalse(plan.product_enabled or plan.cache_enabled)
        self.assertEqual(len(plan.extra), 15)
        for key, digest in plan.extra:
            data = plan.template.encode() if key == main else self.sources[key]
            self.assertEqual(digest, sha256(data).hexdigest())
        self.assertEqual(dict(plan.extra)[main], plan.template_sha256)
        self.assertNotEqual(plan.template.encode(), self.sources[recipe.SCENE])

    def test_no_product_cache_reuse_or_global_variant(self):
        for option in ("validation_only", "cache_disabled", "fresh_output"):
            with self.subTest(option=option), self.assertRaises(ValueError):
                self.plan(**{option: False})
        for flags in (frozenset(), *[recipe.GUARDS - {flag} for flag in recipe.GUARDS],
                      recipe.GUARDS | {"EGP_SHADOW_RECEIVER_LABEL"}):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.plan(defines=flags)

    def test_refuse_stale_closure_and_generated_inputs(self):
        for key in self.sources:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.plan(self.sources | {key: self.sources[key] + b"\n"})
        with self.assertRaises(ValueError):
            self.plan({key: value for key, value in self.sources.items() if key != "methods.py"})
        with self.assertRaises(ValueError):
            self.plan(self.sources | {recipe.SCENE + ".gen.h": b"stale"})
        with patch.object(recipe, "instrument_fragment", side_effect=lambda stock: stock):
            with self.assertRaisesRegex(ValueError, "renderer key"):
                self.plan()


if __name__ == "__main__":
    unittest.main()
