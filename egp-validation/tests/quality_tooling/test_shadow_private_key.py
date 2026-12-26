"""Textual controls for the private Forward+ shader key."""

from hashlib import sha256
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FORWARD = (Path(__file__).resolve().parents[3] /
           "egp-engine/servers/rendering/renderer_rd/forward_clustered")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
# Match only these non-nested guards. Preserve unrelated stock directives verbatim.
BRANCH = re.compile(r"^" + re.escape(GUARD) + r"\n"
                    r"(?P<private>(?:(?!^\s*#(?:if\w*|elif|else|endif)\b)[\s\S])*?)"
                    r"(?:^#else\n(?P<ordinary>(?:(?!^\s*#(?:if\w*|elif|else|endif)\b)[\s\S])*?))?"
                    r"^#endif\n", re.MULTILINE)
STOCK = {
    "h": (2, "61d2c086f60253537e4c6fd90d8c0e88c47816191050edf1726a032f60e68277"),
    "cpp": (9, "95f8a656708821d4f3972014bde345afb3c2bdba6e484033608c587123e608b4"),
}
LABEL_SHA = "c669840b98409eda8eea229e004cf09a8bba5ce6dbd97df9755cfdd2e1e142c7"


class PrivateShaderKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = {ext: (FORWARD / f"scene_shader_forward_clustered.{ext}").read_text(encoding="utf-8")
                      for ext in STOCK}

    def assert_controls(self, ext, check, *mutations):
        original = self.source[ext]
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertIn(before, original)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    check(original.replace(before, after, 1))

    def test_exact_ordinary_branch_and_guard(self):
        for ext, (count, digest) in STOCK.items():
            def check(text):
                stock, blocks = BRANCH.subn(lambda match: match["ordinary"] or "", text)
                self.assertEqual(blocks, count)
                self.assertEqual(sha256(stock.encode("utf-8")).hexdigest(), digest)

            change = ("PIPELINE_COLOR_PASS_FLAG_OPTIONS = 5", "PIPELINE_COLOR_PASS_FLAG_OPTIONS = 6")
            if ext == "cpp":
                change = ("const bool depth_pre_pass_enabled = SceneShaderForwardClustered::singleton->",
                          "const bool depth_pre_pass_enabled = false && SceneShaderForwardClustered::singleton->")
            with self.subTest(extension=ext):
                self.assert_controls(ext, check, change,
                                     (GUARD, "#if defined(TESTS_ENABLED)"),
                                     (GUARD, "#if defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                                     (GUARD, GUARD.replace(" && ", " || ")))

    def test_private_key_and_mask_capacity(self):
        def check(text):
            require_order(compact(text), "SHADER_VERSION_COLOR_PASS = 9;",
                          "SHADER_COLOR_PASS_FLAG_COUNT = 1 << 5",
                          "PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL = 1u << 5,",
                          "PIPELINE_COLOR_PASS_FLAG_OPTIONS = 5,",
                          "PIPELINE_COLOR_PASS_FLAG_COMBINATIONS = 1 << PIPELINE_COLOR_PASS_FLAG_OPTIONS,",
                          "RECEIVER_LABEL_VERSION = ShaderVersion::SHADER_VERSION_COLOR_PASS * 2 + SHADER_COLOR_PASS_FLAG_COUNT;",
                          "INVALID_SHADER_VERSION = UINT16_MAX;",
                          "VERTEX_INPUT_MASKS_SIZE = RECEIVER_LABEL_VERSION + 1;",
                          "static_assert(RECEIVER_LABEL_VERSION == 50 && PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL == PIPELINE_COLOR_PASS_FLAG_COMBINATIONS);",
                          "std::atomic<uint64_t> vertex_input_masks[VERTEX_INPUT_MASKS_SIZE] = {};")

        self.assert_controls("h", check, ("RECEIVER_LABEL = 1u << 5", "RECEIVER_LABEL = 1u << 4"),
                             ("RECEIVER_LABEL_VERSION + 1", "RECEIVER_LABEL_VERSION + 2"),
                             ("vertex_input_masks[VERTEX_INPUT_MASKS_SIZE]", "vertex_input_masks[50]"))

    def test_generated_support_is_exact_and_missing_support_fails_closed(self):
        def check(text):
            source = compact(text)
            require_order(source, """
                template <typename T>
                static constexpr auto has_receiver_label_source(int) ->
                    decltype(T::EGP_RECEIVER_LABEL_ABI == 1 && std::string_view(T::EGP_RECEIVER_LABEL_SHA256).size() == 64) {
            """, f'return T::EGP_RECEIVER_LABEL_ABI == 1 && std::string_view(T::EGP_RECEIVER_LABEL_SHA256) == "{LABEL_SHA}"; }}',
                "template <typename T> static constexpr bool has_receiver_label_source(...) { return false; }",
                "receiver_label_source = has_receiver_label_source<SceneForwardClusteredShaderRD>(0);",
                """
                bool SceneShaderForwardClustered::ShaderData::receiver_label_available() {
                    const auto *owner = SceneShaderForwardClustered::singleton;
                    return receiver_label_source && owner && owner->shader.get_variant_count() == VERTEX_INPUT_MASKS_SIZE &&
                        owner->shader.is_variant_enabled(RECEIVER_LABEL_VERSION);
                }
                """)
            init = body(source, "void SceneShaderForwardClustered::init(")
            require_order(init, """
                if constexpr (receiver_label_source) {
                    ERR_FAIL_COND(shader_versions.size() != ShaderData::RECEIVER_LABEL_VERSION);
                    shader_versions.push_back(ShaderRD::VariantDefine(SHADER_GROUP_BASE, "\\n#define EGP_SHADOW_RECEIVER_LABEL\\n", false));
                }
            """, "shader.initialize(shader_versions,")

        self.assert_controls("cpp", check,
                             ("has_receiver_label_source(...) {\n\treturn false;", "has_receiver_label_source(...) {\n\treturn true;"),
                             (LABEL_SHA, "0" * 64),
                             ("return T::EGP_RECEIVER_LABEL_ABI == 1", "return T::EGP_RECEIVER_LABEL_ABI >= 1"),
                             ("if constexpr (receiver_label_source)", "if constexpr (true)"),
                             ("shader_versions.size() != ShaderData::RECEIVER_LABEL_VERSION", "false"),
                             ("EGP_SHADOW_RECEIVER_LABEL\\n", "EGP_SHADOW_RECEIVER_LABEL\\n#define MODE_OTHER\\n"),
                             ("owner->shader.get_variant_count() == VERTEX_INPUT_MASKS_SIZE", "true"),
                             ("owner->shader.is_variant_enabled(RECEIVER_LABEL_VERSION)", "true"))

    def test_dispatch_and_invalid_index_paths(self):
        def check(text):
            source = compact(text)
            mapper = body(source, "ShaderData::_get_shader_version(")
            require_order(mapper, """
                if (p_color_pass_flags >= PIPELINE_COLOR_PASS_FLAG_COMBINATIONS) {
                    if (p_color_pass_flags != PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL ||
                        p_pipeline_version != PIPELINE_VERSION_COLOR_PASS || p_ubershader || !receiver_label_available()) {
                        return INVALID_SHADER_VERSION;
                    }
                    return RECEIVER_LABEL_VERSION;
                }
                if (static_cast<uint32_t>(p_pipeline_version) >= PIPELINE_VERSION_MAX) {
                    return INVALID_SHADER_VERSION;
                }
            """, "switch (p_pipeline_version)")
            variant = body(source, "ShaderData::_get_shader_variant(")
            require_order(variant, """
                ERR_FAIL_COND_V(p_shader_version >= VERTEX_INPUT_MASKS_SIZE ||
                    (p_shader_version == RECEIVER_LABEL_VERSION && !receiver_label_available()), RID());
            """, "shader.version_get_shader(version, p_shader_version)")
            masks = body(source, "ShaderData::get_vertex_input_mask(")
            require_order(masks, """
                shader_version = _get_shader_version(p_pipeline_version, p_color_pass_flags, p_ubershader);
            """, "ERR_FAIL_COND_V(shader_version >= VERTEX_INPUT_MASKS_SIZE, 0);", "vertex_input_masks[shader_version]")

        self.assert_controls("cpp", check,
                             ("p_color_pass_flags >= PIPELINE_COLOR_PASS_FLAG_COMBINATIONS", "p_color_pass_flags == PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL"),
                             ("p_color_pass_flags != PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL", "!(p_color_pass_flags & PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL)"),
                             ("p_pipeline_version != PIPELINE_VERSION_COLOR_PASS || p_ubershader", "false"),
                             ("p_ubershader || !receiver_label_available()", "p_ubershader"),
                             ("return INVALID_SHADER_VERSION;", "return 0;"),
                             ("p_shader_version >= VERTEX_INPUT_MASKS_SIZE", "false"),
                             ("shader_version >= VERTEX_INPUT_MASKS_SIZE, 0", "false, 0"))

    def test_deferred_private_override_only(self):
        def check(text):
            pipeline = body(compact(text), "ShaderData::_create_pipeline(")
            require_order(pipeline, """
                const bool receiver_label = p_pipeline_key.color_pass_flags == PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL;
                ERR_FAIL_COND(_get_shader_version(p_pipeline_key.version, p_pipeline_key.color_pass_flags, p_pipeline_key.ubershader) == INVALID_SHADER_VERSION);
            """, """
                const bool depth_pre_pass_enabled = !receiver_label && SceneShaderForwardClustered::singleton->depth_prepass_enabled;
            """, "if (depth_pre_pass_enabled) {", "depth_stencil_state.depth_compare_operator = RD::COMPARE_OP_EQUAL;",
                "depth_stencil_state.enable_depth_write = false;", """
                if (receiver_label) {
                    ERR_FAIL_COND(multisample_state.sample_count != RD::TEXTURE_SAMPLES_1 ||
                        !depth_stencil_state.enable_depth_test || !depth_stencil_state.enable_depth_write ||
                        depth_stencil_state.depth_compare_operator != RD::COMPARE_OP_GREATER_OR_EQUAL);
                }
            """, "RID shader_rid = get_shader_variant(", "ERR_FAIL_COND(shader_rid.is_null());")

        self.assert_controls("cpp", check,
                             ("color_pass_flags == PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL",
                              "color_pass_flags & PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL"),
                             ("!receiver_label && SceneShaderForwardClustered::singleton->depth_prepass_enabled",
                              "false"),
                             ("depth_compare_operator != RD::COMPARE_OP_GREATER_OR_EQUAL",
                              "depth_compare_operator != RD::COMPARE_OP_EQUAL"),
                             ("ERR_FAIL_COND(shader_rid.is_null());", ""))


if __name__ == "__main__":
    unittest.main()
