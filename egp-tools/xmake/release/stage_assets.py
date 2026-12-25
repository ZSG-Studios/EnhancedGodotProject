#!/usr/bin/env python3
"""Check staged EGP release assets before upload. Read-only; never uploads.

Usage: stage_assets.py <staging_dir> <expected.json> [--extra-file PRIVATE_PATTERNS]
expected.json: {"assets": {"<asset name>": "<sha256>"}} built from the producer receipt
(addon zips: from package_addons.py output).
Every member (recursing into zip/nupkg/tpz/tar) goes through check_no_host_paths.py beside this file
with the hash-pinned third-party-allowlist.json, plus the extra internal markers below and the private
patterns of --extra-file (one regex per line; kept under .egp-data, never in source).
Symbol files are refused, except the native addon PDBs that ship in the Windows addon zip
(addons/<addon>/bin/windows/*.template_debug.x86_64.pdb), which are still scanned for host paths.
Writes <staging_dir>/SHA256SUMS only when every check passes.
"""
import hashlib, importlib.util, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("gate", HERE / "check_no_host_paths.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)
EXTRA = [r"C:\\Users\\", r"dev-server", r"dev-laptop", r"\.egp-data"]
ALLOW = gate.load_allow(HERE / "third-party-allowlist.json")
SYMBOLS = (".pdb", ".debug", ".dbg", ".snupkg")
# R6: the Windows addon zip carries the PDB of each native addon's debug DLL beside it; nothing else ships symbols.
SYMBOL_ZIP = "EGP-0.1.0-addons-windows-x86_64.zip"
SHIPPED_PDB = re.compile(r"^addons/[^/]+/bin/windows/[^/]+\.template_debug\.x86_64\.pdb$", re.I)
# Build receipts and internal manifests never ship (coordinator decision 2026-12-09).
RECEIPTS = ("xmake-install-receipt.json", "xmake-shared-receipt.json", "friflo-provenance.json", "composed-profile.json")
LIMIT = 2 * 1024**3
# Removed from the project before 0.1 (user decision 2026-12-09); no asset may carry them.
NOT_PUBLIC = re.compile(r"gpui|duckdb", re.I)


def shipped_symbol(asset, inner):
    """True only for a native addon PDB at its place in the Windows addon zip (not nested deeper)."""
    head, _, member = inner.partition("!")
    return asset == SYMBOL_ZIP and "!" not in member and bool(SHIPPED_PDB.match(member))


def main():
    args = sys.argv[1:]
    private = None
    if "--extra-file" in args:
        at = args.index("--extra-file")
        private = Path(args[at + 1])
        del args[at:at + 2]
    if len(args) != 2:
        sys.exit("usage: stage_assets.py <staging_dir> <expected.json> [--extra-file PRIVATE_PATTERNS]")
    extra = EXTRA + gate.extra_patterns(private)
    PATTERN = re.compile("|".join(gate.PATTERNS + extra), re.I)
    OWN = re.compile("|".join(gate.OWN + extra), re.I)
    stage, expected = Path(args[0]), json.loads(Path(args[1]).read_text())["assets"]
    errors, sums = [], []
    for name, want in sorted(expected.items()):
        p = stage / name
        data = p.read_bytes()
        got = hashlib.sha256(data).hexdigest()
        if got != want:
            errors.append(f"{name}: sha256 {got} != receipt {want}")
        if len(data) >= LIMIT:
            errors.append(f"{name}: exceeds the 2 GiB GitHub asset limit")
        for inner, blob in gate.members(p):
            if inner.lower().endswith(SYMBOLS) and not shipped_symbol(name, inner):
                errors.append(f"{inner}: symbol file")
            if NOT_PUBLIC.search(inner.replace("\\", "/")):
                errors.append(f"{inner}: removed addon (GPUI/DuckDB) content")
            if inner.endswith(RECEIPTS):
                errors.append(f"{inner}: build receipt/manifest must not ship")
            member = inner.split("!", 1)[1] if "!" in inner else Path(inner).name
            if PATTERN.search(member):
                errors.append(f"{inner}: private member name")
            hits, _ = gate.check(inner, blob, PATTERN, OWN, ALLOW)
            for kind, offset, text in hits[:3]:
                errors.append(f"{inner} {kind}@{offset:#x}: private host path: {text}")
        sums.append(f"{got}  {name}")
    if sorted(x.name for x in stage.iterdir() if x.name != "SHA256SUMS") != sorted(expected):
        errors.append("staging dir holds files not in expected.json")
    if errors:
        print("\n".join(errors))
        return 1
    # Bytes, not text mode: on Windows text mode writes CRLF, and `sha256sum -c` then fails on every line.
    (stage / "SHA256SUMS").write_bytes(("\n".join(sums) + "\n").encode("ascii"))
    print(f"OK {len(sums)} assets; SHA256SUMS written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
