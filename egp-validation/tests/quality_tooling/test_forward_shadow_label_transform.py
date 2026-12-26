"""Text-only controls for the private label variant. No shader generation."""

from pathlib import Path
import re
import unittest

from forward_shadow_label_transform import instrument_fragment


SHADER = (Path(__file__).resolve().parents[3] / "egp-engine/servers/rendering/renderer_rd"
          / "shaders/forward_clustered/scene_forward_clustered.glsl")
SWITCH = "#ifdef EGP_SHADOW_RECEIVER_LABEL\n"
OUTPUT = "layout(location = 1) out uint receiver_label;"
WRITE = "\treceiver_label = instance_index_interp + 1u;"


class LabelTransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = SHADER.read_text(encoding="utf-8")
        cls.private = instrument_fragment(cls.stock)

    def test_only_guarded_fragment_additions(self):
        vertex, fragment = self.private.split("#[fragment]")
        self.assertEqual(vertex, self.stock.split("#[fragment]")[0])
        self.assertIn("layout(location = 10) out flat uint instance_index_interp;", vertex)
        self.assertIn("layout(location = 10) in flat uint instance_index_interp;", fragment)
        self.assertEqual(fragment.count(SWITCH), 3)
        self.assertNotIn("#define EGP_SHADOW_RECEIVER_LABEL", self.private)
        before, guard, declaration, write = fragment.split(SWITCH)
        self.assertTrue(before.endswith("#GLOBALS\n\n"))
        rules, ordinary = guard.split("#endif\n\n#ifdef MODE_RENDER_DEPTH\n", 1)
        self.assertTrue(ordinary.endswith("layout(location = 0) out vec4 frag_color;\n"))
        self.assertTrue(declaration.startswith(OUTPUT + "\n#endif\n#endif // MODE_SEPARATE_SPECULAR\n"))
        self.assertIn("frag_color = vec4(emission + ambient_light + diffuse_light + "
                      "direct_specular_light + indirect_specular_light, alpha);", declaration)
        self.assertTrue(declaration.endswith("#endif //PREMUL_ALPHA_USED\n"))
        self.assertTrue(write.startswith(WRITE + "\n#endif\n\n#endif //MODE_SEPARATE_SPECULAR\n\n"
                                        "#endif //MODE_RENDER_DEPTH\n"))
        self.assertEqual(fragment.count("receiver_label"), 2)
        restored = self.private.replace(SWITCH + rules + "#endif\n\n", "", 1)
        for line in (OUTPUT, WRITE):
            restored = restored.replace(SWITCH + line + "\n#endif\n", "", 1)
        self.assertEqual(restored, self.stock)
        self.assertEqual(instrument_fragment(restored), self.private)

    def test_forbidden_modes_each_trigger_error(self):
        rules = self.private.split(SWITCH)[1].split("#endif\n\n#ifdef MODE_RENDER_DEPTH\n")[0]
        groups = re.findall(r"#if (.+)\n#error [^\n]+\n#endif\n", rules)
        self.assertEqual(len(groups), 4)
        modes = [term for group in groups for term in group.split(" || ")]
        expected = """MODE_RENDER_DEPTH MODE_SEPARATE_SPECULAR MOTION_VECTORS USE_LIGHTMAP
            USE_MULTIVIEW UBERSHADER MODE_DUAL_PARABOLOID MODE_RENDER_MATERIAL
            MODE_RENDER_NORMAL_ROUGHNESS MODE_RENDER_VOXEL_GI USE_PARTICLE_TRAILS
            USE_OPAQUE_PREPASS PREMUL_ALPHA_USED ALPHA_SCISSOR_USED ALPHA_HASH_USED
            DISCARD_USED DEPTH_USED DEPTH_TEST_DISABLED_USED DEPTH_DRAW_NEVER_USED STENCIL_WRITE_USED"""
        self.assertCountEqual(modes, [f"defined({mode})" for mode in expected.split()])

    def test_missing_or_ambiguous_sites(self):
        for anchor in ("#[fragment]", "#GLOBALS\n\n#ifdef MODE_RENDER_DEPTH\n\n#ifdef MODE_RENDER_MATERIAL\n",
                       "layout(location = 0) out vec4 frag_color;\n#endif // MODE_SEPARATE_SPECULAR\n",
                       "#endif //PREMUL_ALPHA_USED\n\n#endif //MODE_SEPARATE_SPECULAR\n\n#endif //MODE_RENDER_DEPTH\n"):
            self.assertEqual(self.stock.count(anchor), 1)
            for copies in (0, 2):
                with self.subTest(anchor=anchor, copies=copies), self.assertRaisesRegex(ValueError, "fragment"):
                    instrument_fragment(self.stock.replace(anchor, anchor * copies))

    def test_refuse_reentry_and_index_or_color_drift(self):
        with self.assertRaises(ValueError):
            instrument_fragment(self.private)
        for line in ("instance_index += INSTANCE_INDEX;", "instance_index_interp = instance_index;",
                     "in flat uint instance_index_interp;", "frag_color = vec4(emission + ambient_light"):
            self.assertEqual(self.stock.count(line), 1)
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "unreviewed"):
                instrument_fragment(self.stock.replace(line, ""))

    def test_slot_contract(self):
        # Mirror the producer admission boundary, never synthesize sample values.
        maximum = (1 << 32) - 1
        for first, allowed in ((0, True), (maximum - 2, True), (maximum - 1, False), (maximum, False)):
            second = first + 1
            self.assertEqual(second < maximum, allowed)
            if allowed:
                self.assertTrue(0 < first + 1 < second + 1 <= maximum)
        self.assertEqual(self.private.count(WRITE), 1)


if __name__ == "__main__":
    unittest.main()
