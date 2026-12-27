"""Output-only criteria for the three Services D World targets."""

import re


EXTENDED = "egp-world-extended"
HEADLESS = "egp-world-headless"
PARITY = "egp-world-parity"

EXTENDED_LINES = [
    f"native_world_extended: {suite}: PASS"
    for suite in ("registry", "query", "lifecycle", "oracle", "utility_selection")
]
HEADLESS_LINES = ["native_world: world and scheduler checks passed"]
PARITY_PASS = "native_world_parity: scheduler_parity: PASS"
ATTACHED_PREFIX = "scheduler parity: attached hashes "
REFERENCE_PREFIX = "scheduler parity: reference hashes "
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,19})")


def _hashes(line, prefix, count):
    if not line.startswith(prefix):
        return ()
    fields = line[len(prefix):].split(" ")
    if len(fields) != count or any(not _DECIMAL.fullmatch(field) for field in fields):
        return ()
    values = tuple(int(field) for field in fields)
    return values if all(value < 1 << 64 for value in values) else ()


def matches_d_run_output(target, stdout_lines, stderr_lines, run_exit, diagnostics):
    """Check trusted normalized output and run status for the fixed D source shape."""
    if (
        type(run_exit) is not int or run_exit != 0
        or type(diagnostics) is not int or diagnostics != 0
        or type(stderr_lines) is not list or stderr_lines
        or type(stdout_lines) is not list
        or any(type(line) is not str for line in stdout_lines)
    ):
        return False
    if target == EXTENDED:
        return stdout_lines == EXTENDED_LINES
    if target == HEADLESS:
        return stdout_lines == HEADLESS_LINES
    if target != PARITY or len(stdout_lines) != 3 or stdout_lines[2] != PARITY_PASS:
        return False

    attached = _hashes(stdout_lines[0], ATTACHED_PREFIX, 3)
    reference = _hashes(stdout_lines[1], REFERENCE_PREFIX, 7)
    return bool(
        reference and attached == (reference[1],) * 3
        and reference[1] == reference[2]
        and reference[5] == reference[6]
    )


OUTPUT_CONTRACT_VERSION = 1
PROFILE = "linux-x86_64-debug"

_D_REVISIONS = {
    "root": "79d6640489a631838209207d4282dd05e1762c83",
    "engine": "aeb09b2f1d0733976c33ac4271b613ea8de03a56",
    "gde": "e1002b81cb30532a1c82578c95a908f4df1e7415",
}

# Compiler closure and target Lua fragments from the exact reviewed D source inventory.
_SOURCE_BLOBS = {
    EXTENDED: {
        "egp-engine/core/egp_world/lifecycle.cpp": "30f298f62add4fc6a7467eb177b3ce47d119dbaa",
        "egp-engine/core/egp_world/lifecycle.h": "50ffc0c12ce18cc41f0a6a5f9183bb9c55dfc813",
        "egp-engine/core/egp_world/query.cpp": "8db34975e0b0bfef842a93fd82ea4b46e498d465",
        "egp-engine/core/egp_world/query.h": "bd9069cce3a68f9afff6f7879b716e06b3391b46",
        "egp-engine/core/egp_world/scheduler.cpp": "bedfe09639c37030bb5a666d23689941ca57829e",
        "egp-engine/core/egp_world/scheduler.h": "3b4b344b320f138bafd22be677b560541754e038",
        "egp-engine/core/egp_world/terrain_identity.h": "648b211cd8e34f160ce26966c1df42182c11249d",
        "egp-engine/core/egp_world/type_registry.cpp": "553b6e2ac033a81532719e7e86d1be116b7022d1",
        "egp-engine/core/egp_world/type_registry.h": "927e4f09b44d1f8aa691b913aaed8f41416c7ce6",
        "egp-engine/core/egp_world/utility_selection.h": "8470c03805b6ec79c94f9ddd98e2589882aa3fdb",
        "egp-engine/core/egp_world/world.cpp": "d7b2f7087d4c678e4a4a2138ef9cc406cd068802",
        "egp-engine/core/egp_world/world.h": "21eb947fda827743fd3aa032a190eb0fe036863a",
        "egp-tools/xmake/native_world_extended.lua": "13007677d4484ee5b5d12dc896b035470b7ef88c",
        "egp-validation/tests/native_world/extended.cpp": "ce56a1e4250e0d6658c419e0adfbb2f22958232f",
        "egp-validation/tests/native_world/lifecycle_cases.h": "4c97c2965048bb0d046a678b4ab76ed61c706162",
        "egp-validation/tests/native_world/oracle_cases.h": "35698390d3f1c3c3059240a0d13367c25e5d980b",
        "egp-validation/tests/native_world/query_cases.h": "3bd4dacda7f03a3803d12d3bad021c20c33d1a5b",
        "egp-validation/tests/native_world/registry_cases.h": "bd026b25995d95946dfa33052a483ae425d4b348",
        "egp-validation/tests/native_world/utility_selection_cases.h": "0f6ae3ca3eba4472d5af43e5298fb52a3ea352c6",
    },
    HEADLESS: {
        "egp-engine/core/egp_world/scheduler.cpp": "bedfe09639c37030bb5a666d23689941ca57829e",
        "egp-engine/core/egp_world/scheduler.h": "3b4b344b320f138bafd22be677b560541754e038",
        "egp-engine/core/egp_world/terrain_identity.h": "648b211cd8e34f160ce26966c1df42182c11249d",
        "egp-engine/core/egp_world/world.cpp": "d7b2f7087d4c678e4a4a2138ef9cc406cd068802",
        "egp-engine/core/egp_world/world.h": "21eb947fda827743fd3aa032a190eb0fe036863a",
        "egp-tools/xmake/native_world.lua": "bd94b91ad2532869952dbf5e1acb6894166cf1c2",
        "egp-validation/tests/native_world/main.cpp": "fdc55773e9816bc6a0d9d0524a8a049fe64f401d",
        "egp-validation/tests/native_world/negative_cases.h": "4ed5dc63f9819b5c6c4aa83ff5d2df5cd2eb09c2",
    },
    PARITY: {
        "egp-engine/core/egp_world/lifecycle.cpp": "30f298f62add4fc6a7467eb177b3ce47d119dbaa",
        "egp-engine/core/egp_world/lifecycle.h": "50ffc0c12ce18cc41f0a6a5f9183bb9c55dfc813",
        "egp-engine/core/egp_world/scheduler.cpp": "bedfe09639c37030bb5a666d23689941ca57829e",
        "egp-engine/core/egp_world/scheduler.h": "3b4b344b320f138bafd22be677b560541754e038",
        "egp-engine/core/egp_world/terrain_identity.h": "648b211cd8e34f160ce26966c1df42182c11249d",
        "egp-engine/core/egp_world/world.cpp": "d7b2f7087d4c678e4a4a2138ef9cc406cd068802",
        "egp-engine/core/egp_world/world.h": "21eb947fda827743fd3aa032a190eb0fe036863a",
        "egp-tools/xmake/native_world.lua": "bd94b91ad2532869952dbf5e1acb6894166cf1c2",
        "egp-tools/xmake/native_world_parity.lua": "91d3841428b54ed4445f8c495d657b05390eccb8",
        "egp-validation/tests/native_world/oracle_cases.h": "35698390d3f1c3c3059240a0d13367c25e5d980b",
        "egp-validation/tests/native_world/parity.cpp": "536c1113cd8d26b740bdaf4056d6071ed3ede606",
        "egp-validation/tests/native_world/scheduler_parity_cases.h": "509d394592f64a20beee2c849a855538dceeb1e3",
    },
}


def compare_d_output(record, *, contract_version):
    """Compare one trusted normalized D observation without admitting a receipt."""
    if type(contract_version) is not int or contract_version != OUTPUT_CONTRACT_VERSION:
        return {"status": "incomplete", "differences": ["unknown_contract_version"]}
    if type(record) is not dict:
        return {"status": "incomplete", "differences": ["invalid_observation"]}
    target = record.get("target")
    if type(target) is not str or target not in _SOURCE_BLOBS or record.get("profile") != PROFILE:
        return {"status": "incomplete", "differences": ["target_or_profile_mismatch"]}
    if record.get("revisions") != _D_REVISIONS:
        return {"status": "incomplete", "differences": ["source_pin_unreviewed"]}

    differences = []
    if record.get("source_blobs") != _SOURCE_BLOBS[target]:
        differences.append("source_blobs_mismatch")
    if not matches_d_run_output(
        target, record.get("stdout_lines"), record.get("stderr_lines"),
        record.get("run_exit"), record.get("diagnostics"),
    ):
        differences.append("run_output_mismatch")
    return {"status": "incomplete" if differences else "output_match", "differences": differences}
