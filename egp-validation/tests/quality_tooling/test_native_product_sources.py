"""Offline fixture checks and optional execution of the product source Lua spec."""

import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
SPEC = Path(__file__).with_name("native_product_sources_spec.lua")


DIRECT_FIXTURE = r"""
local function load_module(name, env)
    setmetatable(env, {__index = _G})
    local filename = fixture.engine .. "/xmake/" .. name .. ".lua"
    local chunk
    if setfenv then
        chunk = assert(loadfile(filename))
        setfenv(chunk, env)
    else
        chunk = assert(loadfile(filename, "t", env))
    end
    chunk()
    return env
end

path = {
    join = function(...) return table.concat({...}, "/") end,
    is_absolute = function(value) return value:match("^%a:/") or value:sub(1, 1) == "/" end,
    relative = function(value, root)
        if value:sub(1, #root + 1) == root .. "/" then return value:sub(#root + 2) end
        return value
    end,
}
function os.scriptdir() return fixture.engine .. "/xmake" end
function os.isfile(filename)
    local file = io.open(filename, "rb")
    if not file then return false end
    file:close()
    return true
end
function table.copy(source)
    local result = {}
    for key, value in pairs(source) do result[key] = value end
    return result
end
function table.join(left, right)
    local result = {}
    for _, list in ipairs({left, right}) do
        for _, value in ipairs(list) do table.insert(result, value) end
    end
    return result
end

local profile_name, expected_selection, firstparty
local function config_get(name)
    if name == "egp_engine_target" then return profile_name end
end
local imports = {
    ["core.project.config"] = {get = config_get},
    ["core.base.json"] = {loadfile = function() return fixture.profiles end},
    ["native_module_graph"] = {describe = function() return expected_selection end},
}
local function import(name) return assert(imports[name], name) end
imports.paths = load_module("paths", {})
imports.graph = load_module("graph", {import = import})
imports.graph.native_firstparty = function() return firstparty end
local describe = load_module("native_product_sources", {import = import}).describe
local compile_root, generated = fixture.engine .. "/logical-source", fixture.engine .. "/logical-generated"

local function check_etcpak(plan, compress)
    local count = 0
    for _, unit in ipairs(plan.units) do
        if unit.relative:match("^modules/etcpak/") then
            count = count + 1
            assert(unit.origin == "firstparty")
            local options = unit.options
            assert(#options.includedirs == 1 and options.includedirs[1] == compile_root .. "/thirdparty/etcpak")
            assert(#options.defines == (compress and 1 or 0))
            if compress then assert(options.defines[1] == "ETCPAK_COMPRESS_ENABLED") end
        end
    end
    assert(count == 3, "ETCpak registration, decompression and guarded compression units must remain")
end

local overrides = 0
for _, case in ipairs(fixture.cases) do
    profile_name, expected_selection, firstparty = case.profile, case.selection, case.firstparty
    local spec = {arch = "x86_64", graphics = "vulkan", input_root = fixture.engine,
                  compile_root = compile_root, sources = {}, generated_sources = {}}
    for _, rel in ipairs(case.platform) do table.insert(spec.sources, compile_root .. "/" .. rel) end
    for _, rel in ipairs(case.protocols) do table.insert(spec.generated_sources, generated .. "/" .. rel) end
    local plan = describe(fixture.engine, expected_selection, spec, generated)
    assert(plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false)
    assert(plan.name == expected_selection.name and plan.platform == expected_selection.platform
           and plan.mode == expected_selection.mode and plan.tools == expected_selection.service_profile.tools)
    local i = 0
    for _, group in ipairs({{firstparty, "firstparty"}, {case.platform, "platform"}, {case.protocols, "protocol"}}) do
        for _, rel in ipairs(group[1]) do
            i = i + 1
            local unit = assert(plan.units[i])
            local is_generated = rel:find(".gen.", 1, true) ~= nil
            assert(unit.relative == rel and unit.origin == group[2] and unit.generated == is_generated)
            assert(unit.file == (is_generated and generated or compile_root) .. "/" .. rel)
            if rel == "core/string/regex.cpp" then
                assert(unit.options.defines[1] == "PCRE2_STATIC")
            elseif rel == "platform/windows/cpu_feature_validation.c" then
                assert(#unit.options.cxflags == 1 and unit.options.cxflags[1] == "/arch:SSE2")
            elseif rel:find("^modules/jolt_physics/") then
                assert((unit.options.defines[4] == "JPH_DEBUG_RENDERER") == plan.tools)
            end
        end
    end
    assert(#plan.units == i)
    check_etcpak(plan, profile_name == "editor")
    if profile_name ~= "editor" then
        local selection = table.copy(expected_selection)
        selection.etcpak_export_templates = true
        check_etcpak(describe(fixture.engine, selection, spec, generated), true)
        selection.etcpak_export_templates = false
        check_etcpak(describe(fixture.engine, selection, spec, generated), false)
        check_etcpak(plan, false)
        overrides = overrides + 2
    end

    -- Change the generation selection independently of the adapter receipt.
    local stale = {}
    for name, value in pairs(expected_selection) do stale[name] = value end
    stale.sources = {}
    local ok, err = pcall(describe, fixture.engine, stale, spec, generated)
    assert(not ok and tostring(err):find("Mismatched native module sources count", 1, true))
    if #spec.generated_sources > 0 then
        table.insert(spec.generated_sources, spec.generated_sources[1])
        ok, err = pcall(describe, fixture.engine, expected_selection, spec, generated)
        assert(not ok and tostring(err):find("Repeated native translation unit", 1, true))
    end
end
assert(overrides == 12)
print("direct product sources: 12 defaults, 12 explicit ETCpak selections, 12 stale selections, 4 duplicate protocols")
"""


def direct_program():
    from test_native_wayland_helper import lua_literal

    profiles = json.loads((ENGINE / "xmake/target_profiles.json").read_text(encoding="utf-8"))
    cases = []
    for profile, mode in (
        ("editor", "debug"), ("editor", "release"),
        ("template_debug", "debug"), ("template_release", "release"),
    ):
        tools = profiles[profile]["tools"]
        for platform, wayland in (("windows", False), ("linux", False), ("linux", True)):
            modules = [
                "modules/etcpak/image_compress_etcpak.cpp",
                "modules/etcpak/image_decompress_etcpak.cpp",
                "modules/etcpak/register_types.cpp",
                "modules/jolt_physics/register_types.cpp",
            ]
            firstparty = [
                "main/main.cpp", "core/string/regex.cpp", *modules,
                "modules/register_module_types.gen.cpp", "platform/register_platform_apis.gen.cpp",
            ]
            protocols = []
            if tools:
                firstparty.extend((
                    "editor/export/register_exporters.gen.cpp",
                    "platform/windows/export/export.cpp", "platform/linuxbsd/export/export.cpp",
                ))
            if platform == "windows":
                firstparty.extend((
                    "platform/windows/cpu_feature_validation.c",
                    "platform/windows/godot_res.rc" if tools else "platform/windows/godot_res_template.rc",
                ))
                desktop = ["platform/windows/godot_windows.cpp"]
            else:
                desktop = ["platform/linuxbsd/godot_linuxbsd.cpp"]
                backend = "wayland" if wayland else "x11"
                desktop.append(f"platform/linuxbsd/{backend}/display_server_{backend}.cpp")
                if wayland:
                    protocols.append("platform/linuxbsd/wayland/protocol/wayland.gen.c")
            cases.append(dict(
                profile=profile, firstparty=firstparty, platform=desktop, protocols=protocols,
                selection=dict(
                    name=f"native_{profile}", platform=platform, mode=mode, module_inputs_ready=True,
                    enabled=False, product_enabled=False, modules=["etcpak", "jolt_physics"], sources=modules,
                    service_profile=dict(tools=tools, debug_features=profiles[profile]["debug_features"]),
                ),
            ))
    fixture = dict(engine=ENGINE.as_posix(), profiles=profiles, cases=cases)
    return f"local fixture = {lua_literal(fixture)}\n{DIRECT_FIXTURE}"


def run_direct():
    from test_native_wayland_helper import run_lua51

    program = direct_program()
    library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
    if library:
        run_lua51(ctypes.CDLL(library), program)
        return
    lua = shutil.which("lua") or shutil.which("luajit")
    if not lua:
        raise SystemExit("Direct verification needs lua, luajit, or EGP_TEST_LUA51_LIBRARY")
    subprocess.run([lua, "-"], input=program, text=True, encoding="utf-8", cwd=ROOT, check=True)


class NativeProductSourceTests(unittest.TestCase):
    def test_real_fixture_inputs(self):
        for path in (
            ENGINE / "xmake/native_product_sources.lua",
            ENGINE / "xmake/native_module_graph.lua",
            ENGINE / "xmake/graph.lua",
            ROOT / "egp-tools/xmake/platforms/spec.lua",
            SPEC,
        ):
            self.assertTrue(path.is_file(), path.name)
        for name in (
            "main/main.cpp",
            "core/string/regex.cpp",
            "modules/etcpak/image_compress_etcpak.cpp",
            "modules/etcpak/image_decompress_etcpak.cpp",
            "modules/etcpak/register_types.cpp",
            "modules/jolt_physics/register_types.cpp",
            "platform/linuxbsd/godot_linuxbsd.cpp",
            "platform/windows/godot_windows.cpp",
            "platform/windows/cpu_feature_validation.c",
            "platform/windows/godot_res.rc",
            "platform/windows/godot_res_template.rc",
        ):
            with self.subTest(path=name):
                self.assertTrue((ENGINE / name).is_file())

    def test_etcpak_decoder_callbacks_follow_the_encoder_guard(self):
        source = (ENGINE / "modules/etcpak/register_types.cpp").read_text(encoding="utf-8")
        initialize = source.split("void initialize_etcpak_module", 1)[1].split(
            "void uninitialize_etcpak_module", 1
        )[0]
        encoder, decoder = initialize.split("#ifdef ETCPAK_COMPRESS_ENABLED", 1)[1].split("#endif", 1)
        self.assertIn("Image::_image_compress_etc1_func = _compress_etc1;", encoder)
        for version in (1, 2):
            callback = f"Image::_image_decompress_etc{version} = _decompress_etc;"
            self.assertIn(callback, decoder)
            self.assertNotIn(callback, encoder)
        self.assertNotIn("#if", decoder)

    def test_lua_spec_covers_all_comparison_modes(self):
        # The portable Python phase checks the spec's fixture matrix. The Lua
        # phase is explicit so a missing interpreter cannot look like a Lua pass.
        text = SPEC.read_text(encoding="utf-8")
        for name, mode in (
            ("editor", "debug"), ("editor", "release"),
            ("template_debug", "debug"), ("template_release", "release"),
        ):
            self.assertIn(f'{{"{name}", "{mode}"}}', text)
        for name in ("windows", "linux"):
            self.assertIn(f'"{name}"', text)


if __name__ == "__main__":
    run_lua = "--lua" in sys.argv
    direct = "--direct-lua" in sys.argv
    if run_lua:
        sys.argv.remove("--lua")
    if direct:
        sys.argv.remove("--direct-lua")
    result = unittest.main(exit=False).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    if direct:
        run_direct()
    if run_lua:
        xmake = shutil.which("xmake")
        if not xmake:
            raise SystemExit("Lua verification requires an installed xmake on PATH")
        environment = dict(os.environ, XMAKE_STATS="false")
        result = subprocess.run([xmake, "lua", str(SPEC), str(ROOT)], cwd=ROOT, env=environment, check=False)
        raise SystemExit(result.returncode)
