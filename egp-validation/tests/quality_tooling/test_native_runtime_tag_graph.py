"""Link-input and quoted-header checks for the standalone runtime tag consumers."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


WORLD = world_graph.WORLD
FIXTURES = world_graph.FIXTURES
POLICY = WORLD / "runtime_tag_policy.h"
NEW_RUNTIME_TARGETS = {"runtime": 19, "dedicated": 13, "dedicated_lifecycle": 14}
CHECKPOINT_TARGETS = {
    "session": 32, "continuity": 26, "transition": 20, "mutations": 19,
    "observers": 16, "component_switches": 20, "roundtrip": 17, "tags": 11, "references": 36,
}

LINK_CARRIER_HEADERS = ("cell_link_values.h", "authoring_reference.h")
REFERENCE_PROVIDERS = ("cell_link", "timers", "timed_level")
TRIP_PROVIDERS = (
    "lifecycle", "system_graph", "world_runtime", "standalone", "runtime_restore",
    "runtime_timers", "structural_batch", "character_receiver", "character_publication",
)
TRIP_PROVIDER_HEADERS = (
    "behavior_player.h", "character_publication.h", "character_receiver.h", "cooked_scene.h",
    "physics_participant.h", "runtime_restore.h", "runtime_timers.h", "standalone.h",
    "step_timeline.h", "structural_batch.h", "tick_schedule.h",
)
ARRIVAL_PROVIDER = "character_arrival"
ARRIVAL_CHILDREN = (
    "character_arrival", "character_arrival_horizon", "character_arrival_marker", "character_arrival_marker_refusal",
)
ARRIVAL_CASE_HEADERS = tuple(f"{name}_cases.h" for name in ARRIVAL_CHILDREN)
ARRIVAL_SETUP_HEADER = "character_arrival_horizon_setup.h"
ARRIVAL_FIXTURE_TAIL = (ARRIVAL_CASE_HEADERS[0], ARRIVAL_SETUP_HEADER, *ARRIVAL_CASE_HEADERS[1:])
REFERENCES_LATE_PROVIDERS = (*REFERENCE_PROVIDERS, *TRIP_PROVIDERS, ARRIVAL_PROVIDER)
REFERENCES_PROVIDER_HEADERS = (*TRIP_PROVIDER_HEADERS, f"{ARRIVAL_PROVIDER}.h")
TRIP_CHILDREN = ("character_trip", "character_trip_rejection", "character_trip_history")
TRIP_CASE_HEADERS = tuple(f"{name}_cases.h" for name in TRIP_CHILDREN)
TRIP_FIXTURE_TAIL = ("character_receiver_cases.h", "character_authored_donor.h", *TRIP_CASE_HEADERS)
TIMED_LEVEL_CHILDREN = ("cell_timer_contrast", "timed_level", "timed_level_rejection")
ROLE_EDIT_HEADERS = ("character_authored_source.h", "character_role_edit_cases.h")
REFERENCE_LINK_CHILDREN = (
    "cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
    *TIMED_LEVEL_CHILDREN, *TRIP_CHILDREN, *ARRIVAL_CHILDREN,
)
LINK_HEADER_BLOCKS = {
    "continuity": LINK_CARRIER_HEADERS,
    "component_switches": (*LINK_CARRIER_HEADERS, "document_history.h"),
    "transition": ("document_history.h", "authoring_reference.h", "cell_link_values.h"),
    "references": ("cell_link_values.h", "cell_link.h", "fixed_step.h", "timers.h", "timed_level.h"),
}
CHARACTER_FIXTURE_TAILS = {
    "mutations": ("character_timer_cases.h",),
    "component_switches": (
        "character_replacement_cases.h", "character_replacement_rejection_cases.h",
        "character_replacement_slots_cases.h",
    ),
}
CHARACTER_TAIL_BOUNDARIES = {
    "mutations": "scene_operations.h",
    "component_switches": "component_state.h",
}
TRANSITION_RECONSTRUCTION_RESULTS = ("save_reconstruct", "save_reconstruct_negative", "save_duration")
LINK_FIXTURE_TAILS = {
    **CHARACTER_FIXTURE_TAILS,
    "transition": ("cell_resume_continuity_cases.h", "cell_link_inputs.h",
                   "terrain_transition_cases.h", "terrain_resume_cases.h", "cell_move_value_cases.h",
                   *(f"{name}_cases.h" for name in TRANSITION_RECONSTRUCTION_RESULTS)),
    "references": (
        "cell_link_inputs.h", "cell_link_value_cases.h", "cell_link_barrier_cases.h",
        "cell_link_recovery_cases.h", "cell_link_cycle_cases.h",
        *(f"{name}_cases.h" for name in TIMED_LEVEL_CHILDREN),
        *ROLE_EDIT_HEADERS, *TRIP_FIXTURE_TAIL, *ARRIVAL_FIXTURE_TAIL,
    ),
}
LINK_COUNTS = {
    "continuity": (0, 30, 39), "component_switches": (2, 29, 37),
    "transition": (0, 54, 61), "references": (2, 99, 102),
}


SEQUENCE_PROVIDERS = ("behavior_sequence", "behavior_sequence_state", "standalone_sequence")
SEQUENCE_FIXTURES = ("behavior_sequence_cases.h", "sequence_resume_cases.h", "standalone_sequence_cases.h")
TIMER_PROVIDERS = ("runtime_restore", "timers", "runtime_timers")
TIMER_HEADERS = (*(f"{stem}.h" for stem in TIMER_PROVIDERS), "step_timeline.h")
RECEIVER_PROVIDERS = ("structural_batch", "character_receiver")
SESSION_PROVIDER_HEADERS = (
    *TIMER_HEADERS,
    "structural_batch.h", "cell_lifecycle.h", "cell_link_values.h", "cell_resume.h",
    "level_transition.h", "authoring_reference.h", "authoring_availability.h", "authoring_publication.h",
    "persistent_transfer.h", "player_travel.h", "character_receiver.h",
)
RECEIVER_FIXTURES = (
    "character_receiver_cases.h", "character_receiver_rejection_cases.h", "character_receiver_cycle_cases.h",
)
TIMER_SWITCH_FIXTURES = (
    "session_timer_switch_cases.h", "session_timer_switch_rejection_cases.h",
    "session_timer_switch_rate_cases.h", "session_timer_switch_terminal_cases.h",
)
TIMER_FIXTURES = (
    "session_timers_cases.h", "session_timer_cases.h", "session_timer_rejection_cases.h",
    "session_timer_lifetime_cases.h", "session_timer_limit_cases.h",
    "session_timer_rate_cases.h", "session_timer_live_rate_cases.h",
    "session_timer_tick_input_cases.h", "session_timer_rate_limits_cases.h",
    "session_timer_terminal_cases.h", "session_timer_history_limit_cases.h",
    *TIMER_SWITCH_FIXTURES, *RECEIVER_FIXTURES,
)
SESSION_FIXTURE_TAIL = ("signal_progress_cases.h", *SEQUENCE_FIXTURES, *TIMER_FIXTURES)
SESSION_TRANSITIVE_HEADERS = {
    world_graph.TERRAIN_IDENTITY,
    *(WORLD / name for name in ("component_state.h", "field_migration.h", "scene_operations.h")),
    *(FIXTURES / f"{name}_cases.h" for name in ("standalone", "tick", "checkpoint", "frame", "play")),
}
METADATA_REACHABLE_COUNTS = {"dedicated": 20, "dedicated_lifecycle": 29}
HEARING_FIXTURES = ("hearing_cases.h", "hearing_refusal_cases.h")
RUNTIME_TAG_PROVIDERS = (
    "type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
    "system_graph", "tag_snapshot", "sparse_tags", "world_runtime", "checkpoint", "runtime_restore",
)
RESTORED_TAG_PROVIDERS = (
    "documents", "document_history", "behavior_sequence", "behavior_sequence_state",
    "restored_sequence", "cell_lifecycle", "level_transition", "navigation_request",
    "standalone", "standalone_sequence",
)
RUNTIME_TAG_FIXTURES = (
    "runtime_tag_start_cases.h", "runtime_tag_restore_cases.h", "runtime_tag_capture_cases.h",
    "runtime_tag_retirement_cases.h", "restored_participant_cases.h", "participant_debt_cases.h",
)
RESTORED_TAG_FIXTURES = (
    "restored_sequence_cases.h", "navigation_request_cases.h", "sequence_epoch_cases.h",
    "sequence_sibling_cases.h", "sequence_reservations_cases.h",
)
RUNTIME_TAG_HELPERS = ("sequence_resume_cases.h", "cell_cases.h")
CAPTURE_TAG_PROVIDERS = ("sequence_capture", "behavior_player")
CAPTURE_TAG_HEADERS = ("sequence_capture.h", "behavior_target.h")
CAPTURE_TAG_FIXTURES = ("sequence_capture_cases.h", "sequence_capture_refusal_cases.h", "behavior_target_cases.h")
SHARING_TAG_FIXTURE = "sequence_sharing_cases.h"
CAPTURE_TAG_HELPERS = ("standalone_sequence_cases.h", "behavior_sequence_cases.h")
HEARING_TAG_PROVIDERS = ("hearing", "hearing_feed", "standalone_hearing", "restored_hearing")
HEARING_TAG_HEADERS = ("hearing.h", "hearing_feed.h", "restored_hearing.h")
HEARING_TAG_FIXTURES = (
    "hearing_feed_cases.h", "hearing_feed_owner_cases.h", "restored_hearing_combined_cases.h",
)
HEARING_TAG_HELPERS = ("restored_hearing_cases.h", "restored_hearing_order_cases.h")
TERRAIN_TAG_FIXTURES = world_graph.TERRAIN_TAG_FIXTURES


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
        session_providers = (*SEQUENCE_PROVIDERS, *TIMER_PROVIDERS, *RECEIVER_PROVIDERS) if suffix == "session" else ()
        stems = dict.fromkeys((*units.split(), *world_graph.TAG_CHECKPOINT_UNITS, *session_providers))
        if suffix == "references":
            stems.update(dict.fromkeys(REFERENCE_PROVIDERS))
        expected = [WORLD / f"{unit}.cpp" for unit in stems]
        headers = [unit.with_suffix(".h") for unit in expected]
        headers.extend(world_graph.EXTRA_HEADERS.get(suffix, ()))
        headers.extend(WORLD / name for name in LINK_HEADER_BLOCKS.get(suffix, ()))
        headers.extend(FIXTURES / name for name in LINK_FIXTURE_TAILS.get(suffix, ()))
        if suffix == "references":
            headers.extend(WORLD / name for name in REFERENCES_PROVIDER_HEADERS)
        if suffix == "session":
            headers.extend(WORLD / name for name in SESSION_PROVIDER_HEADERS)
            headers.extend(FIXTURES / name for name in SESSION_FIXTURE_TAIL)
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
        self.assertIn(world_graph.TERRAIN_IDENTITY, closure)
        self.assertNotIn(world_graph.TERRAIN_IDENTITY, declared)
        if suffix == "runtime":
            self.assertEqual((len(inherited), len(declared), len(closure)), (0, 24, 32))
        if suffix == "transition":
            self.assertEqual(direct[-3:], [WORLD / "cell_move.cpp", WORLD / "authoring_reference.cpp",
                                           FIXTURES / "transition.cpp"])
            after_proposal = declared.index(WORLD / "cell_save_proposal.h") + 1
            self.assertEqual(declared[after_proposal:after_proposal + 1], [WORLD / "cell_move_value.h"])
        self.assertIn(POLICY, closure, "runtime policy must come from the real include tree")
        if suffix in LINK_COUNTS:
            self.assertEqual((len(inherited), len(declared), len(closure)), LINK_COUNTS[suffix])
            block = [WORLD / name for name in LINK_HEADER_BLOCKS[suffix]]
            start = declared.index(WORLD / "cell_resume.h") + 1
            self.assertEqual(declared[start:start + len(block)], block)
        if suffix == "mutations":
            self.assertEqual((len(inherited), len(declared), len(closure)), (0, 20, 33))
        if suffix in LINK_FIXTURE_TAILS:
            tail = [FIXTURES / name for name in LINK_FIXTURE_TAILS[suffix]]
            if suffix in CHARACTER_TAIL_BOUNDARIES:
                tail.insert(0, WORLD / CHARACTER_TAIL_BOUNDARIES[suffix])
            self.assertEqual(declared[-len(tail):], tail)
        if suffix == "references":
            ordered_units = units.split()
            checkpoint = ordered_units.index("checkpoint")
            ordered_units[checkpoint:checkpoint] = ("sparse_tags", "tag_snapshot")
            self.assertEqual(direct, [
                *(WORLD / f"{stem}.cpp" for stem in ordered_units), FIXTURES / "references.cpp",
            ], "incorrect References source order")
            tail = [*(WORLD / f"{stem}.cpp" for stem in REFERENCES_LATE_PROVIDERS),
                    FIXTURES / "references.cpp"]
            self.assertEqual(direct[-len(tail):], tail)
            start = declared.index(WORLD / "document_migration.h") + 1
            self.assertEqual(declared[start:start + len(REFERENCES_PROVIDER_HEADERS) + 1], [
                *(WORLD / name for name in REFERENCES_PROVIDER_HEADERS), FIXTURES / "authoring_reference_cases.h",
            ])
            self.assertEqual(inherited, [WORLD / "world.cpp", WORLD / "scheduler.cpp"])
            self.assertEqual(closure - set(declared), world_graph.ARCHIVE_HEADERS)
        if suffix == "session":
            ordered_units = units.split()
            after_checkpoint = ordered_units.index("checkpoint") + 1
            ordered_units[after_checkpoint:after_checkpoint] = world_graph.TAG_CHECKPOINT_UNITS
            self.assertEqual(direct, [
                *(WORLD / f"{stem}.cpp" for stem in ordered_units), FIXTURES / "session.cpp",
            ], "incorrect Session source order")
            self.assertEqual(declared[-len(SESSION_FIXTURE_TAIL):], [
                FIXTURES / name for name in SESSION_FIXTURE_TAIL
            ])
            timer_start = declared.index(WORLD / "document_migration.h") + 1
            self.assertEqual(declared[timer_start:timer_start + len(SESSION_PROVIDER_HEADERS) + 1], [
                *(WORLD / name for name in SESSION_PROVIDER_HEADERS),
                FIXTURES / "authoring_image_cases.h",
            ])
            self.assertEqual((len(inherited), len(declared), len(closure)), (0, 84, 93))
            self.assertEqual(closure - set(declared), SESSION_TRANSITIVE_HEADERS)
            driver_headers = re.findall(r'^\s*#\s*include\s*"([^"]+)"', world_graph.cpp(direct[-1]), re.M)
            self.assertEqual([name for name in driver_headers if name in TIMER_FIXTURES], [TIMER_FIXTURES[0]])
            self.assertEqual(driver_headers[-2:], [SEQUENCE_FIXTURES[-1], TIMER_FIXTURES[0]])
            wrapper = world_graph.cpp(FIXTURES / TIMER_FIXTURES[0])
            self.assertEqual(re.findall(r'^\s*#\s*include\s*"([^"]+)"', wrapper, re.M), list(TIMER_FIXTURES[1:]))
            self.assertEqual(re.findall(r"\binvoke\(\s*::(run_\w+)\s*\)", wrapper),
                             [f"run_{name.removesuffix('.h')}" for name in TIMER_FIXTURES[1:]])
        if suffix in METADATA_REACHABLE_COUNTS:
            self.assertEqual(len(closure), METADATA_REACHABLE_COUNTS[suffix])
            self.assertTrue(closure.isdisjoint(WORLD / f"{stem}.h" for stem in SEQUENCE_PROVIDERS))
            self.assertNotIn(WORLD / "step_timeline.h", closure)
        if suffix == "dedicated":
            self.assertNotIn(WORLD / "hearing.cpp", direct)
            self.assertTrue(closure.isdisjoint({WORLD / "hearing.h", *(FIXTURES / name for name in HEARING_FIXTURES)}))
        if suffix == "dedicated_lifecycle":
            self.assertEqual(direct[-2:], [WORLD / "hearing.cpp", FIXTURES / "dedicated_lifecycle.cpp"])
            self.assertEqual(declared[-2:], [FIXTURES / name for name in HEARING_FIXTURES])
            self.assertIn(WORLD / "hearing.h", declared)
            self.assertEqual((len(inherited), len(declared)), (2, 26))
            self.assertEqual(closure - set(declared), world_graph.ARCHIVE_HEADERS)
        return inherited, closure, declared

    def check_runtime_tags(self, body):
        direct = [WORLD / f"{stem}.cpp" for stem in (
            *RUNTIME_TAG_PROVIDERS, *RESTORED_TAG_PROVIDERS, *CAPTURE_TAG_PROVIDERS, *HEARING_TAG_PROVIDERS,
        )]
        direct.append(FIXTURES / "runtime_tags.cpp")
        declared = [WORLD / name for name in (
            "type_registry.h", "lifecycle.h", "component_store.h", "component_snapshot.h",
            "fixed_step.h", "system_graph.h", "tag_snapshot.h", "sparse_tags.h", "world_runtime.h",
            "physics_participant.h", "checkpoint.h", "runtime_restore.h", "component_state.h",
            "runtime_tag_policy.h", "tick_schedule.h",
            *(f"{stem}.h" for stem in RESTORED_TAG_PROVIDERS),
            "behavior_player.h", "cell_resume.h", *LINK_CARRIER_HEADERS,
            "cooked_scene.h", "field_migration.h", "scene_operations.h",
            *CAPTURE_TAG_HEADERS, *HEARING_TAG_HEADERS,
        )]
        declared.extend(FIXTURES / name for name in (
            *RUNTIME_TAG_FIXTURES, *RESTORED_TAG_FIXTURES, *RUNTIME_TAG_HELPERS,
            *CAPTURE_TAG_FIXTURES, SHARING_TAG_FIXTURE, *CAPTURE_TAG_HELPERS,
            *HEARING_TAG_FIXTURES, *HEARING_TAG_HELPERS, *TERRAIN_TAG_FIXTURES,
        ))

        self.assertEqual(self.graph.entries(body, "add_files", direct), direct)
        headers = self.graph.entries(body, "add_headerfiles", declared)
        self.assertEqual(headers, declared)
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(self.archive, [WORLD / "world.cpp", WORLD / "scheduler.cpp"])
        self.assertTrue(set(direct).isdisjoint(self.archive))
        reachable = self.graph.headers([*direct, *self.archive])
        self.assertEqual(reachable, set(headers) | world_graph.ARCHIVE_HEADERS)
        self.assertEqual((len(direct), len(self.archive), len(headers), len(reachable)), (28, 2, 66, 69))
        driver_headers = re.findall(r'^\s*#\s*include\s*"([^"]+)"', world_graph.cpp(direct[-1]), re.M)
        self.assertEqual(driver_headers, [
            *RUNTIME_TAG_FIXTURES[:-1],  # Participant debt is included through its owning fixture.
            *RESTORED_TAG_FIXTURES, *CAPTURE_TAG_FIXTURES, SHARING_TAG_FIXTURE,
            *HEARING_TAG_FIXTURES, *TERRAIN_TAG_FIXTURES,
        ])
        self.graph.driver(direct[-1], self.rows["runtime_tags"][-1])
        combined = world_graph.cpp(FIXTURES / "restored_hearing_combined_cases.h")
        self.assertEqual(re.findall(r'^\s*#\s*include\s*"([^"]+)"', combined, re.M), list(HEARING_TAG_HELPERS))

    def test_runtime_tags_has_exact_restored_providers_and_reachable_fixtures(self):
        self.check_runtime_tags(self.target_body("runtime_tags"))

    def test_runtime_tags_rejects_missing_duplicate_or_reordered_restored_inputs(self):
        body = self.target_body("runtime_tags")
        self.check_runtime_tags(body)
        provider_paths = [f'path.join(world, "{stem}.cpp")' for stem in RESTORED_TAG_PROVIDERS]
        fixture_paths = [f'path.join(fixtures, "{name}")' for name in (*RESTORED_TAG_FIXTURES, *RUNTIME_TAG_HELPERS)]
        capture_providers = [f'path.join(world, "{stem}.cpp")' for stem in CAPTURE_TAG_PROVIDERS]
        capture_headers = [f'path.join(world, "{name}")' for name in CAPTURE_TAG_HEADERS]
        capture_fixtures = [f'path.join(fixtures, "{name}")' for name in (
            *CAPTURE_TAG_FIXTURES, SHARING_TAG_FIXTURE, *CAPTURE_TAG_HELPERS,
        )]
        hearing_providers = [f'path.join(world, "{stem}.cpp")' for stem in HEARING_TAG_PROVIDERS]
        hearing_headers = [f'path.join(world, "{name}")' for name in HEARING_TAG_HEADERS]
        hearing_fixtures = [f'path.join(fixtures, "{name}")' for name in (*HEARING_TAG_FIXTURES, *HEARING_TAG_HELPERS)]
        terrain_fixtures = [f'path.join(fixtures, "{name}")' for name in TERRAIN_TAG_FIXTURES]
        link_headers = [f'path.join(world, "{name}")' for name in ("cell_resume.h", *LINK_CARRIER_HEADERS)]
        for path in (*provider_paths, *fixture_paths, *capture_providers, *capture_headers, *capture_fixtures,
                     *hearing_providers, *hearing_headers, *hearing_fixtures, *terrain_fixtures, *link_headers[1:],
                     'path.join(world, "runtime_tag_policy.h")'):
            self.assertEqual(body.count(path), 1)
            match = re.search(rf"{re.escape(path)},?", body)
            self.assertIsNotNone(match)
            original = match[0]
            for replacement in ("", f"{path}, {original}"):
                with self.subTest(path=path, replacement=replacement), self.assertRaises(AssertionError):
                    self.check_runtime_tags(body.replace(original, replacement, 1))
        archive_overlap = body.replace(provider_paths[0], 'path.join(world, "world.cpp")', 1)
        with self.assertRaises(AssertionError):
            self.check_runtime_tags(archive_overlap)
        for first, second in (provider_paths[:2], fixture_paths[:2], capture_providers,
                              capture_headers, capture_fixtures[:2],
                              capture_fixtures[2:4], capture_fixtures[3:5],
                              (capture_providers[-1], hearing_providers[0]),
                              *zip(hearing_providers, hearing_providers[1:]),
                              (hearing_providers[-1], 'path.join(fixtures, "runtime_tags.cpp")'),
                              hearing_headers[:2], hearing_fixtures[:2], hearing_fixtures[-2:],
                              (hearing_fixtures[-1], terrain_fixtures[0]),
                              *zip(terrain_fixtures, terrain_fixtures[1:]),
                              *zip(link_headers, link_headers[1:])):
            with self.subTest(first=first, second=second):
                swapped = re.sub(re.escape(first) + "|" + re.escape(second),
                                 lambda match: second if match[0] == first else first, body)
                self.assertNotEqual(swapped, body)
                with self.assertRaises(AssertionError):
                    self.check_runtime_tags(swapped)

    def test_runtime_tags_rejects_declared_fixture_missing_from_include_tree(self):
        body = self.target_body("runtime_tags")
        driver = FIXTURES / "runtime_tags.cpp"
        read_cpp = world_graph.cpp
        source = read_cpp(driver)
        self.check_runtime_tags(body)
        for fixture in ("sequence_reservations_cases.h", *CAPTURE_TAG_FIXTURES, SHARING_TAG_FIXTURE,
                        *HEARING_TAG_FIXTURES, *TERRAIN_TAG_FIXTURES):
            include = f'#include "{fixture}"'
            self.assertEqual(source.count(include), 1)
            without_fixture = source.replace(include, "", 1)
            def read_without_fixture(path):
                return without_fixture if path == driver else read_cpp(path)

            with self.subTest(fixture=fixture), patch.object(world_graph, "cpp", side_effect=read_without_fixture):
                with self.assertRaises(AssertionError):
                    self.check_runtime_tags(body)

    def test_runtime_tags_requires_both_hearing_helpers_under_combined_fixture(self):
        body = self.target_body("runtime_tags")
        self.check_runtime_tags(body)
        combined = FIXTURES / "restored_hearing_combined_cases.h"
        read_cpp = world_graph.cpp
        source = read_cpp(combined)
        for name in HEARING_TAG_HELPERS:
            include = f'#include "{name}"'
            self.assertEqual(source.count(include), 1)
            without_helper = source.replace(include, "", 1)

            def read_without_helper(path):
                return without_helper if path == combined else read_cpp(path)

            with self.subTest(helper=name), patch.object(world_graph, "cpp", side_effect=read_without_helper):
                with self.assertRaises(AssertionError):
                    self.check_runtime_tags(body)

    def test_runtime_tags_rejects_sharing_before_behavior_target_in_driver(self):
        body = self.target_body("runtime_tags")
        driver = FIXTURES / "runtime_tags.cpp"
        read_cpp = world_graph.cpp
        source = read_cpp(driver)
        self.check_runtime_tags(body)
        behavior = '#include "behavior_target_cases.h"'
        sharing = f'#include "{SHARING_TAG_FIXTURE}"'
        self.assertEqual(source.count(behavior), 1)
        self.assertEqual(source.count(sharing), 1)
        reordered = re.sub(re.escape(behavior) + "|" + re.escape(sharing),
                           lambda match: sharing if match[0] == behavior else behavior, source)

        def read_reordered(path):
            return reordered if path == driver else read_cpp(path)

        with patch.object(world_graph, "cpp", side_effect=read_reordered), self.assertRaises(AssertionError):
            self.check_runtime_tags(body)

    def test_three_runtime_graphs_link_both_tag_providers(self):
        for suffix, count in NEW_RUNTIME_TARGETS.items():
            with self.subTest(target=suffix):
                inherited, closure, _ = self.check_inputs(suffix, self.target_body(suffix), count, True)
                print(f"{suffix}: {count} direct, {len(inherited)} inherited, {len(closure)} reachable headers")

    def test_dedicated_lifecycle_hearing_inputs_are_required_and_ordered(self):
        suffix = "dedicated_lifecycle"
        graph = self.target_body(suffix)
        count = NEW_RUNTIME_TARGETS[suffix]
        self.check_inputs(suffix, graph, count, True)
        provider = 'path.join(world, "hearing.cpp")'
        fixtures = [f'path.join(fixtures, "{name}")' for name in HEARING_FIXTURES]
        for path in (provider, 'path.join(world, "hearing.h")', *fixtures):
            self.assertEqual(graph.count(path), 1)
            original = re.search(rf"{re.escape(path)},?", graph)[0]
            for replacement in ("", f"{path}, {original}"):
                with self.subTest(path=path, replacement=replacement), self.assertRaises(AssertionError):
                    self.check_inputs(suffix, graph.replace(original, replacement, 1), count, True)
        for first, second in (
            ('path.join(world, "component_store.cpp")', provider), tuple(fixtures),
        ):
            swapped = re.sub(re.escape(first) + "|" + re.escape(second),
                             lambda match: second if match[0] == first else first, graph)
            self.assertNotEqual(swapped, graph)
            with self.subTest(first=first, second=second), self.assertRaises(AssertionError):
                self.check_inputs(suffix, swapped, count, True)

    def test_checkpoint_consumers_resolve_runtime_policy_transitively(self):
        for suffix, count in CHECKPOINT_TARGETS.items():
            with self.subTest(target=suffix):
                inherited, closure, declared = self.check_inputs(suffix, self.target_body(suffix), count, suffix == "session")
                print(f"{suffix}: {count} direct, {len(inherited)} inherited, {len(closure)} reachable headers"
                      f"{', policy not explicitly declared' if POLICY not in declared else ''}")

    def test_linked_checkpoint_consumers_reject_declaration_drift(self):
        for suffix, headers in LINK_HEADER_BLOCKS.items():
            body = self.target_body(suffix)
            count = CHECKPOINT_TARGETS[suffix]
            self.check_inputs(suffix, body, count, True)
            header_block = tuple(f'path.join(world, "{name}")' for name in ("cell_resume.h", *headers))
            fixture_block = tuple(
                f'path.join(root, "{(FIXTURES / name).as_posix()}")'
                if suffix in {"transition", "component_switches"} else f'path.join(fixtures, "{name}")'
                for name in LINK_FIXTURE_TAILS.get(suffix, ())
            )
            provider_block = (
                *(f'path.join(world, "{stem}.cpp")' for stem in REFERENCES_LATE_PROVIDERS),
                'path.join(fixtures, "references.cpp")',
            )
            paths = (*header_block[1:], *fixture_block)
            blocks = (header_block,)
            if suffix == "transition":
                previous = f'path.join(root, "{(FIXTURES / "cell_tag_empty_cases.h").as_posix()}")'
                value = 'path.join(world, "cell_move_value.h")'
                paths += (value,)
                blocks += ((previous, *fixture_block), ('path.join(world, "cell_save_proposal.h")', value))
            if suffix == "component_switches":
                previous = f'path.join(world, "{CHARACTER_TAIL_BOUNDARIES[suffix]}")'
                blocks += ((previous, *fixture_block),)
            if suffix == "references":
                late_headers = tuple(f'path.join(world, "{name}")' for name in REFERENCES_PROVIDER_HEADERS)
                paths += (*provider_block[:-1], *late_headers)
                previous = 'path.join(fixtures, "document_migration_cases.h")'
                blocks += ((previous, *fixture_block), provider_block,
                           ('path.join(world, "document_migration.h")', *late_headers,
                            'path.join(fixtures, "authoring_reference_cases.h")'))
            for path in paths:
                self.assertEqual(body.count(path), 1)
                original = re.search(rf"{re.escape(path)},?", body)[0]
                for replacement in ("", f"{path}, {original}"):
                    with self.subTest(target=suffix, path=path, replacement=replacement):
                        with self.assertRaises(AssertionError):
                            self.check_inputs(suffix, body.replace(original, replacement, 1), count, True)
            for block in blocks:
                for first, second in zip(block, block[1:]):
                    with self.subTest(target=suffix, first=first, second=second):
                        swapped = re.sub(re.escape(first) + "|" + re.escape(second),
                                         lambda match: second if match[0] == first else first, body)
                        self.assertNotEqual(swapped, body)
                        with self.assertRaises(AssertionError):
                            self.check_inputs(suffix, swapped, count, True)

    def test_transition_has_three_independent_reconstruction_results(self):
        driver = world_graph.cpp(FIXTURES / "transition.cpp")
        tables = re.findall(r"constexpr Suite suites\[\] = \{(.*?)^\};", driver, re.M | re.S)
        self.assertEqual(len(tables), 1)
        rows = [
            re.fullmatch(r'\s*\{ "([^"]+)", ([\w:]+) \},\s*', line)
            for line in tables[0].splitlines() if line.strip()
        ]
        self.assertTrue(all(rows), "invalid Transition suite row")
        predecessor = self.rows["transition"][-1].split()[:24]
        self.assertEqual(len(predecessor), 24)
        self.assertEqual(predecessor[-1], "cell_move_value")
        self.assertEqual([row[1] for row in rows], [*predecessor, *TRANSITION_RECONSTRUCTION_RESULTS])
        self.assertEqual([row[2] for row in rows[-3:]], [
            f"::run_{name}_cases" for name in TRANSITION_RECONSTRUCTION_RESULTS
        ])

    def assert_reference_link_children(self, source):
        group = re.search(r"(?ms)^bool run_link_authoring\(\) \{(.*?)^\}", source)
        self.assertIsNotNone(group)
        table = re.search(r"(?ms)^[ \t]+bool \(\*const cases\[\]\)\(\) = \{(.*?)^[ \t]+\};", group[1])
        self.assertIsNotNone(table)
        expected = tuple(f"::run_{name}_cases" for name in REFERENCE_LINK_CHILDREN)
        self.assertEqual(tuple(item.strip() for item in table[1].strip().rstrip(",").split(",")), expected)
        self.assertEqual(re.findall(r'run_suite\("cell_link_authoring", (\w+)\)', source), ["run_link_authoring"])

    def test_character_manifest_tails_reject_missing_separators(self):
        for suffix, fixtures in CHARACTER_FIXTURE_TAILS.items():
            body = self.target_body(suffix)
            count = CHECKPOINT_TARGETS[suffix]
            self.check_inputs(suffix, body, count, False)
            boundary = f'path.join(world, "{CHARACTER_TAIL_BOUNDARIES[suffix]}")'
            paths = tuple(f'path.join(root, "{(FIXTURES / name).as_posix()}")' for name in fixtures)
            for entry in (boundary, *paths[:-1]):
                self.assertEqual(body.count(f"{entry},"), 1)
                with self.subTest(target=suffix, separator_after=entry):
                    with self.assertRaisesRegex(AssertionError, "comma-separated literal paths"):
                        self.check_inputs(suffix, body.replace(f"{entry},", entry, 1), count, False)

            if suffix == "mutations":
                fixture, = paths
                for replacement in ("", f"{fixture}, {fixture}"):
                    with self.subTest(target=suffix, replacement=replacement):
                        with self.assertRaises(AssertionError):
                            self.check_inputs(suffix, body.replace(fixture, replacement, 1), count, False)
                swapped = re.sub(re.escape(boundary) + "|" + re.escape(fixture),
                                 lambda match: fixture if match[0] == boundary else boundary, body)
                self.assertNotEqual(swapped, body)
                with self.assertRaises(AssertionError):
                    self.check_inputs(suffix, swapped, count, False)

    def test_references_requires_all_fifteen_link_children_in_order(self):
        driver = world_graph.cpp(FIXTURES / "references.cpp")
        self.assert_reference_link_children(driver)
        entries = [f"::run_{name}_cases," for name in REFERENCE_LINK_CHILDREN]
        for entry in entries:
            self.assertEqual(driver.count(entry), 1)
            for replacement in ("", f"{entry}\n{entry}"):
                with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_reference_link_children(driver.replace(entry, replacement, 1))
        for first, second in zip(entries, entries[1:]):
            swapped = re.sub(re.escape(first) + "|" + re.escape(second),
                             lambda match: second if match[0] == first else first, driver)
            self.assertNotEqual(swapped, driver)
            with self.subTest(first=first, second=second), self.assertRaises(AssertionError):
                self.assert_reference_link_children(swapped)

    def test_references_rejects_missing_fixture_includes_in_driver_closure(self):
        target = "references"
        manifest = self.target_body(target)
        driver_path = FIXTURES / "references.cpp"
        real_cpp = world_graph.cpp
        driver = real_cpp(driver_path)
        self.check_inputs(target, manifest, CHECKPOINT_TARGETS[target], True)
        # The history fixture also includes the positive Trip fixture.
        for name in (
            *(f"{child}_cases.h" for child in TIMED_LEVEL_CHILDREN), ROLE_EDIT_HEADERS[-1],
            *TRIP_CASE_HEADERS[1:], *ARRIVAL_CASE_HEADERS,
        ):
            include = f'#include "{name}"'
            self.assertEqual(driver.count(include), 1)

            def read_without_fixture(path):
                return driver.replace(include, "", 1) if path == driver_path else real_cpp(path)

            with self.subTest(fixture=name), patch.object(world_graph, "cpp", side_effect=read_without_fixture):
                with self.assertRaises(AssertionError):
                    self.check_inputs(target, manifest, CHECKPOINT_TARGETS[target], True)
                    # Marker fixtures also reach the positive Arrival fixture transitively.
                    self.assertEqual(world_graph.cpp(driver_path).count(include), 1)

    def test_references_requires_the_role_edit_as_its_eighteenth_result(self):
        driver = world_graph.cpp(FIXTURES / "references.cpp")
        link_call = 'run_suite("cell_link_authoring", run_link_authoring)'
        role_call = 'run_suite("character_role_edit", ::run_character_role_edit_cases)'

        def verify(source):
            includes = re.findall(world_graph.CPP_INCLUDE, source, re.M)
            include_tail = ("timed_level_rejection_cases.h", ROLE_EDIT_HEADERS[-1], *TRIP_CASE_HEADERS, *ARRIVAL_CASE_HEADERS)
            self.assertEqual(includes[-len(include_tail):], list(include_tail))
            self.assertTrue(set(includes).isdisjoint((ROLE_EDIT_HEADERS[0], *TRIP_FIXTURE_TAIL[:2], ARRIVAL_SETUP_HEADER)))
            calls = re.findall(r'run_suite\("[^"]+", [:\w]+\)', source)
            self.assertEqual(len(calls), 18)
            self.assertEqual(calls[-2:], [link_call, role_call])
            self.assertEqual(re.findall(r'run_suite\("([^"]+)",', source),
                             self.rows["references"][3].split())
            self.assertRegex(source, r"&& cell_link_authoring_passed && character_role_edit_passed\s*\? EXIT_SUCCESS")

        verify(driver)
        for name in (*TRIP_CASE_HEADERS, *ARRIVAL_CASE_HEADERS):
            include = f'#include "{name}"'
            self.assertEqual(driver.count(include), 1)
            with self.subTest(omitted_include=name), self.assertRaises(AssertionError):
                verify(driver.replace(include, "", 1))
        for original, replacement in (
            (role_call, 'run_suite("character_role_edit", run_link_authoring)'),
            (" && character_role_edit_passed", ""),
            ('#include "timed_level_rejection_cases.h"\n#include "character_role_edit_cases.h"',
             '#include "character_role_edit_cases.h"\n#include "timed_level_rejection_cases.h"'),
            ('#include "character_trip_cases.h"\n#include "character_trip_rejection_cases.h"',
             '#include "character_trip_rejection_cases.h"\n#include "character_trip_cases.h"'),
        ):
            self.assertEqual(driver.count(original), 1)
            with self.subTest(mutation=original), self.assertRaises(AssertionError):
                verify(driver.replace(original, replacement, 1))

    def test_session_requires_unique_sequence_providers_and_headers(self):
        body = self.target_body("session")
        count = CHECKPOINT_TARGETS["session"]
        self.check_inputs("session", body, count, True)
        paths = [
            *(f'path.join(world, "{stem}.cpp")' for stem in (*SEQUENCE_PROVIDERS, *TIMER_PROVIDERS, *RECEIVER_PROVIDERS)),
            *(f'path.join(world, "{stem}.h")' for stem in SEQUENCE_PROVIDERS),
            *(f'path.join(world, "{name}")' for name in SESSION_PROVIDER_HEADERS),
            *(f'path.join(root, "{(FIXTURES / name).as_posix()}")' for name in (*SEQUENCE_FIXTURES, *TIMER_FIXTURES)),
            'path.join(world, "runtime_tag_policy.h")',
        ]
        for path in paths:
            self.assertEqual(body.count(path), 1)
            original = re.search(rf"{re.escape(path)},?", body)[0]
            for replacement in ("", f"{path}, {original}"):
                with self.subTest(path=path, replacement=replacement), self.assertRaises(AssertionError):
                    self.check_inputs("session", body.replace(original, replacement, 1), count, True)

    def test_session_requires_ordered_timer_declarations(self):
        body = self.target_body("session")
        count = CHECKPOINT_TARGETS["session"]
        self.check_inputs("session", body, count, True)
        direct_block = body.split("add_files(", 1)[1].split("add_headerfiles(", 1)[0]
        ordered_blocks = (
            re.findall(r'path\.join\((?:world|root), "[^"]+"\)', direct_block),
            [*(f'path.join(world, "{name}")' for name in ("document_migration.h", *SESSION_PROVIDER_HEADERS)),
             f'path.join(root, "{(FIXTURES / "authoring_image_cases.h").as_posix()}")'],
            [f'path.join(root, "{(FIXTURES / name).as_posix()}")' for name in (SEQUENCE_FIXTURES[-1], *TIMER_FIXTURES)],
        )
        for block in ordered_blocks:
            for first, second in zip(block, block[1:]):
                with self.subTest(first=first, second=second):
                    swapped = re.sub(re.escape(first) + "|" + re.escape(second),
                                     lambda match: second if match[0] == first else first, body)
                    self.assertNotEqual(swapped, body)
                    with self.assertRaises(AssertionError):
                        self.check_inputs("session", swapped, count, True)
        separators = (
            "session_timer_terminal_cases.h", "session_timer_history_limit_cases.h",
            *TIMER_SWITCH_FIXTURES, *RECEIVER_FIXTURES[:-1],
        )
        for name in separators:
            entry = f'path.join(root, "{(FIXTURES / name).as_posix()}")'
            self.assertEqual(body.count(f"{entry},"), 1)
            without_separator = body.replace(f"{entry},", entry, 1)
            with self.subTest(separator_after=name):
                with self.assertRaisesRegex(AssertionError, "comma-separated literal paths"):
                    self.check_inputs("session", without_separator, count, True)

    def test_session_switch_and_receiver_headers_are_reachable_under_the_eighteenth_suite(self):
        suffix = "session"
        _, driver, _, suites = self.rows[suffix]
        self.assertEqual(len(suites.split()), 18)
        self.assertEqual(suites.split()[-1], "session_timers")
        self.graph.driver(FIXTURES / f"{driver}.cpp", suites)

        body = self.target_body(suffix)
        count = CHECKPOINT_TARGETS[suffix]
        self.check_inputs(suffix, body, count, True)
        wrapper_path = FIXTURES / TIMER_FIXTURES[0]
        real_cpp = world_graph.cpp
        wrapper = real_cpp(wrapper_path)
        for name in (*TIMER_SWITCH_FIXTURES, *RECEIVER_FIXTURES):
            include = f'#include "{name}"'
            self.assertEqual(wrapper.count(include), 1)

            def read_without_fixture(path):
                return wrapper.replace(include, "", 1) if path == wrapper_path else real_cpp(path)

            with self.subTest(fixture=name), patch.object(world_graph, "cpp", side_effect=read_without_fixture):
                with self.assertRaises(AssertionError):
                    self.check_inputs(suffix, body, count, True)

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
