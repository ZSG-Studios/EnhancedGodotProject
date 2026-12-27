"""Portable source controls for private same-World cell tag staging."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
HEADER = WORLD / "sparse_tags.h"
PRODUCER = WORLD / "sparse_tags.cpp"
STAGE = "bool SparseTags::stage_reload("
PUBLISH = "void SparseTags::publish_reload(Reload &staged) noexcept"


class CellTagStagingTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_level_transition_can_stage_a_noncopyable_candidate(self):
        def verify(source):
            definition = body(source, "class SparseTags")
            public, separator, private = definition.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotRegex(public, r"stage_reload|publish_reload|Reload")
            self.assertNotRegex(private, r"public:|protected:")
            self.assertEqual(private.count("friendclass"), 1)
            self.assertEqual(body(private, "struct Reload"), compact("""
                std::map<TagId, Column> columns;
                std::size_t stored = 0;
                std::uint64_t changes = 0;
                std::vector<std::pair<StableId, Handle *>> bindings;
                Reload() = default;
                Reload(const Reload &) = delete;
                Reload &operator=(const Reload &) = delete;
            """))
            require_order(
                private,
                "friend class LevelTransition;",
                """[[nodiscard]] bool stage_reload(std::span<const std::pair<TagId, StableId>> pairs,
                        std::size_t other_dormant, Reload &out) const;""",
                "void publish_reload(Reload &staged) noexcept;",
                "TypeRegistry::TagClaim declaration;",
                "const World &world;",
                "const std::size_t limit;",
            )

        self.check_mutations(
            HEADER, verify,
            ("private:", "public:"),
            ("friend class LevelTransition;", "friend class World;"),
            ("friend class LevelTransition;", "friend class LevelTransition; friend class Standalone;"),
            ("Reload(const Reload &) = delete;", "Reload(const Reload &) = default;"),
            ("Reload &operator=(const Reload &) = delete;", "Reload &operator=(const Reload &) = default;"),
            ("Reload() = default;", "Reload() = default; Reload(Reload &&) = default;"),
            ("struct Reload { std::map<TagId, Column> columns;",
             "struct Reload { std::map<TagId, Column> &columns;"),
            ("std::size_t other_dormant, Reload &out) const;",
             "std::size_t other_dormant, Reload &out);"),
            ("void publish_reload(Reload &staged) noexcept;", "void publish_reload(Reload &staged);"),
        )

    def test_preflight_tallies_live_incoming_and_dormant_rows_on_private_copy(self):
        def verify(source):
            stage = body(source, STAGE)
            self.assertTrue(stage.startswith(compact("""
                if (!initialized || other_dormant > limit || pairs.size() > limit - other_dormant) {
                    return false;
                }
                Reload candidate;
                candidate.columns = columns;
                candidate.stored = stored;
                candidate.changes = changes;
                for (auto &[tag, column] : candidate.columns) {
                    const auto removed = std::erase_if(column.owners, [this](const auto &row) {
                        return !world.alive(row.second);
                    });
                    candidate.stored -= removed;
                    candidate.changes += removed;
                    column.changes += removed;
                }
                const auto remaining = UINT64_MAX - candidate.changes;
                if (candidate.stored > limit - other_dormant - pairs.size() || candidate.stored > remaining ||
                    pairs.size() + other_dormant > (remaining - candidate.stored) / 2) {
                    return false;
                }
                candidate.bindings.reserve(pairs.size());
            """)))

        self.check_mutations(
            PRODUCER, verify,
            ("!initialized || other_dormant > limit", "other_dormant > limit"),
            ("|| other_dormant > limit", ""),
            ("|| pairs.size() > limit - other_dormant", ""),
            ("Reload candidate;", "Reload &candidate = out;"),
            ("candidate.columns = columns;", "candidate.columns = std::move(columns);"),
            ("for (auto &[tag, column] : candidate.columns)", "for (auto &[tag, column] : columns)"),
            ("candidate.stored -= removed;", ""),
            ("candidate.changes += removed;", ""),
            ("candidate.changes += removed; column.changes += removed;", "candidate.changes += removed;"),
            ("candidate.stored > limit - other_dormant - pairs.size()", "candidate.stored > limit - pairs.size()"),
            ("|| candidate.stored > remaining", ""),
            ("pairs.size() + other_dormant > (remaining - candidate.stored) / 2",
             "pairs.size() > remaining - candidate.stored"),
            ("const auto remaining = UINT64_MAX - candidate.changes;", "const auto remaining = UINT64_MAX - changes;"),
        )

    def test_canonical_pairs_are_bound_only_after_all_preflight_and_output_is_atomic(self):
        def verify(source):
            stage = body(source, STAGE)
            after_reserve = stage.partition(compact("candidate.bindings.reserve(pairs.size());"))[2]
            self.assertEqual(after_reserve, compact("""
                std::pair<TagId, StableId> previous{};
                for (const auto &pair : pairs) {
                    const auto &[tag, id] = pair;
                    auto column = candidate.columns.find(tag);
                    if (pair <= previous || !id || column == candidate.columns.end() || world.find(id) != Handle{}) {
                        return false;
                    }
                    auto [entry, inserted] = column->second.owners.try_emplace(id, Handle{});
                    if (!inserted) { return false; }
                    candidate.bindings.emplace_back(id, &entry->second);
                    ++column->second.changes;
                    ++candidate.changes;
                    ++candidate.stored;
                    previous = pair;
                }
                out.columns.swap(candidate.columns);
                out.bindings.swap(candidate.bindings);
                out.stored = candidate.stored;
                out.changes = candidate.changes;
                return true;
            """))
            self.assertEqual(stage.count("out."), 4)

        self.check_mutations(
            PRODUCER, verify,
            ("candidate.bindings.reserve(pairs.size());", ""),
            ("pair <= previous", "pair < previous"),
            ("|| !id || column == candidate.columns.end()", "|| column == candidate.columns.end()"),
            ("|| column == candidate.columns.end()", ""),
            ("|| world.find(id) != Handle{}", ""),
            ("column->second.owners.try_emplace(id, Handle{})", "column->second.owners.try_emplace(id, world.find(id))"),
            ("if (!inserted) { return false; }", "if (!inserted) { continue; }"),
            ("candidate.bindings.emplace_back(id, &entry->second);", ""),
            ("++column->second.changes;", ""),
            ("++candidate.changes;", ""),
            ("++candidate.stored;", ""),
            ("previous = pair;", ""),
            ("for (const auto &pair : pairs) {", "out.columns.swap(candidate.columns); for (const auto &pair : pairs) {"),
            ("out.bindings.swap(candidate.bindings);", ""),
        )

    def test_publish_binds_preallocated_nodes_and_cannot_refuse_after_commit(self):
        def verify(source):
            self.assertEqual(body(source, PUBLISH), compact("""
                static_assert(noexcept(columns.swap(staged.columns)));
                for (const auto &[id, handle] : staged.bindings) { *handle = world.find(id); }
                columns.swap(staged.columns);
                stored = staged.stored;
                changes = staged.changes;
            """))

        self.check_mutations(
            PRODUCER, verify,
            (PUBLISH, "void SparseTags::publish_reload(Reload &staged)"),
            ("static_assert(noexcept(columns.swap(staged.columns)));", ""),
            ("*handle = world.find(id);", "*handle = Handle{};"),
            ("*handle = world.find(id);", "*handle = world.find(id); if (!*handle) { return; }"),
            ("columns.swap(staged.columns);", "columns = staged.columns;"),
            ("columns.swap(staged.columns);", "columns.swap(staged.columns); staged.bindings.reserve(64);"),
            ("stored = staged.stored;", ""),
            ("changes = staged.changes;", "++changes;"),
        )


if __name__ == "__main__":
    unittest.main()
