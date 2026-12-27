"""Source controls for the single-resident scene cook cache."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"


class SceneCookCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache = cls.read("scene_cook_cache.h")
        cls.cooked = cls.read("cooked_scene.h")

    @staticmethod
    def read(name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_eligibility_precedes_hit_and_only_a_counted_miss_can_publish(self):
        def verify(source):
            self.assertEqual(source, compact("""
                if (!selection.current(history)) { return {}; }
                if (resident && resident->producer == &cook_entry && resident->version == producer_version &&
                        resident->schema == schema_version && same_selection(resident->selection, selection) &&
                        same_source(history.current(), *resident->product.get())) {
                    return { Outcome::Hit, resident->product };
                }
                if (calls == (std::numeric_limits<std::uint64_t>::max)()) { return {}; }
                ++calls;
                auto product = cook_entry(history, selection);
                if (!product || !product->get()) { return {}; }
                auto candidate = std::make_unique<const Entry>(selection, *product);
                resident.swap(candidate);
                return { Outcome::Produced, std::move(product) };
            """))

        require_order(
            self.cache,
            "enum class Outcome { Refused, Produced, Hit };",
            "Outcome outcome = Outcome::Refused;",
            "std::optional<CookedScene> product{};",
            "std::uint64_t producer_calls() const noexcept { return calls; }",
        )
        self.check_mutations(
            body(self.cache, "Result cook("), verify,
            ("if (!selection.current(history)) { return {}; }",
             "if (!selection.current(history) && !resident) { return {}; }"),
            ("|| !product->get()", ""),
            ("&& same_source(history.current(), *resident->product.get())", ""),
            ("return { Outcome::Hit, resident->product };", "++calls; return { Outcome::Hit, resident->product };"),
            ("resident->producer == &cook_entry &&", ""),
            ("resident->schema == schema_version &&", ""),
            ("++calls; auto product = cook_entry(history, selection);", "auto product = cook_entry(history, selection);"),
            ("auto product = cook_entry(history, selection);", "auto product = std::optional<CookedScene>{};"),
            ("if (!product || !product->get()) { return {}; }",
             "if (!product || !product->get()) { resident.reset(); return {}; }"),
            ("if (!product || !product->get()) { return {}; }",
             "if (!product || !product->get()) { return { Outcome::Hit, resident->product }; }"),
            ("resident.swap(candidate);", "resident.swap(candidate); resident.swap(candidate);"),
            ("auto candidate = std::make_unique<const Entry>(selection, *product);",
             "resident.reset(); auto candidate = std::make_unique<const Entry>(selection, *product);"),
        )

    def test_selection_owns_history_identity_and_retains_complete_key_and_assignments(self):
        def selection(source):
            require_order(
                source,
                "owner(history.revision() == expected_revision ? history.identity : nullptr),",
                "revision(expected_revision), entry(pin), instance(scene), root(std::move(root_key)),",
                "root_id(stable_root), assigned(std::move(bindings))",
                "friend class SceneCookCache;",
                "return owner == history.identity && revision == history.revision();",
                "std::shared_ptr<const int> owner;",
                "std::map<Key, StableId> assigned;",
            )

        def resident(source):
            require_order(
                source,
                "decltype(&cook_entry) producer = &cook_entry;",
                "std::uint32_t version = producer_version;",
                "std::uint32_t schema = schema_version;",
                "CookSelection selection;",
                "CookedScene product;",
                "selection(request), product(scene)",
            )

        def key(source):
            self.assertEqual(source, compact("""
                return a.owner == b.owner && a.revision == b.revision &&
                        a.entry.doc == b.entry.doc && a.entry.revision == b.entry.revision &&
                        a.instance == b.instance && a.root_id == b.root_id && same_key(a.root, b.root) &&
                        std::equal(a.assigned.begin(), a.assigned.end(), b.assigned.begin(), b.assigned.end(),
                            [](const auto &left, const auto &right) {
                                return left.second == right.second && same_key(left.first, right.first);
                            });
            """))

        self.check_mutations(
            body(self.cooked.split("classCookSelection;", 1)[-1], "class CookSelection"), selection,
            ("history.revision() == expected_revision ? history.identity : nullptr", "history.identity"),
            ("owner == history.identity", "*owner == *history.identity"),
            ("&& revision == history.revision()", ""),
            ("std::shared_ptr<const int> owner;", "const int *owner;"),
            ("friend class SceneCookCache;", ""),
        )
        self.check_mutations(
            body(self.cache, "struct Entry"), resident,
            ("CookSelection selection;", "const CookSelection &selection;"),
            ("CookedScene product;", "const CookedScene &product;"),
        )
        self.assertEqual(body(self.cache, "bool same_key("), compact("return !(a < b) && !(b < a);"))
        self.check_mutations(
            body(self.cache, "bool same_selection("), key,
            ("a.owner == b.owner &&", ""),
            ("&& a.entry.revision == b.entry.revision", ""),
            ("&& same_key(a.root, b.root)", ""),
            ("b.assigned.begin(), b.assigned.end(),", "b.assigned.begin(),"),
            ("left.second == right.second &&", ""),
        )

    def test_same_revision_requires_ordered_live_roles_and_exact_placement(self):
        def verify(source):
            self.assertEqual(source, compact("""
                const Scene &source = draft.scene();
                if (!source.roles || source.entry.doc != saved.entry.doc || source.entry.revision != saved.entry.revision ||
                        source.instance != saved.instance || source.roles->nodes.size() != saved.nodes.size()) {
                    return false;
                }
                const auto &roles = *source.roles;
                const auto same_task = [](const auto &a, const auto &b) {
                    return a.identity == b.identity && a.child_ids == b.child_ids && a.override_names == b.override_names;
                };
                const auto same_tree = [&](const SceneTree &a, const SceneTree &b) {
                    return a.root_task == b.root_task && same_task(a, b);
                };
                if (!std::equal(roles.trees.begin(), roles.trees.end(), saved.trees.begin(), saved.trees.end(), same_tree) ||
                        !std::equal(roles.sequences.begin(), roles.sequences.end(),
                                saved.sequences.begin(), saved.sequences.end(), same_task)) {
                    return false;
                }
                for (std::size_t i = 0; i < saved.nodes.size(); ++i) {
                    const auto &binding = roles.nodes[i];
                    const auto &node = saved.nodes[i];
                    if (!same_key(binding.key, node.binding.key) || binding.identity != node.binding.identity ||
                            binding.role != node.binding.role || binding.behavior_tree != node.binding.behavior_tree ||
                            draft.id(binding.key) != node.id) {
                        return false;
                    }
                    const auto member = draft.member(node.id);
                    if (!member || member->owner != node.member.owner || member->placed_root != node.member.placed_root ||
                            member->cell != node.member.cell || member->order != node.member.order) {
                        return false;
                    }
                }
                return draft.matches_activation(saved.scene);
            """))

        self.check_mutations(
            body(self.cache, "bool same_source("), verify,
            ("&& a.child_ids == b.child_ids", ""),
            ("a.child_ids == b.child_ids",
             "std::is_permutation(a.child_ids.begin(), a.child_ids.end(), b.child_ids.begin(), b.child_ids.end())"),
            ("&& a.override_names == b.override_names", ""),
            ("a.root_task == b.root_task &&", ""),
            ("saved.sequences.begin(), saved.sequences.end(), same_task",
             "saved.sequences.begin(), saved.sequences.end()"),
            ("roles.nodes[i]", "roles.nodes.front()"),
            ("|| binding.role != node.binding.role", ""),
            ("|| draft.id(binding.key) != node.id", ""),
            ("|| member->owner != node.member.owner", ""),
            ("|| member->placed_root != node.member.placed_root", ""),
            ("|| member->cell != node.member.cell", ""),
            ("|| member->order != node.member.order", ""),
            ("return draft.matches_activation(saved.scene);",
             "const auto rows = draft.activation_snapshot(); return rows && *rows == saved.scene;"),
        )

    def test_lookup_compares_all_ordered_records_without_copying(self):
        def activation(source):
            self.assertEqual(source, compact("return ready_for_activation() && records == expected;"))

        def ready(source):
            self.assertEqual(source, compact("return valid && unresolved.empty();"))

        def record(source):
            self.assertEqual(
                source, compact("return id == other.id && parent == other.parent && local == other.local;")
            )

        def local(source):
            self.assertEqual(source, compact("return x == other.x && y == other.y && z == other.z;"))

        draft = self.read("documents.h")
        world = self.read("world.h")
        self.assertIn(compact("Snapshot records;"), body(draft, "class Draft"))
        self.assertIn(compact("using Snapshot = std::vector<Record>;"), world)
        self.check_mutations(
            body(draft, "bool matches_activation(const Snapshot &expected) const"), activation,
            ("ready_for_activation() &&", ""),
            ("records == expected", "records.size() == expected.size()"),
            ("records == expected", "std::is_permutation(records.begin(), records.end(), expected.begin(), expected.end())"),
            ("records == expected", "std::equal(records.begin(), records.end(), expected.begin())"),
            ("records == expected", "assigned_rows(records) == assigned_rows(expected)"),
            ("return ready_for_activation() && records == expected;",
             "const auto rows = activation_snapshot(); return rows && *rows == expected;"),
        )
        self.check_mutations(
            body(draft, "bool ready_for_activation() const"), ready,
            ("valid && unresolved.empty()", "valid"),
            ("valid && unresolved.empty()", "unresolved.empty()"),
        )
        self.check_mutations(
            body(world, "bool operator==(const Record &other) const"), record,
            ("id == other.id &&", ""),
            ("parent == other.parent &&", ""),
            ("&& local == other.local", ""),
        )
        self.check_mutations(
            body(world, "bool operator==(const Vec3 &other) const"), local,
            ("&& z == other.z", ""),
        )

    def test_producer_gives_cache_an_independent_immutable_witness(self):
        def verify(source):
            require_order(
                source,
                "auto snapshot = draft.activation_snapshot();",
                "if (!snapshot) { return std::nullopt; }",
                "std::vector<CookedNode> nodes;",
                "for (const auto &binding : roles.nodes)",
                "const auto id = draft.id(binding.key);",
                "const auto member = draft.member(*id);",
                "nodes.push_back({ binding, *id, *member });",
                "return CookedScene({ source.entry, source.instance, selection.root_id, std::move(*snapshot), "
                "std::move(nodes), roles.trees, roles.sequences });",
            )

        self.assertEqual(
            body(self.read("documents.cpp"), "std::optional<Snapshot> Draft::activation_snapshot() const"),
            compact("if (!ready_for_activation()) { return std::nullopt; } return records;"),
        )
        require_order(
            self.cooked,
            "std::vector<CookedNode> nodes;",
            "std::vector<SceneTree> trees;",
            "std::vector<SceneSequence> sequences;",
            "data(std::make_shared<const Data>(std::move(value)))",
            "std::shared_ptr<const Data> data;",
        )
        self.check_mutations(
            body(self.cooked, "inline std::optional<CookedScene> cook_entry("), verify,
            ("auto snapshot = draft.activation_snapshot();", "auto snapshot = std::optional<Snapshot>{};"),
            ("if (!snapshot) { return std::nullopt; }", ""),
            ("nodes.push_back({ binding, *id, *member });", "nodes.push_back({ binding, *id, {} });"),
            ("std::move(nodes), roles.trees, roles.sequences", "std::move(nodes), {}, roles.sequences"),
            ("selection.root_id, std::move(*snapshot)", "selection.root_id, {}"),
        )


if __name__ == "__main__":
    unittest.main()
