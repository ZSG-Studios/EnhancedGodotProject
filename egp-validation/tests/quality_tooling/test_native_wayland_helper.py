"""Execute the authored Wayland helper with a private, mocked producer.

Use a local lua/luajit CLI, or point EGP_TEST_LUA51_LIBRARY at an existing
Lua 5.1-compatible shared library. No scanner or xmake process is used.
"""

import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "egp-engine/xmake/native_wayland_inputs.lua"
MANIFEST = ROOT / "egp-tools/xmake/platforms/wayland-protocols.json"
PROTOCOL_DIR = "platform/linuxbsd/wayland/protocol"


def lua_literal(value):
    if isinstance(value, dict):
        members = (f"[{lua_literal(k)}]={lua_literal(v)}" for k, v in value.items())
        return "{" + ",".join(members) + "}"
    if isinstance(value, list):
        return "{" + ",".join(map(lua_literal, value)) + "}"
    return json.dumps(value, ensure_ascii=False)


def run_lua51(library, source):
    api = {
        "luaL_newstate": ([], ctypes.c_void_p),
        "luaL_openlibs": ([ctypes.c_void_p], None),
        "luaL_loadstring": ([ctypes.c_void_p, ctypes.c_char_p], ctypes.c_int),
        "lua_pcall": ([ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int], ctypes.c_int),
        "lua_tolstring": ([ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p], ctypes.c_char_p),
        "lua_close": ([ctypes.c_void_p], None),
    }
    for name, (arguments, result) in api.items():
        function = getattr(library, name)
        function.argtypes, function.restype = arguments, result
    state = library.luaL_newstate()
    if not state:
        raise RuntimeError("Failed to allocate the Lua test state")
    try:
        library.luaL_openlibs(state)
        if library.luaL_loadstring(state, source.encode()) or library.lua_pcall(state, 0, 0, 0):
            error = library.lua_tolstring(state, -1, None)
            raise AssertionError(error.decode(errors="replace") if error else "Lua fixture failed")
    finally:
        library.lua_close(state)


MOCK_AND_CHECK = r"""
local calls, checked_receipt = 0, false
path = {
    join = function(...) return table.concat({...}, "/") end,
    is_absolute = function(p) return p:sub(1, 1) == "/" or p:match("^%a:/") ~= nil end,
    filename = function(p) return p:match("([^/]+)$") end,
    directory = function(p) return p:match("^(.*)/[^/]+$") end
}
os.host = function() return fixture.host end
os.isfile = function(p)
    local f = io.open(p, "rb")
    if not f then return false end
    f:close()
    return true
end
local function write(file, data)
    local f = assert(io.open(file, "wb"))
    assert(f:write(data))
    assert(f:close())
end
os.vrunv = function(executable, argv)
    calls = calls + 1
    assert(calls == 1 and executable == fixture.python and #argv == 6, "wrong producer dispatch")
    local expected = {"-B", fixture.generator, "--engine", fixture.spec.input_root,
        "--generated", fixture.generated}
    for i, value in ipairs(expected) do assert(argv[i] == value, "producer argv drift") end
    if fixture.kind == "producer_failure" then error("fixture producer failed") end
    for i, row in ipairs(fixture.rows) do
        if fixture.kind ~= "missing_c" or i ~= 2 then
            write(row.output, fixture.output_text[i])
        end
    end
    write(fixture.receipt, fixture.receipt_text)
end
import = function(name)
    assert(name == "core.base.json", "unexpected xmake import")
    return {loadfile = function(file)
        if file == fixture.manifest then return fixture.pairs end
        assert(file == fixture.receipt and os.isfile(file), "receipt not written")
        checked_receipt = true
        if fixture.kind == "bad_order" then
            fixture.rows[1], fixture.rows[2] = fixture.rows[2], fixture.rows[1]
        elseif fixture.kind == "bad_digest" then
            fixture.rows[2].output_sha256 = string.rep("0", 64)
        end
        return fixture.rows
    end}
end
hash = {sha256 = function(file)
    assert(os.isfile(file), "hash requested for missing file")
    return assert(fixture.digests[file], "hash requested outside fixture")
end}

assert(loadfile(fixture.helper))()
assert(calls == 0 and not checked_receipt, "import triggered generation")
if fixture.kind == "disabled_wayland" then
    fixture.spec.wayland_generator = nil
    fixture.spec.wayland_manifest = nil
end
local ok, result = pcall(generate, fixture.python, fixture.generated, fixture.spec)
assert(calls == fixture.calls, "wrong producer call count")
assert(checked_receipt == fixture.check_receipt, "wrong receipt read stage")
if fixture.diagnostic then
    assert(not ok and tostring(result):find(fixture.diagnostic, 1, true), tostring(result))
else
    assert(ok, tostring(result))
    assert(result.receipt == fixture.receipt)
    assert(result.enabled == false and result.product_enabled == false and result.startup_verified == false)
    assert(#result.headers == 28 and #result.sources == 28)
    for i = 1, 28 do
        assert(result.headers[i] == fixture.rows[2*i-1].output)
        assert(result.sources[i] == fixture.rows[2*i].output)
    end
end
"""


def prepare_fixture(directory, kind, calls, check_receipt, diagnostic=None, host="linux"):
    source = directory / "source"
    generated = directory / "generated"
    output_dir = generated / PROTOCOL_DIR
    output_dir.mkdir(parents=True)
    python = directory / "python"
    python.touch()
    generator = source / "wayland.py"
    generator.parent.mkdir()
    generator.touch()
    manifest = source / MANIFEST.name
    pairs = json.loads(MANIFEST.read_bytes())
    manifest.write_text(json.dumps(pairs), encoding="utf-8")

    inputs, rows, contents, digests = [], [], [], {}
    for name, xml in pairs:
        input_file = source / (xml[1:] if xml.startswith("#") else f"platform/linuxbsd/wayland/{xml}")
        input_file.parent.mkdir(parents=True, exist_ok=True)
        input_bytes = f"fixture XML for {name}\n".encode()
        input_file.write_bytes(input_bytes)
        inputs.append(input_file.as_posix())
        digests[inputs[-1]] = sha256(input_bytes).hexdigest()
        for suffix in ("h", "c"):
            output = (output_dir / f"{name}.gen.{suffix}").as_posix()
            content = f"fixture output for {name}.{suffix}\n"
            contents.append(content)
            digests[output] = sha256(content.encode()).hexdigest()
            rows.append({"input": inputs[-1], "output": output, "input_sha256": digests[inputs[-1]],
                         "output_sha256": digests[output]})
    if kind == "duplicate_protocol":
        pairs[1][0] = pairs[0][0]

    fixture = {
        "kind": kind, "calls": calls, "check_receipt": check_receipt, "host": host,
        "helper": HELPER.as_posix(), "python": python.as_posix(), "generator": generator.as_posix(),
        "manifest": manifest.as_posix(), "generated": generated.as_posix(), "pairs": pairs,
        "rows": rows, "output_text": contents, "digests": digests,
        "receipt": (output_dir / "receipt.json").as_posix(),
        "receipt_text": json.dumps(rows),
        "spec": {
            "arch": "x86_64", "input_root": source.as_posix(),
            "wayland_generator": generator.as_posix(), "wayland_manifest": manifest.as_posix(),
            "generator_inputs": [generator.as_posix(), manifest.as_posix(), *inputs],
            "generated_sources": [row["output"] for row in rows[1::2]],
        },
    }
    if diagnostic is not None:
        fixture["diagnostic"] = diagnostic
    return fixture


class NativeWaylandHelperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def check_fixture(self, *args, **kwargs):
        with tempfile.TemporaryDirectory(prefix="egp-wayland-helper-") as scratch:
            directory = Path(scratch).resolve()
            fixture = prepare_fixture(directory, *args, **kwargs)
            program = f"local fixture = {lua_literal(fixture)}\n{MOCK_AND_CHECK}"
            if self.library:
                run_lua51(self.library, program)
            else:
                result = subprocess.run([self.lua, "-"], input=program, text=True, encoding="utf-8",
                                        capture_output=True, cwd=directory, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_protocols_and_disabled_result(self):
        self.check_fixture("success", 1, True)

    def test_missing_c_output(self):
        self.check_fixture("missing_c", 1, True, "Mismatched Wayland output")

    def test_duplicate_protocol_never_dispatches(self):
        self.check_fixture("duplicate_protocol", 0, False, "Invalid or duplicate Wayland protocol name")

    def test_bad_receipt_order(self):
        self.check_fixture("bad_order", 1, True, "Mismatched Wayland output")

    def test_bad_receipt_digest(self):
        self.check_fixture("bad_digest", 1, True, "Wayland receipt digest mismatch")

    def test_producer_failure_never_reads_receipt(self):
        self.check_fixture("producer_failure", 1, False, "fixture producer failed")

    def test_disabled_wayland_spec_never_dispatches(self):
        self.check_fixture("disabled_wayland", 0, False, "Require the declared Wayland generator")

    def test_wrong_host_never_dispatches(self):
        self.check_fixture("wrong_host", 0, False, "Wayland generation requires native Linux", host="windows")


if __name__ == "__main__":
    unittest.main()
