"""Emit the pure mirror-header regression for a local Lua interpreter.

From the integration root, run this file with Python and pipe stdout to lua -.
Only the authored helper and the synthetic Lua spec are loaded.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "egp-engine/xmake/native_mirror_headers.lua"
SPEC = Path(__file__).with_name("native_mirror_headers_spec.lua")


def lua_program():
    return HELPER.read_text(encoding="utf-8") + "\n" + SPEC.read_text(encoding="utf-8")


if __name__ == "__main__":
    print(lua_program(), end="")
