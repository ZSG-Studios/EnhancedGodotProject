"""Portable source controls for exclusive-barrier character replacement."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
REPLACE = "Handle StructuralCommit::replace_leaf_impl("
RESERVE = "const auto &leaf = state.entities.at(old);"
PUBLISH = "if (!world.spawn_batch(spawn)) { return {}; }"


class CharacterReplacementTests(unittest.TestCase):
    def check_mutations(self, files, verify, *mutations):
        source = compact("\n".join((WORLD / file).read_text(encoding="utf-8") for file in files))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_public_entry_requires_the_exact_participants_and_frozen_store(self):
        def verify(source):
            declaration = body(source, "struct LeafReplacement")
            self.assertIn(compact("LeafParticipants participants = LeafParticipants::Unspecified;"), declaration)
            self.assertEqual(body(source, "static Handle replace_leaf("), compact("""
                if (request.participants != LeafParticipants::WorldAndComponentsOnly ||
                        &world != &store.world || !store.registry.frozen()) {
                    return {};
                }
                for (TypeId type : request.opaque_types) {
                    if (type == request.character_link || !store.accepts(type, StableId{})) {
                        return {};
                    }
                }
                return replace_leaf_impl(world, store, request);
            """))
            require_order(body(source, "class StructuralCommit"),
                          "public:", "static Handle replace_leaf(", "private:", "static Handle replace_leaf_impl(")
            require_order(
                body(source, "class World"),
                "private:", "struct Storage",
                "std::vector<std::uint32_t> available;",
                "std::set<StableId> retired_ids;",
                "friend class StructuralCommit;",
                "void release_leaf(StableId key);",
                "const std::uint32_t generation_limit;",
            )

        self.check_mutations(
            ("structural_batch.h", "world.h"), verify,
            ("LeafParticipants participants = LeafParticipants::Unspecified;",
             "LeafParticipants participants = LeafParticipants::WorldAndComponentsOnly;"),
            ("request.participants != LeafParticipants::WorldAndComponentsOnly ||", ""),
            ("&world != &store.world || !store.registry.frozen()", "!store.registry.frozen()"),
            ("&world != &store.world || !store.registry.frozen()", "&world != &store.world"),
            ("type == request.character_link ||", ""),
            ("|| !store.accepts(type, StableId{})", ""),
            ("private: static Handle replace_leaf_impl(", "public: static Handle replace_leaf_impl("),
            ("friend class StructuralCommit;", ""),
        )

    def test_preflight_preserves_exact_rows_without_pruning_or_retargeting_opaque_values(self):
        def verify(source):
            replacement = body(source, REPLACE)
            preflight, boundary, _ = replacement.partition(compact(RESERVE))
            self.assertTrue(boundary)
            self.assertEqual(preflight, compact("""
                const auto player = world.id(request.player);
                const auto old = world.id(request.character);
                const auto next = request.replacement;
                auto &state = world.state;
                if (!player || !old || player == old || !next || state.entities.contains(next) ||
                        state.retired_ids.contains(next) || !state.entities.at(old).children.empty()) {
                    return {};
                }
                const auto link = store.entries.find({ request.character_link, player });
                if (link == store.entries.end() || link->second.owner != request.player ||
                        !link->second.activation.enabled() || link->second.value != ComponentValue{ old }) {
                    return {};
                }
                const std::set<TypeId> opaque(request.opaque_types.begin(), request.opaque_types.end());
                if (opaque.size() != request.opaque_types.size()) { return {}; }
                std::set<TypeId> carry(request.carry_types.begin(), request.carry_types.end());
                if (carry.size() != request.carry_types.size()) { return {}; }
                decltype(store.entries) staged;
                for (const auto &[key, entry] : store.entries) {
                    const auto [type, owner] = key;
                    if (world.id(entry.owner) != owner || owner == next) { return {}; }
                    if (const auto *target = std::get_if<StableId>(&entry.value); target && !opaque.contains(type)) {
                        if (owner == old || *target == next || (*target == old && key != link->first)) {
                            return {};
                        }
                    }
                    if (owner == old) {
                        if (!carry.erase(type)) { return {}; }
                        staged.emplace(std::make_pair(type, next), entry);
                    }
                }
                if (!carry.empty()) { return {}; }
            """))

        self.check_mutations(
            ("structural_batch.cpp",), verify,
            ("world.id(request.player)", "world.id(request.character)"),
            ("player == old ||", ""),
            ("!next || state.entities.contains(next) ||", "!next ||"),
            ("state.retired_ids.contains(next) ||", ""),
            ("|| !state.entities.at(old).children.empty()", ""),
            ("link->second.owner != request.player ||", ""),
            ("!link->second.activation.enabled() ||", ""),
            ("|| link->second.value != ComponentValue{ old }", ""),
            ("if (opaque.size() != request.opaque_types.size()) { return {}; }", ""),
            ("if (carry.size() != request.carry_types.size()) { return {}; }", ""),
            ("world.id(entry.owner) != owner ||", ""),
            ("|| owner == next", ""),
            ("target && !opaque.contains(type)", "target && entry.activation.enabled() && !opaque.contains(type)"),
            ("target && !opaque.contains(type)", "target"),
            ("owner == old || *target == next ||", "*target == next ||"),
            ("owner == old || *target == next ||", "owner == old ||"),
            ("(*target == old && key != link->first)", "false"),
            ("if (!carry.erase(type)) { return {}; }", "carry.erase(type);"),
            ("staged.emplace(std::make_pair(type, next), entry);",
             "staged.emplace(std::make_pair(type, next), ComponentStore::Entry{ entry.owner, entry.value, {} });"),
            ("if (!carry.empty()) { return {}; }", ""),
            ("const auto link = store.entries.find({ request.character_link, player });",
             "store.prune_stale(); const auto link = store.entries.find({ request.character_link, player });"),
        )

    def test_retirement_and_both_events_are_staged_before_the_last_fallible_operation(self):
        def verify(source):
            replacement = body(source, REPLACE)
            _, boundary, after_reserve = replacement.partition(compact(RESERVE))
            self.assertTrue(boundary)
            staged, call, publication = after_reserve.partition(compact(PUBLISH))
            self.assertTrue(call)
            self.assertEqual(staged, compact("""
                const Snapshot spawn{ { next, leaf.parent, leaf.local } };
                std::set<StableId> retirement{ old };
                if (world.journal.max_size() - world.journal.size() < 2 ||
                        state.retired_ids.size() == state.retired_ids.max_size()) { return {}; }
                if (request.character.generation < world.generation_limit && state.available.empty()) {
                    state.available.reserve(1);
                }
                auto &events = world.journal;
                if (events.capacity() - events.size() < 2) {
                    const auto growth = std::min(events.capacity() / 2, events.max_size() - events.capacity());
                    events.reserve(std::max(events.size() + 2, events.capacity() + growth));
                }
            """))
            self.assertEqual(publication, compact("""
                const Handle fresh = world.find(next);
                state.retired_ids.merge(retirement);
                world.release_leaf(old);
                for (auto &[key, entry] : staged) {
                    entry.owner = fresh;
                    store.entries.erase({ key.first, old });
                }
                store.entries.merge(staged);
                std::get<StableId>(link->second.value) = next;
                return fresh;
            """))

        self.check_mutations(
            ("structural_batch.cpp",), verify,
            ("const Snapshot spawn{ { next, leaf.parent, leaf.local } };", "const Snapshot spawn{ { next, 0, leaf.local } };"),
            ("const Snapshot spawn{ { next, leaf.parent, leaf.local } };", "const Snapshot spawn{ { next, leaf.parent, {} } };"),
            ("std::set<StableId> retirement{ old };", "std::set<StableId> retirement{ next };"),
            ("std::set<StableId> retirement{ old };", "state.retired_ids.insert(old); std::set<StableId> retirement;"),
            ("world.journal.max_size() - world.journal.size() < 2", "world.journal.max_size() - world.journal.size() < 1"),
            ("|| state.retired_ids.size() == state.retired_ids.max_size()", ""),
            ("request.character.generation < world.generation_limit", "request.character.generation <= world.generation_limit"),
            ("&& state.available.empty()", "&& !state.available.empty()"),
            ("events.size() + 2", "events.size() + 1"),
            (PUBLISH, "world.release_leaf(old); " + PUBLISH),
            ("state.retired_ids.merge(retirement); world.release_leaf(old);", "world.release_leaf(old); state.retired_ids.merge(retirement);"),
            ("state.retired_ids.merge(retirement);", "state.retired_ids.insert(old);"),
            ("entry.owner = fresh;", "entry.owner = request.character;"),
            ("store.entries.erase({ key.first, old });", "store.entries.erase({ key.first, next });"),
            ("store.entries.merge(staged); std::get<StableId>(link->second.value) = next;",
             "std::get<StableId>(link->second.value) = next; store.entries.merge(staged);"),
            ("std::get<StableId>(link->second.value) = next;", "link->second = ComponentStore::Entry{ request.player, next, {} };"),
            ("return fresh;", "if (!fresh.epoch) { return {}; } return fresh;"),
        )


if __name__ == "__main__":
    unittest.main()
