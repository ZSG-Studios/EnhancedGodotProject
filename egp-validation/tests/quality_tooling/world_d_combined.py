"""Compose the separate Services D output and archive checks offline."""

from hashlib import sha256

from n0_comparison import json_object, valid_digest
from world_d_archive import compare_d_archive
from world_d_output import EXTENDED
from world_receipts import compare_d_target


def _compile_reason(raw, digest, target, revisions, profile, receipt, producer, link):
    if type(raw) is not bytes or not valid_digest(digest, 64) or sha256(raw).hexdigest() != digest:
        return "compile_record_missing_or_unbound"
    compile_record = json_object(raw)
    if (
        compile_record is None or type(compile_record.get("schema")) is not int
        or compile_record["schema"] != 1
    ):
        return "compile_record_invalid"
    if (
        compile_record.get("target") != target or compile_record.get("revisions") != revisions
        or compile_record.get("profile") != profile
    ):
        return "compile_tuple_mismatch"
    if link.get("compile_record_sha256") != digest:
        return "link_compile_binding_mismatch"
    if compile_record.get("archive_compiler") != producer["compiler"]:
        return "archive_compiler_mismatch"
    compiler = compile_record.get("direct_compiler")
    if (
        type(compiler) is not dict or type(compiler.get("name")) is not str or not compiler["name"].strip()
        or not valid_digest(compiler.get("sha256"), 64)
    ):
        return "direct_compiler_missing_or_invalid"

    for field, witnessed_units in (
        ("direct_units", link["direct_sources"]),
        ("archive_units", producer["members"]),
    ):
        units = compile_record.get(field)
        if type(units) is not list or len(units) != len(witnessed_units):
            return "compile_source_membership_mismatch"
        for unit, witnessed in zip(units, witnessed_units, strict=True):
            if (
                type(unit) is not dict or unit.get("source_path") != witnessed["source_path"]
                or unit.get("source_blob") != witnessed["source_blob"]
            ):
                return "compile_source_membership_mismatch"
            key = unit["source_path"].rsplit("/", 1)[-1]
            if unit.get("flags") != receipt["compile_flags"][key]:
                return "compile_flags_mismatch"
            if type(unit.get("exit")) is not int or unit["exit"] != 0:
                return "compile_exit_missing_or_failed"
            object_digest = unit.get("object_sha256")
            if not valid_digest(object_digest, 64) or object_digest != witnessed.get("object_sha256"):
                return "compiled_object_identity_mismatch"
    return None


def compare_d_combined(target, revisions, receipt_bytes, identity, *, output_contract_version,
                       compile_bytes=None, compile_record_sha256=None,
                       producer_bytes=None, producer_record_sha256=None,
                       link_bytes=None, link_record_sha256=None):
    """Check trusted independent observations without changing receipt admission."""
    output = compare_d_target(
        target, revisions, receipt_bytes, identity, output_contract_version=output_contract_version,
    )
    result = {"status": "incomplete", "differences": [], "output": output, "archive": None}
    if output["status"] != "output_match":
        result["differences"] = list(output["differences"])
        return result

    receipt = json_object(receipt_bytes)
    profile = receipt["profile"]
    archive = compare_d_archive(
        target, revisions, profile, receipt["artifact_sha256"],
        producer_bytes=producer_bytes, producer_record_sha256=producer_record_sha256,
        link_bytes=link_bytes, link_record_sha256=link_record_sha256,
    )
    result["archive"] = archive
    expected = "not_applicable" if target == EXTENDED else "archive_match"
    if archive["status"] != expected:
        result["differences"] = list(archive["differences"])
        return result

    if target == EXTENDED:
        reason = "archive_compile_evidence_not_expected" if (
            compile_bytes is not None or compile_record_sha256 is not None
        ) else None
    elif compile_record_sha256 in (producer_record_sha256, link_record_sha256):
        reason = "independent_compile_record_required"
    else:
        reason = _compile_reason(
            compile_bytes, compile_record_sha256, target, revisions, profile, receipt,
            json_object(producer_bytes), json_object(link_bytes),
        )
    if reason is not None:
        result["differences"] = [reason]
        return result
    result["status"] = "combined_match"
    return result
