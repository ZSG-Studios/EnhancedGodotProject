"""Synthetic controls for separately bound Services D archive observations."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from world_d_archive import ARCHIVE_TARGET, D_REVISIONS, _DIRECT, _MEMBERS, compare_d_archive
from world_d_output import EXTENDED, HEADLESS, PARITY, PROFILE, _SOURCE_BLOBS


EXECUTABLE = "a" * 64
ARTIFACT = "b" * 64


def bound(record):
    raw = json.dumps(record).encode()
    return raw, sha256(raw).hexdigest()


def sources(rows):
    return [{"source_path": path, "source_blob": blob} for path, blob in rows]


def fixtures(target):
    context = {"schema": 1, "revisions": D_REVISIONS.copy(), "profile": PROFILE}
    producer = {
        **context, "target": ARCHIVE_TARGET, "archive_sha256": ARTIFACT,
        "compiler": {"name": "compiler fixture", "sha256": "c" * 64},
        "archiver": {"name": "archiver fixture", "sha256": "d" * 64},
        "members": [
            {**source, "object_name": f"member-{index}.o", "object_sha256": str(index) * 64}
            for index, source in enumerate(sources(_MEMBERS), 1)
        ],
    }
    link = {
        **context, "target": target, "link_exit": 0, "archive_target": ARCHIVE_TARGET,
        "archive_sha256": ARTIFACT, "executable_sha256": EXECUTABLE,
        "linker": {"name": "linker fixture", "sha256": "e" * 64},
        "direct_sources": sources(_DIRECT[target]),
    }
    return producer, link


def compare(target, producer, link, *, pin_producer=True):
    pr, ph = bound(producer)
    if pin_producer:
        link = {**link, "producer_record_sha256": ph}
    lr, lh = bound(link)
    return compare_d_archive(
        target, D_REVISIONS, PROFILE, EXECUTABLE,
        producer_bytes=pr, producer_record_sha256=ph, link_bytes=lr, link_record_sha256=lh,
    )


class WorldDArchiveTests(unittest.TestCase):
    def assert_incomplete(self, result, reason):
        self.assertEqual(result, {"status": "incomplete", "differences": [reason]})

    def test_exact_ownership_agrees_with_existing_compiler_catalog(self):
        for target, units in _DIRECT.items():
            with self.subTest(target=target):
                expected = {path: blob for path, blob in _SOURCE_BLOBS[target].items() if path.endswith(".cpp")}
                self.assertEqual(dict((*_MEMBERS, *units)), expected)
                self.assertFalse(set(dict(_MEMBERS)) & set(dict(units)))
        self.assertEqual([path.rsplit("/", 1)[1] for path, _ in _MEMBERS], ["world.cpp", "scheduler.cpp"])

    def test_headless_and_parity_accept_only_explicit_use_classification(self):
        for target in (HEADLESS, PARITY):
            producer, link = fixtures(target)
            with self.subTest(target=target):
                self.assertEqual(compare(target, producer, link), {"status": "archive_match", "differences": []})
                for use in ("fresh", "reuse"):
                    self.assertEqual(compare(target, producer, {**link, "archive_use": use}),
                                     {"status": "archive_match", "differences": [], "archive_use": use})
                self.assert_incomplete(compare(target, producer, {**link, "archive_use": "unknown"}),
                                       "archive_use_invalid")

    def test_extended_has_no_archive_route(self):
        self.assertEqual(compare_d_archive(EXTENDED, D_REVISIONS, PROFILE, EXECUTABLE),
                         {"status": "not_applicable", "differences": []})
        self.assert_incomplete(compare_d_archive(EXTENDED, D_REVISIONS, PROFILE, EXECUTABLE,
                                               link_bytes=b"{}"), "archive_not_expected")

    def test_requires_distinct_byte_bound_producer_and_link_records(self):
        producer, link = fixtures(HEADLESS)
        pr, ph = bound(producer)
        lr, lh = bound({**link, "producer_record_sha256": ph})
        for kwargs, reason in (
            ({"link_bytes": lr, "link_record_sha256": lh}, "producer_record_missing_or_unbound"),
            ({"producer_bytes": pr, "producer_record_sha256": ph}, "link_record_missing_or_unbound"),
            ({"producer_bytes": pr, "producer_record_sha256": ph, "link_bytes": pr, "link_record_sha256": ph},
             "independent_link_record_required"),
            ({"producer_bytes": pr, "producer_record_sha256": ph, "link_bytes": lr+b" ", "link_record_sha256": lh},
             "link_record_missing_or_unbound"),
        ):
            self.assert_incomplete(compare_d_archive(HEADLESS, D_REVISIONS, PROFILE, EXECUTABLE, **kwargs), reason)

    def test_rejects_member_omission_duplication_reordering_and_wrong_source(self):
        producer, link = fixtures(PARITY)
        members = producer["members"]
        for changed in (members[:-1], members + members[:1], members[::-1],
                        [{**members[0], "source_blob": "0" * 40}, members[1]]):
            self.assert_incomplete(compare(PARITY, {**producer, "members": changed}, link),
                                   "archive_source_membership_mismatch")
        for changed in ([{**members[0], "object_name": members[1]["object_name"]}, members[1]],
                        [{**members[0], "object_sha256": None}, members[1]]):
            self.assert_incomplete(compare(PARITY, {**producer, "members": changed}, link),
                                   "object_member_identity_missing_or_invalid")
        self.assert_incomplete(compare(PARITY, producer, {**link, "direct_sources": sources(_MEMBERS)}),
                               "direct_source_membership_mismatch")
        self.assert_incomplete(compare(PARITY, producer, {**link, "direct_sources": link["direct_sources"][::-1]}),
                               "direct_source_membership_mismatch")

    def test_rejects_foreign_tuple_profile_tools_and_wrong_linked_artifact(self):
        producer, link = fixtures(HEADLESS)
        other = {**D_REVISIONS, "engine": "0" * 40}
        self.assert_incomplete(compare_d_archive(HEADLESS, other, PROFILE, EXECUTABLE),
                               "source_pin_or_profile_mismatch")
        self.assert_incomplete(compare(HEADLESS, {**producer, "revisions": other}, link), "producer_tuple_mismatch")
        self.assert_incomplete(compare(HEADLESS, producer, {**link, "profile": "release"}), "link_tuple_mismatch")
        for field in ("compiler", "archiver"):
            different = deepcopy(producer)
            del different[field]["sha256"]
            self.assert_incomplete(compare(HEADLESS, different, link), "producer_tool_missing_or_invalid")
        for bad in ({"linker": None}, {"link_exit": True}, {"link_exit": 1}):
            self.assert_incomplete(compare(HEADLESS, producer, {**link, **bad}), "link_tool_or_exit_invalid")
        for bad in ({"archive_sha256": "0" * 64}, {"archive_target": "other"},
                    {"executable_sha256": "0" * 64}, {"producer_record_sha256": "0" * 64}):
            pr, ph = bound(producer)
            actual = {**link, "producer_record_sha256": ph, **bad}
            self.assert_incomplete(compare(HEADLESS, producer, actual, pin_producer=False),
                                   "linked_artifact_identity_mismatch")


if __name__ == "__main__":
    unittest.main()
