"""Link-input and quoted-header checks for the standalone runtime tag consumers."""

import re
import unittest

import test_native_world_graph as world_graph


WORLD = world_graph.WORLD
FIXTURES = world_graph.FIXTURES
POLICY = WORLD / "runtime_tag_policy.h"
NEW_RUNTIME_TARGETS = {"runtime": 19, "dedicated": 13, "dedicated_lifecycle": 13}
CHECKPOINT_TARGETS = {
    "session": 27, "continuity": 26, "transition": 19, "mutations": 19,
    "observers": 16, "component_switches": 20, "roundtrip": 17, "tags": 11,
}


SEQUENCE_PROVIDERS = ("behavior_sequence", "behavior_sequence_state", "standalone_sequence")
SEQUENCE_FIXTURES = ("behavior_sequence_cases.h", "sequence_resume_cases.h", "standalone_sequence_cases.h")
SESSION_TRANSITIVE_HEADERS = {
    *(WORLD / name for name in ("component_state.h", "field_migration.h", "scene_operations.h")),
    *(FIXTURES / f"{name}_cases.h" for name in ("standalone", "tick", "checkpoint", "frame", "play")),
}
METADATA_REACHABLE_COUNTS = {"dedicated": 19, "dedicated_lifecycle": 25}


class NativeRuntimeTagGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()
        self.rows = {row[0]: row for row in world_graph.ACTIVE + world_graph.LATER}
        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.archive = self.graph.entries(
            base, "add_files", [WORLD / "world.cpp", WORLD / "scheduler.cpp"]
        )

    def target_body(self, suffix):
        name = world_graph.target_name(suffix)
        return self.graph.targets(suffix, [name])[name]

    def check_inputs(self, suffix, body, direct_count, explicit_policy):
        _, driver, units, _ = self.rows[suffix]
        sequence = SEQUENCE_PROVIDERS if suffix == "session" else ()
        stems = dict.fromkeys((*units.split(), *world_graph.TAG_CHECKPOINT_UNITS, *sequence))
        expected = [WORLD / f"{unit}.cpp" for unit in stems]
        headers = [unit.with_suffix(".h") for unit in expected]
        headers.extend(world_graph.EXTRA_HEADERS.get(suffix, ()))
        if suffix == "session":
            headers.extend(FIXTURES / name for name in ("signal_progress_cases.h", *SEQUENCE_FIXTURES))
        if suffix in METADATA_REACHABLE_COUNTS:
            headers.append(WORLD / "behavior_player.h")
        if suffix in world_graph.PARTICIPANT_TARGETS:
            headers.append(WORLD / "physics_participant.h")
        declares_policy = 'path.join(world, "runtime_tag_policy.h")' in body
        if (explicit_policy or declares_policy) and POLICY not in headers:
            headers.append(POLICY)
        expected.append((WORLD if suffix == "dedicated" else FIXTURES) / f"{driver}.cpp")

        direct = self.graph.entries(body, "add_files", expected)
        declared = self.graph.entries(body, "add_headerfiles", list(dict.fromkeys(headers)))
        self.assertEqual(len(direct), direct_count)
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        inherited = self.archive if suffix in world_graph.LATER_ARCHIVE_TARGETS else []
        dependencies = re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body)
        self.assertEqual(len(dependencies), len(re.findall(r"\badd_deps\s*\(", body)))
        self.assertEqual(dependencies, ["egp-world"] if inherited else [])
        self.assertFalse(set(direct).intersection(inherited), "archive unit repeated in direct sources")
        closure = self.graph.headers([*direct, *inherited])
        self.assertTrue(set(declared) <= closure)
        self.assertIn(POLICY, closure, "runtime policy must come from the real include tree")
        if suffix == "session":
            self.assertEqual(direct[-5:], [
                *(WORLD / f"{stem}.cpp" for stem in ("behavior_player", *SEQUENCE_PROVIDERS)),
                FIXTURES / "session.cpp",
            ])
            self.assertEqual(declared[-4:], [
                FIXTURES / name for name in ("signal_progress_cases.h", *SEQUENCE_FIXTURES)
            ])
            self.assertEqual((len(inherited), len(declared), len(closure)), (0, 51, 59))
            self.assertEqual(closure - set(declared), SESSION_TRANSITIVE_HEADERS)
        if suffix in METADATA_REACHABLE_COUNTS:
            self.assertEqual(len(closure), METADATA_REACHABLE_COUNTS[suffix])
            self.assertTrue(closure.isdisjoint(WORLD / f"{stem}.h" for stem in SEQUENCE_PROVIDERS))
        return inherited, closure, declared

    def test_three_runtime_graphs_link_both_tag_providers(self):
        for suffix, count in NEW_RUNTIME_TARGETS.items():
            with self.subTest(target=suffix):
                inherited, closure, _ = self.check_inputs(suffix, self.target_body(suffix), count, True)
                print(f"{suffix}: {count} direct, {len(inherited)} inherited, {len(closure)} reachable headers")

    def test_checkpoint_consumers_resolve_runtime_policy_transitively(self):
        for suffix, count in CHECKPOINT_TARGETS.items():
            with self.subTest(target=suffix):
                inherited, closure, declared = self.check_inputs(suffix, self.target_body(suffix), count, suffix == "session")
                print(f"{suffix}: {count} direct, {len(inherited)} inherited, {len(closure)} reachable headers"
                      f"{', policy not explicitly declared' if POLICY not in declared else ''}")

    def test_session_requires_unique_sequence_providers_and_headers(self):
        body = self.target_body("session")
        count = CHECKPOINT_TARGETS["session"]
        self.check_inputs("session", body, count, True)
        paths = [
            *(f'path.join(world, "{stem}.{ext}")' for stem in SEQUENCE_PROVIDERS for ext in ("cpp", "h")),
            *(f'path.join(root, "{(FIXTURES / name).as_posix()}")' for name in SEQUENCE_FIXTURES),
            'path.join(world, "runtime_tag_policy.h")',
        ]
        for path in paths:
            self.assertEqual(body.count(path), 1)
            original = re.search(rf"{re.escape(path)},?", body)[0]
            for replacement in ("", f"{path}, {original}"):
                with self.subTest(path=path, replacement=replacement), self.assertRaises(AssertionError):
                    self.check_inputs("session", body.replace(original, replacement, 1), count, True)

    def test_runtime_policy_uses_owned_tags_and_checks_restore_presence(self):
        policy = self.graph.headers([POLICY])
        self.assertIn(WORLD / "sparse_tags.h", policy)
        runtime = world_graph.cpp(WORLD / "world_runtime.cpp")
        checkpoint = world_graph.cpp(WORLD / "checkpoint.cpp")
        tag_state = world_graph.cpp(WORLD / "tag_snapshot.cpp")
        sparse_tags = world_graph.cpp(WORLD / "sparse_tags.cpp")
        restore = world_graph.cpp(WORLD / "runtime_restore.cpp")
        runtime_header = world_graph.cpp(WORLD / "world_runtime.h")
        restore_header = world_graph.cpp(WORLD / "runtime_restore.h")
        self.assertIn("std::optional<RuntimeTags> tags", runtime_header)
        self.assertIn("std::optional<TagPolicy> policy", restore_header)
        self.assertIn("TagState::create(*scene, *schema, config.policy.declarations, config.policy.capacity)", runtime)
        self.assertIn("members.contains(owner, seed.tag) || !members.add(owner, seed.tag)", runtime)
        self.assertIn("tags->store().prune_stale()", runtime)
        self.assertIn("TagState::create(active->world, registry, ids, capacity)", checkpoint)
        self.assertIn("active->tags->stage(replacement->world, saved.tags)", checkpoint)
        self.assertIn("TagState::stage(", tag_state)
        self.assertIn("SparseTags::SparseTags(", sparse_tags)
        self.assertIn("saved.tags.has_value() != policy.has_value()", restore)
        self.assertLess(restore.index("scene.configure_tags(policy->declarations, policy->capacity)"),
                        restore.index("scene.restore(saved, clock->completed())"))
        self.assertIn("tags->prune_stale()", restore)

    def test_rejects_stale_duplicate_and_undeclared_policy_inputs(self):
        for suffix, count in NEW_RUNTIME_TARGETS.items():
            body = self.target_body(suffix)
            self.check_inputs(suffix, body, count, True)
            mutations = [
                ('path.join(world, "tag_snapshot.cpp"),', ''),
                ('path.join(world, "sparse_tags.cpp"),', ''),
                ('path.join(world, "sparse_tags.cpp"),',
                 'path.join(world, "sparse_tags.cpp"), path.join(world, "sparse_tags.cpp"),'),
                ('path.join(world, "runtime_tag_policy.h"),', ''),
                ('path.join(world, "physics_participant.h"),', ''),
            ]
            if suffix == "runtime":
                mutations.append(('path.join(world, "checkpoint.cpp"),', ''))
            for original, replacement in mutations:
                with self.subTest(target=suffix, mutation=original, replacement=replacement):
                    self.assertIn(original, body)
                    with self.assertRaises(AssertionError):
                        self.check_inputs(suffix, body.replace(original, replacement, 1), count, True)


if __name__ == "__main__":
    unittest.main()
