"""Emit synthetic ETCpak compiler observations for a local Lua interpreter.

Run from the integration root with Python and pipe stdout to lua -.
"""

from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HELPER = ROOT / "egp-engine/xmake/native_object_commands.lua"
BASE = HERE / "native_object_commands_spec.lua"
SPEC = HERE / "native_etcpak_commands_spec.lua"


def lua_program():
    _, loader, base = BASE.read_text(encoding="utf-8-sig").partition("assert(loadfile(fixture.helper))()")
    setup, end, _ = base.partition("\nlocal function remove_flag")
    if not loader or not end:
        raise AssertionError("Object-command fixture no longer exposes its typed setup")
    checker = HELPER.read_text(encoding="utf-8-sig")
    cases = SPEC.read_text(encoding="utf-8-sig")
    return f"{checker}\nlocal function run(fixture)\n{setup}\n{cases}"


if __name__ == "__main__":
    print(lua_program(), end="")
