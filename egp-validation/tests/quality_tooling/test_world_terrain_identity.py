"""Portable source contracts for checked terrain ownership in the existing World."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class WorldTerrainIdentityTests(unittest.TestCase):
    def check(self, filename, verify, *mutations):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(file=filename, original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_exact_recipe_can_issue_a_binding(self):
        def verify(source):
            self.assertIn('#include"terrain_identity.h"', source)
            self.assertNotRegex(source, r"FastNoise|FastSIMD|terrain_(sampler|service)")
            self.assertEqual(body(source, "class GeneratorBinding"), compact("""
                public:
                    [[nodiscard]] static constexpr std::optional<GeneratorBinding> make(GeneratorIdentity identity) noexcept;
                    [[nodiscard]] constexpr const GeneratorIdentity &identity() const noexcept { return recipe; }
                private:
                    explicit constexpr GeneratorBinding(GeneratorIdentity identity) noexcept : recipe(identity) {}
                    GeneratorIdentity recipe;
            """))
            self.assertEqual(body(source, "GeneratorBinding::make(GeneratorIdentity identity) noexcept"), compact("""
                if (identity != current_identity()) { return std::nullopt; }
                return GeneratorBinding(identity);
            """))

        self.check("world.h", verify,
                   ('"terrain_identity.h"', '"terrain_sampler.h"'),
                   ("public: [[nodiscard]] static constexpr", "public: GeneratorBinding() = default; [[nodiscard]] static constexpr"),
                   ("private: explicit constexpr", "public: explicit constexpr"),
                   ("GeneratorIdentity recipe;", "const GeneratorIdentity &recipe;"),
                   ("identity != current_identity()", "identity.seed != current_identity().seed"),
                   ("identity != current_identity()", "identity == current_identity()"),
                   ("return std::nullopt;", "return GeneratorBinding(current_identity());"),
                   ("return GeneratorBinding(identity);", "return GeneratorBinding({});"))

    def test_identity_is_owned_outside_replaceable_storage(self):
        def verify(source):
            world = body(source, "class World")
            self.assertEqual(world.count("public:"), 1)
            self.assertEqual(world.count("private:"), 1)
            require_order(world, "public:",
                          "explicit World(std::uint32_t generation_limit = UINT32_MAX);",
                          "explicit World(terrain::GeneratorBinding binding, std::uint32_t generation_limit = UINT32_MAX);",
                          "[[nodiscard]] const std::optional<terrain::GeneratorIdentity> &generator() const noexcept "
                          "{ return generator_identity; }",
                          "private:", "struct Storage", "friend class CheckpointScene;",
                          "bool restore_rows(const Snapshot &records, const std::vector<StableId> &reservations);",
                          "const std::uint32_t generation_limit;",
                          "std::optional<terrain::GeneratorIdentity> generator_identity{};", "Storage state;")
            self.assertNotIn("generator", body(world, "struct Storage").lower())
            # Account for every recipe reference, including inline writes or a second public accessor.
            self.assertEqual(world.count("generator_identity"), 2)
            self.assertEqual(world.count("terrain::"), 3)
            self.assertEqual(world.lower().count("generator"), 6)
            self.assertEqual(world.count("restore_rows"), 1)

        self.check("world.h", verify,
                   ("explicit World(terrain::GeneratorBinding binding,", "World(terrain::GeneratorIdentity binding,"),
                   ("&generator() const noexcept", "&generator() noexcept"),
                   ("return generator_identity;", "return terrain::current_identity();"),
                   ("generator_identity{};", "generator_identity{terrain::current_identity()};"),
                   ("struct Storage {", "struct Storage { std::optional<terrain::GeneratorIdentity> generator;"),
                   ("private: struct Slot", "void clear() { generator_identity.reset(); } private: struct Slot"),
                   ("private: struct Slot", "void bind(terrain::GeneratorBinding); private: struct Slot"),
                   ("friend class CheckpointScene;", "public:"),
                   ("Storage state;", "Storage state; bool restore_rows(const Snapshot &);"))

    def test_bound_constructor_preserves_epoch_and_limit(self):
        def verify(source):
            require_order(source, """
                World::World(std::uint32_t limit) : current_epoch(allocate_epoch()), generation_limit(limit) {}
                World::World(terrain::GeneratorBinding binding, std::uint32_t limit) : World(limit) {
                    generator_identity.emplace(binding.identity());
                }
            """)
            self.assertEqual(source.count("generator_identity"), 2)
            self.assertEqual(source.count("World::World("), 2)
            self.assertNotRegex(source, r"current_identity|FastNoise|terrain_(sampler|service)")

        self.check("world.cpp", verify,
                   ("current_epoch(allocate_epoch())", "current_epoch(1)"),
                   ("generation_limit(limit) {}", "generation_limit(limit) { generator_identity.emplace(); }"),
                   (": World(limit)", ": World()"),
                   ("generator_identity.emplace(binding.identity());", ""),
                   ("generator_identity.emplace(binding.identity());", "generator_identity.emplace(current_identity());"),
                   ("state = std::move(replacement);", "state = std::move(replacement); generator_identity.reset();"))

    def test_bare_restore_refuses_before_staging(self):
        def verify(source):
            self.assertEqual(body(source, "bool World::restore(const Snapshot &records)"),
                             compact("return restore_checkpoint(records, {});"))
            self.assertEqual(body(source, "bool World::restore_checkpoint("),
                             compact("return !generator_identity && restore_rows(records, reservations);"))
            self.assertEqual(source.count("restore_rows("), 2)
            rows = body(source, "bool World::restore_rows(")
            require_order(rows, "Storage replacement;", "for (StableId id : reservations)",
                          "if (id <= previous) { return false; }",
                          "replacement.retired_ids.emplace_hint(replacement.retired_ids.end(), id);",
                          "!append(replacement, records, nullptr)", "!reserve_more(journal, 1)",
                          "const auto fresh_epoch = allocate_epoch();", "if (!fresh_epoch) { return false; }",
                          "state = std::move(replacement);", "current_epoch = fresh_epoch;",
                          "journal.push_back({ EventKind::Restored, 0, 0 });", "return true;")
            self.assertNotIn("generator", rows.lower())

        self.check("world.cpp", verify,
                   ("return restore_checkpoint(records, {});", "return restore_rows(records, {});"),
                   ("!generator_identity &&", ""),
                   ("!generator_identity &&", "generator_identity &&"),
                   ("!generator_identity && restore_rows(records, reservations)", "restore_rows(records, reservations) && !generator_identity"),
                   ("restore_rows(records, reservations)", "restore_rows(records, {})"),
                   ("for (StableId id : reservations) { if (id <= previous)",
                    "for (StableId id : reservations) { if (id < previous)"),
                   ("current_epoch = fresh_epoch;", ""),
                   ("state = std::move(replacement);", "generator_identity.reset(); state = std::move(replacement);"))

    def test_structural_hash_remains_recipe_independent(self):
        def verify(source):
            digest = body(source, "std::uint64_t World::state_hash() const")
            self.assertNotRegex(digest.lower(), "generator|terrain|identity")
            require_order(digest, "word(1);", "word(size());", "word(key);", "word(entity.parent);",
                          "word(coordinate_bits(coordinate));", "return hash;")

        self.check("world.cpp", verify,
                   ("word(1);", "word(2);"),
                   ("word(size());", "word(size()); word(generator().has_value());"),
                   ("word(entity.parent);", "word(generator_identity->seed);"))


if __name__ == "__main__":
    unittest.main()
