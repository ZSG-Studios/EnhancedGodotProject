"""Compare trusted, existing N0 quality-registry result.json records offline."""

import argparse
import hashlib
import json
from pathlib import Path
import re


PLATFORMS = ("linux", "windows")
REPOSITORIES = {"root", "engine", "gde"}
STATES = {"plan": "PLAN_ONLY", "execute": "PASS"}


def valid_digest(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]+", value) is not None and len(value) == size


def valid_ids(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(item, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", item)
                    for item in value)
            and len(set(value)) == len(value))


def valid_expected(expected):
    if not isinstance(expected, dict):
        return False
    revisions, platforms = expected.get("revisions"), expected.get("platforms")
    return (isinstance(revisions, dict) and revisions.keys() == REPOSITORIES
            and all(valid_digest(value, 40) for value in revisions.values())
            and isinstance(expected.get("profile"), str) and bool(expected["profile"])
            and expected.get("mode") in tuple(STATES)
            and isinstance(platforms, dict) and platforms.keys() == set(PLATFORMS)
            and all(isinstance(row, dict) and valid_ids(row.get("selected"))
                    and valid_digest(row.get("registry_sha256"), 64) for row in platforms.values()))


def json_object(raw):
    try:
        value = json.loads(raw) if raw is not None else None
    except (ValueError, UnicodeError):
        return None
    return value if isinstance(value, dict) else None


def compare_platform(expected, platform, receipt_bytes, identity):
    requirement = expected["platforms"][platform]
    wanted_ids = set(requirement["selected"])
    execute = expected["mode"] == "execute"
    differences = []
    detail = {
        "status": "incomplete",
        "expected_selected": len(wanted_ids),
        "observed_selected": None,
        "observed_executed": None,
        "observed_failed": None,
        "observed_passing_rows": None,
        "differences": differences,
    }
    if not isinstance(identity, dict):
        differences.append("identity_missing_or_invalid")
    else:
        if identity.get("revisions") != expected["revisions"]:
            differences.append("revision_mismatch")
        if identity.get("profile") != expected["profile"]:
            differences.append("profile_mismatch")
        if receipt_bytes is not None and identity.get("receipt_sha256") != hashlib.sha256(receipt_bytes).hexdigest():
            differences.append("receipt_digest_mismatch")

    receipt = json_object(receipt_bytes)
    if receipt is None:
        differences.append("receipt_missing_or_invalid")
        return detail

    if type(receipt.get("schema")) is not int or receipt["schema"] != 1:
        differences.append("receipt_schema_mismatch")
    if receipt.get("platform") != platform:
        differences.append("platform_mismatch")
    if receipt.get("registry_sha256") != requirement["registry_sha256"]:
        differences.append("registry_digest_mismatch")
    if receipt.get("state") != STATES[expected["mode"]]:
        differences.append("receipt_state_mismatch")

    selected = receipt.get("selected")
    if isinstance(selected, list):
        detail["observed_selected"] = len(selected)
    if not valid_ids(selected) or set(selected) != wanted_ids:
        differences.append("selected_ids_mismatch")

    expected_counts = {"executed": len(wanted_ids) if execute else 0, "failed": 0}
    for name, count in expected_counts.items():
        value = receipt.get(name)
        if type(value) is int and value >= 0:
            detail[f"observed_{name}"] = value
        if type(value) is not int or value != count:
            differences.append(f"{name}_total_mismatch")

    results = receipt.get("results")
    if not isinstance(results, list):
        differences.append("rows_missing_or_invalid")
        return detail

    rows = {}
    duplicates = set()
    for row in results:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            differences.append("invalid_row")
            continue
        row_id = row["id"]
        if row_id not in wanted_ids:
            differences.append("unexpected_row")
            continue
        if row_id in rows:
            differences.append(f"duplicate_row:{row_id}")
            duplicates.add(row_id)
            continue
        rows[row_id] = row

    passing = set()
    for row_id in sorted(wanted_ids):
        row = rows.get(row_id)
        if row is None:
            differences.append(f"missing_row:{row_id}")
        elif execute:
            if (row.get("state") != "PASS" or row.get("process_started") is not True
                    or type(row.get("exit")) is not int or row["exit"] != 0
                    or not valid_digest(row.get("log_sha256"), 64)
                    or row.get("changed_inputs") or row.get("skipped")):
                differences.append(f"execution_row_mismatch:{row_id}")
            else:
                passing.add(row_id)
        elif (row.get("state") != "PLANNED" or row.get("process_started") is not False
              or row.get("exit") is not None or row.get("log_sha256") is not None):
            differences.append(f"plan_row_mismatch:{row_id}")

    detail["observed_passing_rows"] = len(passing - duplicates)
    if not differences:
        detail["status"] = "match"
    return detail


def compare(expected, receipts, identities):
    """Return a path-free comparison report from result bytes and trusted run identity records."""
    if not valid_expected(expected):
        return {"schema": 1, "status": "incomplete", "execution_proven": False,
                "differences": ["expectation_missing_or_invalid"]}
    platforms = {
        platform: compare_platform(expected, platform, receipts.get(platform), identities.get(platform))
        for platform in PLATFORMS
    }
    status = "match" if all(row["status"] == "match" for row in platforms.values()) else "incomplete"
    return {"schema": 1, "status": status, "mode": expected["mode"],
            "execution_proven": status == "match" and expected["mode"] == "execute",
            "platforms": platforms}


def read(path):
    if path is not None:
        try:
            return path.read_bytes()
        except OSError:
            pass
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path, required=True)
    for platform in PLATFORMS:
        parser.add_argument(f"--{platform}-result", type=Path)
        parser.add_argument(f"--{platform}-identity", type=Path)
    args = parser.parse_args()
    result = compare(
        json_object(read(args.expected)),
        {platform: read(getattr(args, f"{platform}_result")) for platform in PLATFORMS},
        {platform: json_object(read(getattr(args, f"{platform}_identity"))) for platform in PLATFORMS},
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())

