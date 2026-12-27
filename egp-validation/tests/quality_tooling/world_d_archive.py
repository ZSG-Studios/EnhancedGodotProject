"""Check separately retained Services D archive and link observations offline."""

from hashlib import sha256

from n0_comparison import json_object, valid_digest
from world_d_output import EXTENDED, HEADLESS, PARITY, PROFILE


D_REVISIONS = {
    "root": "79d6640489a631838209207d4282dd05e1762c83",
    "engine": "aeb09b2f1d0733976c33ac4271b613ea8de03a56",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}
ARCHIVE_TARGET = "egp-world"
_MEMBERS = (
    ("egp-engine/core/egp_world/world.cpp", "d7b2f7087d4c678e4a4a2138ef9cc406cd068802"),
    ("egp-engine/core/egp_world/scheduler.cpp", "bedfe09639c37030bb5a666d23689941ca57829e"),
)
_DIRECT = {
    HEADLESS: (
        ("egp-validation/tests/native_world/main.cpp", "fdc55773e9816bc6a0d9d0524a8a049fe64f401d"),
    ),
    PARITY: (
        ("egp-engine/core/egp_world/lifecycle.cpp", "30f298f62add4fc6a7467eb177b3ce47d119dbaa"),
        ("egp-validation/tests/native_world/parity.cpp", "536c1113cd8d26b740bdaf4056d6071ed3ede606"),
    ),
}


def _incomplete(reason):
    return {"status": "incomplete", "differences": [reason]}


def _matches_sources(rows, expected):
    if type(rows) is not list or any(type(row) is not dict for row in rows):
        return False
    return tuple((row.get("source_path"), row.get("source_blob")) for row in rows) == expected


def _bound_record(raw, digest):
    if type(raw) is not bytes or not valid_digest(digest, 64) or sha256(raw).hexdigest() != digest:
        return None
    value = json_object(raw)
    return value if value is not None and type(value.get("schema")) is int and value["schema"] == 1 else None


def _tool(value):
    return (
        type(value) is dict and type(value.get("name")) is str and bool(value["name"].strip())
        and valid_digest(value.get("sha256"), 64)
    )


def compare_d_archive(target, revisions, profile, executable_sha256, *,
                      producer_bytes=None, producer_record_sha256=None,
                      link_bytes=None, link_record_sha256=None):
    """Compare independently retained observations. Supplied digest bindings must be trusted."""
    if type(target) is not str or target not in (EXTENDED, HEADLESS, PARITY):
        return _incomplete("target_mismatch")
    if type(revisions) is not dict or revisions != D_REVISIONS or profile != PROFILE:
        return _incomplete("source_pin_or_profile_mismatch")
    if target == EXTENDED:
        if any(value is not None for value in (producer_bytes, producer_record_sha256, link_bytes, link_record_sha256)):
            return _incomplete("archive_not_expected")
        return {"status": "not_applicable", "differences": []}
    if not valid_digest(executable_sha256, 64):
        return _incomplete("executable_identity_missing_or_invalid")

    producer = _bound_record(producer_bytes, producer_record_sha256)
    if producer is None:
        return _incomplete("producer_record_missing_or_unbound")
    if producer.get("target") != ARCHIVE_TARGET or producer.get("revisions") != revisions or producer.get("profile") != profile:
        return _incomplete("producer_tuple_mismatch")
    if not _tool(producer.get("compiler")) or not _tool(producer.get("archiver")):
        return _incomplete("producer_tool_missing_or_invalid")
    digest = producer.get("archive_sha256")
    if not valid_digest(digest, 64):
        return _incomplete("archive_identity_missing_or_invalid")
    members = producer.get("members")
    if not _matches_sources(members, _MEMBERS):
        return _incomplete("archive_source_membership_mismatch")
    names = [member.get("object_name") for member in members]
    if (
        any(type(name) is not str or not name.strip() or "/" in name or chr(92) in name for name in names)
        or len(set(names)) != len(names)
        or any(not valid_digest(member.get("object_sha256"), 64) for member in members)
    ):
        return _incomplete("object_member_identity_missing_or_invalid")

    if producer_record_sha256 == link_record_sha256:
        return _incomplete("independent_link_record_required")
    link = _bound_record(link_bytes, link_record_sha256)
    if link is None:
        return _incomplete("link_record_missing_or_unbound")
    if link.get("target") != target or link.get("revisions") != revisions or link.get("profile") != profile:
        return _incomplete("link_tuple_mismatch")
    if not _tool(link.get("linker")) or type(link.get("link_exit")) is not int or link["link_exit"] != 0:
        return _incomplete("link_tool_or_exit_invalid")
    if not _matches_sources(link.get("direct_sources"), _DIRECT[target]):
        return _incomplete("direct_source_membership_mismatch")
    if (
        link.get("archive_target") != ARCHIVE_TARGET or link.get("archive_sha256") != digest
        or link.get("producer_record_sha256") != producer_record_sha256
        or link.get("executable_sha256") != executable_sha256
    ):
        return _incomplete("linked_artifact_identity_mismatch")

    result = {"status": "archive_match", "differences": []}
    if "archive_use" in link:
        if link["archive_use"] not in ("fresh", "reuse"):
            return _incomplete("archive_use_invalid")
        result["archive_use"] = link["archive_use"]
    return result
