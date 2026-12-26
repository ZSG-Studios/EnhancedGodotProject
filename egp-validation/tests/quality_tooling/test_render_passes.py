"""Offline checks for the S0 Forward+ pass and resource map."""

import csv
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "egp-validation/tests/continuity"
RENDERING = "egp-engine/servers/rendering/"
RD = RENDERING + "renderer_rd/"
FORWARD = RD + "forward_clustered/render_forward_clustered.cpp"
SCENE = RD + "renderer_scene_render_rd.cpp"
EFFECTS = RD + "effects/ss_effects.cpp"

PASS_IDS = (
    "camera-entry", "reflection-probe", "gi-setup", "depth-prepass",
    "shadow-maps", "gi-screen", "ssao", "ssil", "contact-shadows", "ssr",
    "cluster-build", "opaque", "motion-and-sky", "pre-transparent",
    "transparency", "history-and-taa", "post-effects-and-tonemap",
    "legacy-scaling-exclusion",
)
LINKED_VISUAL_IDS = {
    "S0-V01", "S0-V04", "S0-V05", "S0-V06-preview",
    "S0-V06-debug-export", "S0-V06-release-export",
}
LIFECYCLE_VISUAL_IDS = {"S0-V02", "S0-V03-normal", "S0-V03-fail"}

# Representative graph edges. Match the ledger's direction as well as source
# witnesses for resource selection, binding, or the relevant dispatch.
RESOURCE_EDGES = (
    ("reflection-probe", "face color/depth", "filtered reflection atlas",
     RD + "storage_rd/light_storage.cpp",
     ("copy_cubemap_to_octmap(atlas->color_buffer", "create_reflection_importance_sample(")),
    ("depth-prepass", "opaque geometry", "depth",
     FORWARD, ("depth_framebuffer, RD::DrawFlags", "resolve_gi(rb->get_depth_msaa(v)")),
    ("shadow-maps", "shadow-casting geometry", "depth atlases",
     FORWARD, ("_render_shadow_append(render_fb, p_instances", "copy_cubemap_to_dp(render_texture, atlas_fb")),
    ("gi-screen", "normal/roughness", "ambient/reflection textures",
     RD + "environment/gi.cpp",
     ("get_texture_slice(RB_SCOPE_GI, RB_TEX_AMBIENT", "get_texture_slice(RB_SCOPE_GI, RB_TEX_REFLECTION")),
    ("ssao", "normal buffer", "screen ao final texture",
     FORWARD, ("generate_ssao(p_render_buffers, rb_data->ss_effects_data.ssao, v, p_normal_buffers[v]",
                   "get_texture(RB_SCOPE_SSAO, RB_FINAL)")),
    ("ssil", "previous color", "indirect-light texture",
     EFFECTS, ("get_texture_slice(RB_SCOPE_SSLF, RB_LAST_FRAME", "get_texture_slice(RB_SCOPE_SSIL, RB_FINAL")),
    ("ssr", "previous color/reprojection", "ssr reflection resources",
     FORWARD, ("screen_space_reflection(p_render_buffers", "get_texture(RB_SCOPE_SSR, RB_FINAL)")),
    ("cluster-build", "lights", "cluster buffer",
     FORWARD, ("current_cluster_builder->bake_cluster()", "current_cluster_builder->get_cluster_buffer()")),
    ("opaque", "depth", "internal color and depth",
     FORWARD, ("opaque_framebuffer", "depth_pre_pass ? RD::DRAW_DEFAULT_ALL : RD::DRAW_CLEAR_DEPTH")),
    ("transparency", "opaque/sky destination and depth", "blended color",
     FORWARD, ("RENDER_LIST_ALPHA", "alpha_framebuffer, RD::DRAW_DEFAULT_ALL")),
    ("history-and-taa", "final pre-tonemap internal color", "ssil/ssr history",
     EFFECTS, ("source = p_render_buffers->get_internal_texture(v)", "RID dest = p_render_buffers->get_texture_slice(RB_SCOPE_SSLF, RB_LAST_FRAME")),
    ("history-and-taa", "current color/depth/velocity", "native-size resolved color",
     FORWARD, ("taa->process(rb",)),
    ("post-effects-and-tonemap", "internal hdr/depth", "tone mapping into target framebuffer",
     SCENE, ("rb->get_internal_texture(0)", "tone_mapper->tonemapper(color_texture, dest_fb, tonemap)")),
)


def read_tsv(name, key):
    rows = {}
    with (TABLES / name).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            row_id = row[key]
            if not row_id or row_id in rows or None in row or None in row.values():
                raise ValueError(f"{name}: invalid or duplicate {key} {row_id!r}")
            rows[row_id] = row
    return rows


def producer_files(row, ledger):
    ids = row["producer_ids"].split("|")
    if ids == ["none"] and row["pass_id"] == "camera-entry":
        return {}
    if len(set(ids)) != len(ids):
        raise ValueError(f"{row['pass_id']}: duplicate shader producer")
    files = {}
    for producer_id in ids:
        producer = ledger.get(producer_id)
        if producer is None or producer["kind"] != "source":
            raise ValueError(f"{row['pass_id']}: missing shader producer {producer_id}")
        if producer["repository"] != "engine" or producer_id != f"engine:{producer['path']}":
            raise ValueError(f"{row['pass_id']}: inconsistent shader producer {producer_id}")
        path = ROOT / "egp-engine" / producer["path"]
        if path.suffix != ".glsl" or not path.is_file():
            raise ValueError(f"{row['pass_id']}: missing GLSL source for {producer_id}")
        files[producer_id] = path
    return files


def visual_links(row, visual):
    linked_ids = row["related_visual_cases"].split("|")
    if len(set(linked_ids)) != len(linked_ids):
        raise ValueError(f"{row['pass_id']}: duplicate visual trace")
    for case_id in linked_ids:
        if case_id not in visual:
            raise ValueError(f"{row['pass_id']}: unknown visual trace {case_id}")
    return set(linked_ids)


class RenderPassesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.passes = read_tsv("render-passes.tsv", "pass_id")
        cls.ledger = read_tsv("shader-producers.tsv", "id")
        cls.visual = read_tsv("visual-traces.tsv", "case_id")

    def test_controlling_sources_and_ranges(self):
        self.assertEqual(tuple(self.passes), PASS_IDS)
        files = {}
        for pass_id, row in self.passes.items():
            with self.subTest(pass_id=pass_id):
                for field in ("order_or_lane", "condition", "observable_gap"):
                    self.assertTrue(row[field].strip(), field)
                for reference in row["controlling_source"].split("; "):
                    path, _, ranges = reference.partition(":")
                    self.assertRegex(ranges, r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$")
                    source = ROOT / path
                    self.assertTrue(source.is_file(), path)
                    if path not in files:
                        files[path] = len(source.read_bytes().splitlines())
                    for span in ranges.split(","):
                        first, _, last = span.partition("-")
                        self.assertTrue(1 <= int(first) <= int(last or first) <= files[path], reference)
        self.assertEqual(len(files), 8)

    def test_shader_producer_references(self):
        used_ids = set()
        for pass_id, row in self.passes.items():
            with self.subTest(pass_id=pass_id):
                used_ids.update(producer_files(row, self.ledger))
        self.assertEqual(len(used_ids), 32)

    def test_visual_trace_references_and_definitions(self):
        linked_ids = set()
        for pass_id, row in self.passes.items():
            with self.subTest(pass_id=pass_id):
                linked_ids.update(visual_links(row, self.visual))
        self.assertEqual(linked_ids, LINKED_VISUAL_IDS)
        self.assertEqual(set(self.visual) - linked_ids, LIFECYCLE_VISUAL_IDS)
        for case_id in sorted(linked_ids):
            with self.subTest(visual_case=case_id):
                row = self.visual[case_id]
                for field in ("readiness", "launch_spec", "expected_observations", "open_gaps"):
                    self.assertTrue(row[field].strip(), field)
                for item in row["baseline_input_blobs"].split("|"):
                    path, _, blob = item.partition("=")
                    self.assertRegex(blob, r"^[0-9a-f]{40}$")
                    self.assertTrue((ROOT / path).is_file(), path)

    def test_resource_read_write_dependencies(self):
        for pass_id in PASS_IDS[:-1]:
            chain = self.passes[pass_id]["resource_dependencies"].split("→")
            self.assertGreaterEqual(len(chain), 2, pass_id)
            self.assertTrue(all(step.strip() for step in chain), pass_id)

        source_cache = {}
        for pass_id, read, write, path, witnesses in RESOURCE_EDGES:
            with self.subTest(pass_id=pass_id, read=read, write=write):
                steps = self.passes[pass_id]["resource_dependencies"].lower().split("→")
                self.assertTrue(
                    any(read in step and any(write in later for later in steps[index + 1:])
                        for index, step in enumerate(steps)),
                    f"{read} must precede {write}",
                )
                if path not in source_cache:
                    source_cache[path] = (ROOT / path).read_text(encoding="utf-8")
                for witness in witnesses:
                    self.assertIn(witness, source_cache[path], path)

        # History is copied after alpha rendering, before subsequent postprocessing.
        source = source_cache[FORWARD]
        alpha = source.index('draw_command_begin_label("Render 3D Transparent Pass")')
        history = source.index("_copy_framebuffer_to_ss_effects(rb, using_ssil, using_ssr);")
        post = source.index("_render_buffers_post_process_and_tonemap(p_render_data);")
        self.assertLess(alpha, history)
        self.assertLess(history, post)

    def test_missing_shader_producer_is_rejected(self):
        row = self.passes["opaque"]
        producer_id = row["producer_ids"].split("|")[0]
        ledger = self.ledger.copy()
        del ledger[producer_id]
        with self.assertRaisesRegex(ValueError, "opaque: missing shader producer " + re.escape(producer_id)):
            producer_files(row, ledger)

    def test_dangling_visual_identifier_is_rejected(self):
        row = dict(self.passes["opaque"])
        row["related_visual_cases"] += "|S0-V99"
        with self.assertRaisesRegex(ValueError, "opaque: unknown visual trace S0-V99"):
            visual_links(row, self.visual)


if __name__ == "__main__":
    unittest.main()
