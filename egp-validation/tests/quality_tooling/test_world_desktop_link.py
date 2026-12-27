"""Synthetic controls for pre-expanded selected desktop object membership."""
from dataclasses import replace
import unittest

from desktop_link_fixtures import (
    OBJECT_GROUP,
    PROVIDERS_30,
    PROVIDERS_31,
    configured_objects,
    disabled_cases,
    expanded_cases,
    identity_cases,
    version_cases,
)
from world_desktop_link import (
    ConfiguredLink,
    LinkContext,
    ObservedLink,
    ProviderObject,
    ProviderSource,
    UnrelatedObject,
    compare_desktop_link,
)


def make_configuration(count, extension, *, enabled=True):
    providers = {30: PROVIDERS_30, 31: PROVIDERS_31}[count]
    pairs = configured_objects(providers, extension)
    # These are inert identities, not fingerprints of real build inputs.
    sources = tuple(ProviderSource(path, f"{index:040x}") for index, (path, _) in enumerate(pairs, 1))
    mapping = tuple(ProviderObject(source, obj) for source, (_, obj) in zip(sources, pairs, strict=True))
    output = "bin/egp.exe" if extension == ".obj" else "bin/egp"
    context = LinkContext("egp-engine", "editor", output, ("1" * 40, "2" * 40, "3" * 40),
                          "synthetic-desktop", extension == ".o")
    unrelated = UnrelatedObject(
        "egp-engine", ProviderSource("source/main.cpp", "f" * 40),
        f"objects/egp-engine/main.cpp{extension}",
    )
    return ConfiguredLink(context, enabled, count, sources, mapping, OBJECT_GROUP, (unrelated,))


def paths(config):
    return tuple(row.object_path for row in config.provider_objects)


class DesktopLinkMembershipTests(unittest.TestCase):
    def check_result(self, config, operands, matched, reason="selected_object_mismatch"):
        result = compare_desktop_link(config, ObservedLink(config.context, operands))
        self.assertEqual(result.status, "membership_match" if matched else "incomplete")
        self.assertEqual(result.reason, None if matched else reason)
        return result

    def test_matching_membership_and_distinct_path_failures(self):
        for extension in (".o", ".obj"):
            for count in (30, 31):
                config = make_configuration(count, extension)
                objects = paths(config)
                outside = f"objects/egp-engine/main.cpp{extension}"
                substituted = f"{OBJECT_GROUP}/wrong/project_entry.cpp{extension}"
                expected = {
                    "complete": ((), (), ()),
                    "reordered operands": ((), (), ()),
                    "all missing": (tuple(sorted(objects)), (), ()),
                    "one missing": (objects[:1], (), ()),
                    "duplicate masked by missing member": (objects[:1], objects[1:2], ()),
                    "extra duplicate": ((), objects[-1:], ()),
                    "same basename outside configured directory": (objects[:1], (), ()),
                    "substituted selected path": (objects[:1], (), (substituted,)),
                    "extra unconfigured selected path": ((), (), (substituted,)),
                }
                for label, operands, matched in expanded_cases(objects, outside, extension):
                    with self.subTest(extension=extension, count=count, case=label):
                        result = self.check_result(config, operands, matched)
                        self.assertEqual((result.missing, result.duplicate, result.unexpected), expected[label])
                        unknown = (operands[1],) if label == "same basename outside configured directory" else ()
                        self.assertEqual(result.unclassified, unknown)

    def test_unselected_allows_no_object_from_the_selected_group(self):
        for extension in (".o", ".obj"):
            for count in (30, 31):
                config = make_configuration(count, extension, enabled=False)
                for label, operands, matched in disabled_cases(paths(config), f"objects/egp-engine/main.cpp{extension}", extension):
                    with self.subTest(extension=extension, count=count, case=label):
                        result = self.check_result(config, operands, matched)
                        self.assertEqual(result.missing, ())
                        self.assertEqual(result.duplicate, ())
                        self.assertEqual(result.unexpected, () if matched else operands[-1:])

    def test_selected_30_and_31_are_distinct(self):
        for extension in (".o", ".obj"):
            configs = {count: make_configuration(count, extension) for count in (30, 31)}
            for label, count, operands, matched in version_cases(
                paths(configs[30]), paths(configs[31]), f"objects/egp-engine/main.cpp{extension}",
            ):
                with self.subTest(extension=extension, case=label):
                    self.check_result(configs[count], operands, matched)
            for count, config in configs.items():
                with self.subTest(extension=extension, mismatched_count=count):
                    self.check_result(replace(config, provider_count=61 - count), paths(config),
                                      False, "expected_roster_invalid")

    def test_observation_is_required_and_bound_to_consumer_profile_and_artifact(self):
        for extension in (".o", ".obj"):
            config = make_configuration(30, extension)
            context = config.context
            other = context.output + ".other"
            for label, observed_identity, matched in identity_cases((context.consumer, context.profile, context.output), other):
                with self.subTest(extension=extension, case=label):
                    consumer, profile, output = observed_identity
                    observed = replace(context, consumer=consumer, profile=profile, output=output)
                    result = compare_desktop_link(config, ObservedLink(observed, paths(config)))
                    self.assertEqual(result.status, "membership_match" if matched else "incomplete")
                    self.assertEqual(result.reason, None if matched else "link_context_mismatch")
            for observed_context in (replace(context, revisions=("4" * 40, *context.revisions[1:])),
                                     replace(context, workspace_id="synthetic-other")):
                with self.subTest(extension=extension, context=observed_context):
                    result = compare_desktop_link(config, ObservedLink(observed_context, paths(config)))
                    self.assertEqual((result.status, result.reason), ("incomplete", "link_context_mismatch"))
            with self.subTest(extension=extension, missing_observation=True):
                result = compare_desktop_link(config, None)
                self.assertEqual((result.status, result.reason), ("incomplete", "link_observation_missing"))

    def test_configured_mapping_cannot_substitute_reorder_or_alias_source_rows(self):
        config = make_configuration(31, ".o")
        first, second, *tail = config.provider_objects
        wrong_source = replace(first, source=replace(first.source, git_blob="a" * 40))
        for label, mapping, reason in (
            ("missing mapping", (second, *tail), "provider_mapping_invalid"),
            ("wrong pinned source", (wrong_source, second, *tail), "provider_mapping_source_mismatch"),
            ("swapped source rows", (second, first, *tail), "provider_mapping_source_mismatch"),
            ("duplicate object output", (first, replace(second, object_path=first.object_path), *tail), "provider_mapping_alias"),
        ):
            with self.subTest(case=label):
                self.check_result(replace(config, provider_objects=mapping), paths(config), False, reason)


    def test_unclassified_outside_object_cannot_pass_either_mode(self):
        for extension in (".o", ".obj"):
            for count in (30, 31):
                for enabled in (True, False):
                    config = make_configuration(count, extension, enabled=enabled)
                    leak = f"objects/relocated/project_entry.cpp{extension}"
                    ordinary = config.unrelated_objects[0].object_path
                    actual = (ordinary, *(paths(config) if enabled else ()), leak)
                    with self.subTest(extension=extension, count=count, enabled=enabled):
                        result = self.check_result(config, actual, False, "object_ownership_unclassified")
                        self.assertEqual(result.unclassified, (leak,))

    def test_ownership_labels_cannot_hide_selected_aliases(self):
        config = make_configuration(30, ".obj", enabled=False)
        first = config.expected_sources[0]
        relocated = "objects/relocated/project_entry.cpp.obj"
        offered = (
            UnrelatedObject("egp-engine", replace(first, path=first.path.upper(), git_blob="e" * 40), relocated),
            UnrelatedObject("egp-engine", replace(first, path="mirror/project_entry.cpp"), relocated),
            UnrelatedObject("egp-selected-world-objects", ProviderSource("source/other.cpp", "e" * 40), relocated),
            replace(config.unrelated_objects[0], object_path=paths(config)[0].upper()),
        )
        for row in offered:
            with self.subTest(row=row):
                self.check_result(replace(config, unrelated_objects=(row,)), (row.object_path,),
                                  False, "unrelated_selected_conflict")

    def test_canonical_ownership_conflicts_and_known_unrelated_reordering(self):
        config = make_configuration(31, ".obj")
        first = config.unrelated_objects[0]
        alias = replace(first, object_path=first.object_path.upper())
        self.check_result(replace(config, unrelated_objects=(first, alias)), paths(config),
                          False, "unrelated_ownership_alias")
        self.check_result(replace(config, unrelated_objects=(replace(first, owner=""),)), paths(config),
                          False, "unrelated_ownership_invalid")
        second = UnrelatedObject(
            "egp-engine", ProviderSource("source/platform.cpp", "e" * 40),
            "objects/egp-engine/platform.cpp.obj",
        )
        known = replace(config, unrelated_objects=(first, second))
        self.check_result(known, (second.object_path, *reversed(paths(config)), first.object_path), True)
        disabled = replace(known, enabled=False)
        self.check_result(disabled, (second.object_path.upper(), first.object_path), True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
