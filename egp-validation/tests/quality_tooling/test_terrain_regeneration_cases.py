"""Source controls for the checked World terrain regeneration fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "egp-validation/tests/native_world/terrain_regeneration_cases.h"
BRIDGE = ROOT / "egp-engine/core/egp_world/terrain_regeneration.h"
SIGNATURE = (
    "inline std::optional<Grid> regenerate("
    "const World &active, const TerrainService &owner, const GridRequest &request)"
)


BATCH = "struct Batch"
FINITE = "inline bool finite_height(float value)"
REFERENCE = "inline bool reference_batch(Batch &batch)"
CROP = "inline bool matches(const Batch &batch, const Grid &grid, int origin)"
VERIFIED = "inline bool verified(const Batch &batch)"
REFUSED = "inline bool refused_start(const World &world, const GridRequest &request)"
EXERCISE = "inline bool exercise(Batch &batch)"
ENTRY = "inline bool run_terrain_regeneration_cases()"


EXPECTED = {
    BATCH: """
        std::array<float, 63 * 32> reference;
        std::optional<Grid> left, repeat, right, recovered, recovered_right;
    """,
    FINITE: """
        return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
    """,
    REFERENCE: """
        auto oracle = FastNoise::New<FastNoise::Simplex>();
        if (!oracle || !oracle.unique()) {
            return false;
        }
        oracle->SetScale(100.0f);
        batch.reference.fill(std::bit_cast<float>(std::uint32_t{ 0x7fc00000u }));
        const auto range = oracle->GenUniformGrid2D(batch.reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337);
        float low = batch.reference.front(), high = low;
        for (float value : batch.reference) {
            if (!finite_height(value)) {
                return false;
            }
            if (value < low) {
                low = value;
            }
            if (value > high) {
                high = value;
            }
        }
        return low < high && finite_height(range.min) && finite_height(range.max) && range.min == low && range.max == high;
    """,
    CROP: """
        if (grid.origin_x != origin || !finite_height(grid.minimum) || !finite_height(grid.maximum)) {
            return false;
        }
        float low = batch.reference[origin], high = low;
        for (int z = 0; z < 32; ++z) {
            for (int x = 0; x < 32; ++x) {
                const float expected = batch.reference[z * 63 + origin + x];
                const float actual = grid.heights[z * 32 + x];
                if (!finite_height(actual) || actual != expected) {
                    return false;
                }
                if (expected < low) {
                    low = expected;
                }
                if (expected > high) {
                    high = expected;
                }
            }
        }
        return low < high && grid.minimum == low && grid.maximum == high;
    """,
    VERIFIED: """
        if (!batch.left || !batch.repeat || !batch.right || !batch.recovered || !batch.recovered_right ||
                !matches(batch, *batch.left, 0) || !matches(batch, *batch.repeat, 0) ||
                !matches(batch, *batch.right, 31) || !matches(batch, *batch.recovered, 0) ||
                !matches(batch, *batch.recovered_right, 31)) {
            return false;
        }
        bool varied = false;
        for (int z = 0; z < 32; ++z) {
            const float seam = batch.left->heights[z * 32 + 31];
            if (seam != batch.right->heights[z * 32] ||
                    batch.recovered->heights[z * 32 + 31] != batch.recovered_right->heights[z * 32]) {
                return false;
            }
            varied |= seam != batch.left->heights[31];
        }
        return varied;
    """,
    REFUSED: """
        TerrainService owner;
        bool hidden = false;
        Lifecycle graph({ owner.registration(), { "late", { "egp_terrain" }, [&]() {
            hidden = !regenerate(world, owner, request);
            return false;
        }, []() {} } });
        return !regenerate(world, owner, request) && !owner.start(graph) && hidden &&
                graph.state() == Lifecycle::State::Failed && !regenerate(world, owner, request);
    """,
    EXERCISE: """
        TypeRegistry types;
        const auto recipe = terrain::current_identity();
        const auto binding = terrain::GeneratorBinding::make(recipe);
        if (!binding || !types.freeze()) {
            return false;
        }
        CheckpointScene scene(types, *binding), plain(types);
        const Handle original = scene.world().create(10, { 2, 3, 4 });
        const auto saved = scene.capture(7);
        const auto ordinary = plain.capture(7);
        const GridRequest issued{ scene.world().epoch(), recipe, Tile::Left };
        if (!scene.world().alive(original) || !saved || saved->generator != recipe || !ordinary || ordinary->generator ||
                !plain.restore(*ordinary, 7) || !refused_start(scene.world(), issued)) {
            return false;
        }

        TerrainService owner;
        std::optional<GridRequest> stopping_request;
        const Lifecycle *selected = nullptr;
        bool refused_stopping = false;
        unsigned shutdowns = 0;
        auto provider = owner.registration();
        provider.shutdown = [&, release = std::move(provider.shutdown)] {
            ++shutdowns;
            refused_stopping = stopping_request && selected && selected->state() == Lifecycle::State::Stopping &&
                    scene.world().epoch() == stopping_request->epoch && scene.world().generator() == stopping_request->expected &&
                    !regenerate(scene.world(), owner, *stopping_request);
            release();
        };
        Lifecycle graph({ std::move(provider) });
        selected = &graph;
        if (!owner.start(graph) || graph.state() != Lifecycle::State::Running || !reference_batch(batch)) {
            return false;
        }
        World peer(*binding);
        auto legacy = recipe;
        legacy.backend = GeneratorIdentity::Backend::FastNoiseLite;
        auto wrong_pin = recipe;
        wrong_pin.fastnoise2_revision[0] = '0';
        auto wrong_simd = recipe;
        wrong_simd.fastsimd_revision[0] = '0';
        auto equivalent = recipe;
        equivalent.seed = 1336;
        equivalent.seed_offset = 1;
        if (regenerate(plain.world(), owner, { plain.world().epoch(), recipe, Tile::Left }) ||
                regenerate(peer, owner, issued) || regenerate(scene.world(), owner, { 0, recipe, Tile::Left }) ||
                regenerate(scene.world(), owner, { issued.epoch, recipe, static_cast<Tile>(255) })) {
            return false;
        }
        for (const auto &invalid : { GeneratorIdentity{}, legacy, wrong_pin, wrong_simd, equivalent }) {
            if (terrain::GeneratorBinding::make(invalid) || regenerate(scene.world(), owner, { issued.epoch, invalid, Tile::Left })) {
                return false;
            }
        }

        batch.left = regenerate(scene.world(), owner, issued);
        batch.right = regenerate(scene.world(), owner, { issued.epoch, recipe, Tile::Right });
        auto mismatch = *saved;
        mismatch.generator = equivalent;
        if (scene.restore(mismatch, 7) || scene.world().epoch() != issued.epoch || !scene.world().alive(original) ||
                scene.restored_tick() || scene.capture(7) != saved) {
            return false;
        }
        batch.repeat = regenerate(scene.world(), owner, issued);
        if (!scene.restore(*saved, 7) || scene.restored_tick() != 7 || scene.world().epoch() == issued.epoch ||
                scene.world().alive(original) || !scene.world().alive(scene.world().find(10)) ||
                scene.capture(7) != saved || regenerate(scene.world(), owner, issued)) {
            return false;
        }
        const GridRequest fresh{ scene.world().epoch(), recipe, Tile::Left };
        batch.recovered = regenerate(scene.world(), owner, fresh);
        batch.recovered_right = regenerate(scene.world(), owner, { fresh.epoch, recipe, Tile::Right });
        if (!verified(batch)) {
            return false;
        }
        stopping_request = fresh;
        graph.stop();
        return shutdowns == 1 && refused_stopping && graph.state() == Lifecycle::State::Stopped &&
                !regenerate(scene.world(), owner, fresh);
    """,
    ENTRY: """
        namespace cases = egp::native_world_test::terrain_regeneration_cases;
        cases::Batch batch{};
        return cases::exercise(batch) && cases::verified(batch);
    """,
}


class TerrainRegenerationCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_body(self, signature, *mutations):
        actual = body(self.source, signature)
        expected = compact(EXPECTED[signature])
        self.assertEqual(actual, expected)
        for original, replacement in mutations:
            with self.subTest(body=signature, original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(actual.count(needle), 1)
                changed = actual.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, actual)
                with self.assertRaises(AssertionError):
                    self.assertEqual(changed, expected)

    def test_actual_const_bridge_and_independent_wide_oracle(self):
        self.assertIn(compact(SIGNATURE + " {"), compact(BRIDGE.read_text(encoding="utf-8")))
        self.assertIn(compact('#include "core/egp_world/terrain_regeneration.h"'), self.source)
        self.assertNotIn("sample_tile(", self.source)
        self.assertNotIn("owner.sample(", self.source)
        self.check_body(BATCH, ("std::array<float, 63 * 32> reference;", "const Grid &reference;"))
        self.check_body(FINITE, ("!= 0x7f800000u", "== 0x7f800000u"))
        self.check_body(
            REFERENCE,
            ("auto oracle = FastNoise::New<FastNoise::Simplex>();", "auto oracle = batch.left;"),
            ("!oracle || !oracle.unique()", "!oracle"),
            ("oracle->SetScale(100.0f);", "oracle->SetScale(1.0f);"),
            ("63, 32, 1.0f, 1.0f, 1337", "32, 63, 1.0f, 1.0f, 1337"),
            ("batch.reference.data()", "batch.left->heights.data()"),
            ("range.min == low && range.max == high", "range.min == range.max"),
            ("auto oracle = FastNoise::New<FastNoise::Simplex>();",
             "return true; auto oracle = FastNoise::New<FastNoise::Simplex>();"),
        )

    def test_full_crops_and_seam_survive_restore_and_teardown(self):
        self.check_body(
            CROP,
            ("float low = batch.reference[origin], high = low;", "float low = grid.minimum, high = low;"),
            ("batch.reference[z * 63 + origin + x]", "grid.heights[z * 32 + x]"),
            ("batch.reference[z * 63 + origin + x]", "batch.reference[z * 63 + x]"),
            ("int x = 0; x < 32", "int x = 0; x < 31"),
            ("int z = 0; z < 32", "int z = 0; z < 31"),
            ("!finite_height(actual) || actual != expected", "actual != expected"),
            ("grid.minimum == low && grid.maximum == high", "grid.minimum == grid.maximum"),
        )
        self.check_body(
            VERIFIED,
            ("!matches(batch, *batch.recovered, 0)", "!matches(batch, *batch.left, 0)"),
            ("!matches(batch, *batch.right, 31)", "!matches(batch, *batch.right, 0)"),
            ("!matches(batch, *batch.repeat, 0) ||", ""),
            ("batch.left->heights[z * 32 + 31]", "batch.left->heights[z * 32 + 30]"),
            ("seam != batch.right->heights[z * 32] ||", ""),
            ("return varied;", "return true;"),
        )
        self.check_body(
            ENTRY,
            ("cases::exercise(batch) && cases::verified(batch)", "cases::exercise(batch)"),
            ("cases::exercise(batch) && cases::verified(batch)", "cases::exercise(batch) || cases::verified(batch)"),
            ("cases::Batch batch{};", "return true; cases::Batch batch{};"),
        )

    def test_checked_request_admission_and_restore(self):
        self.check_body(
            REFUSED,
            ("hidden = !regenerate(world, owner, request);", "hidden = true;"),
            ("!owner.start(graph) && hidden", "owner.start(graph) || hidden"),
            ("graph.state() == Lifecycle::State::Failed", "graph.state() == Lifecycle::State::Stopped"),
        )
        self.check_body(
            EXERCISE,
            ("TypeRegistry types;", "return true; TypeRegistry types;"),
            ("World peer(*binding);", "World peer;"),
            ("regenerate(peer, owner, issued) ||", ""),
            ("regenerate(peer, owner, issued)", "regenerate(scene.world(), owner, issued)"),
            ("{ 0, recipe, Tile::Left }", "{ issued.epoch, recipe, Tile::Left }"),
            ("static_cast<Tile>(255)", "Tile::Left"),
            ("GeneratorIdentity{}, legacy, wrong_pin, wrong_simd, equivalent",
             "GeneratorIdentity{}, legacy, wrong_pin, wrong_pin, equivalent"),
            ("GeneratorIdentity{}, legacy, wrong_pin, wrong_simd, equivalent",
             "GeneratorIdentity{}, legacy, wrong_pin, wrong_simd, recipe"),
            ("equivalent.seed_offset = 1;", "equivalent.seed_offset = 0;"),
            ("{ issued.epoch, invalid, Tile::Left }", "{ issued.epoch, recipe, Tile::Left }"),
            ("mismatch.generator = equivalent;", "mismatch.generator = recipe;"),
            ("scene.capture(7) != saved) { return false; }", ") { return false; }"),
            ("batch.repeat = regenerate(scene.world(), owner, issued);", "batch.repeat = batch.left;"),
            ("scene.world().epoch() == issued.epoch", "scene.world().epoch() != issued.epoch"),
            ("scene.capture(7) != saved || regenerate(scene.world(), owner, issued)",
             "scene.capture(7) != saved"),
            ("const GridRequest fresh{ scene.world().epoch(), recipe, Tile::Left };",
             "const GridRequest fresh{ issued.epoch, recipe, Tile::Left };"),
            ("batch.recovered = regenerate(scene.world(), owner, fresh);", "batch.recovered = batch.repeat;"),
            ("if (!verified(batch)) { return false; }", ""),
            ("graph.stop();", "return true; graph.stop();"),
            ("&& !regenerate(scene.world(), owner, fresh);", ";"),
        )

    def test_restored_right_uses_fresh_epoch_and_independent_crop(self):
        right = "batch.recovered_right = regenerate(scene.world(), owner, { fresh.epoch, recipe, Tile::Right });"
        self.check_body(
            EXERCISE,
            (right, ""),
            (right, "batch.recovered_right = batch.right;"),
            (right, right.replace("fresh.epoch", "issued.epoch")),
            (right, right.replace("Tile::Right", "Tile::Left")),
            (right, right.replace("scene.world()", "peer")),
            (right, right.replace("owner", "TerrainService{}")),
        )
        crop = "!matches(batch, *batch.recovered_right, 31)"
        seam = "batch.recovered->heights[z * 32 + 31] != batch.recovered_right->heights[z * 32]"
        self.check_body(
            VERIFIED,
            ("!batch.recovered_right ||", ""),
            ("|| " + crop, ""),
            (crop, "!matches(batch, *batch.right, 31)"),
            (crop, "!matches(batch, *batch.recovered_right, 0)"),
            ("|| " + seam, ""),
            (seam, seam.replace("batch.recovered_right", "batch.right")),
        )

    def test_same_owner_refuses_during_stopping_before_release(self):
        probe = "!regenerate(scene.world(), owner, *stopping_request)"
        self.check_body(
            EXERCISE,
            ("selected = &graph;", ""),
            ("stopping_request = fresh;", ""),
            ("stopping_request = fresh;", "stopping_request = issued;"),
            ("selected->state() == Lifecycle::State::Stopping &&", ""),
            ("scene.world().epoch() == stopping_request->epoch &&", ""),
            ("scene.world().generator() == stopping_request->expected &&", ""),
            (probe, "true"),
            (probe, probe.replace("owner", "TerrainService{}")),
            (probe, probe.replace("scene.world()", "plain.world()")),
            (probe, probe.replace("*stopping_request", "issued")),
            (probe + "; release();", "(release(), " + probe + ");"),
            ("++shutdowns;", "++shutdowns; release();"),
            ("release();", ""),
            ("shutdowns == 1 &&", ""),
            ("refused_stopping &&", ""),
        )


if __name__ == "__main__":
    unittest.main()
