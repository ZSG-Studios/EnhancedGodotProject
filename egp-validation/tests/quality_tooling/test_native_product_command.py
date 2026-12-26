"""Execute the authored product-plan target callback with portable Lua fixtures."""

import ctypes
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_native_core_inputs import GRAPHICAL_CASES, INVENTORY, platform_selection
from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
COMMAND = ROOT / "egp-tools/xmake/native_product_plan.lua"
SPEC = Path(__file__).with_name("native_product_command_spec.lua")


# Load the production receipt assembler, command and declaration adapters.
# Graph discovery, physical files, vendor closure and Xmake dispatch are seams.
COMPOSED = r"""
local legacy, expected = fixture.legacy, fixture.selection
for k, v in pairs(expected) do selection[k] = v end
for k, v in pairs(fixture.core) do core[k] = v end
core.commit = fixture.commit
local firstparty = {"main/main.cpp", unit}
for _, file in ipairs(selection.sources) do table.insert(firstparty, file) end
for _, file in ipairs(core.generated_sources) do table.insert(firstparty, file) end
if legacy.tools then
    table.insert(firstparty, "platform/windows/export/export.cpp")
    table.insert(firstparty, "platform/linuxbsd/export/export.cpp")
end
if platform == "windows" then
    table.insert(firstparty, "platform/windows/cpu_feature_validation.c")
    table.insert(firstparty, legacy.tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc")
end
local providers = {}
providers["core.project.config"] = {get = function(key) return options[key] end}
providers["core.base.json"] = {
    decode = function() return fixture.protocols end,
    loadfile = function(file)
        if file == mirror .. "/compression/compression-generation.json" then return fixture.compression end
        assert(file:find("wayland%-protocols%.json$"), file)
        return fixture.protocols
    end
}
providers.graph = {
    profile = function() return legacy end,
    platform = function(value) assert(value == platform); return value end,
    graphics = function() return "vulkan" end,
    native_firstparty = function() return firstparty end,
    firstparty = function() return firstparty end,
    modules = function() return selection.service_profile.modules end,
    file_options = function() return {} end,
    includes = function() return {} end,
    definitions = function()
        local flags = {"RD_ENABLED", "FORWARD_RD_ENABLED"}
        if legacy.tools then table.insert(flags, "TOOLS_ENABLED") end
        if legacy.debug_features then table.insert(flags, "DEBUG_ENABLED") end
        return flags
    end,
    optimization = function() return "none" end,
    msvc_flags = function() return {cflags = {}, cxflags = {}, cxxflags = {}} end,
}
providers.native_profiles = {profiles = function()
    return {[name] = {tools = legacy.tools, debug_features = legacy.debug_features,
        mode = legacy.mode, graphics = "vulkan", renderer = "forward_plus"}}
end}
providers.native_module_graph = {describe = function() return expected end}
local function relative(file, base)
    assert(file:sub(1, #base + 1) == base .. "/", file)
    return file:sub(#base + 2)
end
providers.paths = {relative_inside = relative, contained_relative = function(file) return not path.is_absolute(file) end}
providers.warnings = {lists = function() return {} end}
providers.native_product_vendors = {describe = function(_, selected, model)
    assert(selected == selection)
    if case == "vendor_failure" then error("fixture vendor inventory unavailable") end
    return {name = name, mode = mode, platform = platform, arch = arch, tools = model.tools,
        debug_features = model.debug_features, renderer = model.renderer, enabled = false,
        product_enabled = false, objects = {}, groups = {}, unavailable = {},
        generated_inputs = {}, full_vendor_closure_known = false}
end}
function table.join(left, right)
    local result = {}
    for _, values in ipairs({left, right}) do
        for _, value in ipairs(values) do table.insert(result, value) end
    end
    return result
end
local function load_adapter(file, directory)
    local env = setmetatable({
        import = function(module) return assert(providers[module], module) end,
        path = {join = path.join, is_absolute = path.is_absolute, relative = relative,
            normalize = function(value) return value end},
        io = {readfile = function() return "fixture protocol manifest" end},
        os = {scriptdir = function() return directory end, host = function() return platform end,
            isfile = function() return true end},
        hash = {sha256 = function(file)
            local leaf = file:match("([^/]+)$")
            if file:sub(1, #mirror + 1) ~= mirror .. "/" then
                return assert(core.input_sha256[leaf], file)
            end
            local rel = relative(file, mirror):gsub("^compression/", "")
            return assert(core.output_sha256[rel], file)
        end},
        catch = function(block) return block[1] end,
        try = function(block) local ok, err = pcall(block[1]); if not ok then block[2](err) end end,
    }, {__index = _G})
    local chunk
    if setfenv then
        chunk = assert(loadfile(file))
        setfenv(chunk, env)
    else
        chunk = assert(loadfile(file, "t", env))
    end
    chunk()
    return env
end

providers.spec = load_adapter(fixture.spec_file, workspace .. "/egp-tools/xmake/platforms")
for _, module in ipairs({"native_source_manifest", "native_product_sources", "native_product_platform", "native_product_plan"}) do
    providers[module] = load_adapter(fixture.helpers .. "/" .. module .. ".lua", engine .. "/xmake")
end
local spec = providers.spec.describe(platform, arch, engine, mirror, {workspace = workspace, input_root = engine})
local produced = providers.native_source_manifest.describe(engine, selection, spec, mirror, core)
assert(produced.status == "listed_inputs_present", tostring(produced.reason))
assert(produced.core_configuration_id == id and produced.core_produced_count == #core.outputs)
assert(#produced.missing_generated == 0 and #produced.missing_authored == 0)
receipts["sources.json"] = produced
status.core_produced_count = #core.outputs
local report, plan
local prior_import = import
function import(module, opts)
    if module == "native_product_plan" then
        return {describe = function(paths, selected, args, supplied)
            calls = calls + 1
            assert(selected == selection and supplied == core and rawequal(args.source_manifest, produced))
            assert(args.core_configuration_id == id and args.arch == arch)
            plan = providers.native_product_plan.describe(paths, selected, args, supplied)
            return plan
        end}
    end
    local provider = prior_import(module, opts)
    if module == "core.base.json" then
        provider.savefile = function(file, value)
            assert(file == output and report == nil)
            report = value
        end
    end
    return provider
end
assert(loadfile(fixture.command))()
local ok, err = pcall(callback, {plat = function() return platform end, arch = function() return arch end})
assert(calls == 1 and #reads == 4 and reads[4] == "sources.json")
if case == "vendor_failure" then
    assert(not ok and report == nil and printed == 0 and tostring(err):find("fixture vendor inventory unavailable", 1, true))
    assert(plan.status == "unsupported" and plan.stage == "vendors")
else
    assert(ok, tostring(err))
    assert(report and plan.source_manifest_matched == true and report.core_configuration_id == id
        and report.engine_commit == fixture.commit and report.profile_status == "generated")
    for _, key in ipairs(disabled) do assert(report[key] == false, key) end
    assert(#report.units == #produced.sources and #report.missing_generated == 0)
    for i, file in ipairs(produced.sources) do assert(report.units[i].relative == file, file) end
    local required_order, seen = {"modules/modules_enabled.gen.h"}, {["modules/modules_enabled.gen.h"] = true}
    for _, file in ipairs(produced.generated_sources) do
        table.insert(required_order, file)
        seen[file] = true
        if file:match("%.gen%.c$") then
            local header = file:gsub("%.c$", ".h")
            table.insert(required_order, header)
            seen[header] = true
        end
    end
    for _, file in ipairs(core.outputs) do
        if not seen[file] then
            table.insert(required_order, file)
            seen[file] = true
        end
    end
    assert(#report.required_generated == #required_order)
    for i, file in ipairs(required_order) do assert(report.required_generated[i] == file, file) end
    assert(#produced.generated_sources == #core.generated_sources + 1 + (platform == "linux" and 28 or 0))
end
"""


class NativeProductCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case="valid", platform="linux", comparison="editor", mode="debug", action="full"):
        fixture = {
            "command": COMMAND.as_posix(), "case": case, "platform": platform,
            "comparison": comparison, "mode": mode, "action": action,
            "commit": {"git_hash": "e9b1fedac219200b582ee74988403892f6bde58a", "git_timestamp": 1798313960},
        }
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        self.run_program(program)

    def run_program(self, program):
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run([self.lua, "-"], input=program, text=True, encoding="utf-8",
                                    capture_output=True, cwd=ROOT, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_valid_editor_and_template_profiles(self):
        for platform in ("linux", "windows"):
            for comparison, mode in (("editor", "debug"), ("template_debug", "debug"),
                                     ("template_release", "release")):
                with self.subTest(platform=platform, comparison=comparison):
                    self.exercise(platform=platform, comparison=comparison, mode=mode)

    def test_valid_partial_generate_profile_stays_disabled(self):
        self.exercise("partial", action="generate")

    def test_wrong_profile_action_or_host_never_dispatches(self):
        for case in ("wrong_mode", "wrong_comparison", "module_only", "plan_only", "wrong_host"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_invalid_configuration_or_receipt_never_dispatches(self):
        for case in ("malformed_id", "coherent_stale_id", "missing_core", "wrong_identity",
                     "wrong_receipt_action", "bad_counts", "bad_inventory_status", "active_selection"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_existing_report_never_dispatches(self):
        self.exercise("existing_report")

    def test_unsupported_or_inconsistent_planner_result_is_not_published(self):
        for case in ("unsupported_plan", "wrong_plan_id", "active_plan"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_same_count_stale_manifest_or_nonpositive_match_is_never_published(self):
        for platform in ("linux", "windows"):
            for case in ("stale_same_count_manifest", "unmatched_plan", "missing_match_flag"):
                with self.subTest(platform=platform, case=case):
                    self.exercise(case, platform=platform)


    def composed(self, profile, mode, extras, platform, case="composed"):
        engine = ROOT / "egp-engine"
        commit = {"git_hash": "75aea49a477d04df729870ed0fb6625861486c92", "git_timestamp": 1798314319}
        selection = platform_selection(profile, mode, extras, platform)
        with (patch.object(sys, "path", [str(engine / "xmake"), *sys.path]),
              patch.object(sys, "meta_path", sys.meta_path.copy()), patch.dict(sys.modules)):
            planner = importlib.import_module("native_core_inputs")
            jobs, _, core = planner.plan(engine, ROOT / ".egp-data/product-command-fixture",
                                          selection, commit, INVENTORY)
        self.assertEqual(len(core["outputs"]), 152 if profile == "native_editor" else 124)
        compressed_jobs = {"gdextension_interface_dump", "documentation"}
        compressed = [file for job in jobs
                      if job["name"] in compressed_jobs or job["name"].endswith("_translations")
                      for file in job["outputs"]]
        compressed = [Path(file).relative_to(ROOT / ".egp-data/product-command-fixture").as_posix()
                      for file in compressed]
        provider = {"module": "fixture", "version": "1", "library": "1"}
        digests = {file: sha256(f"fixture output: {file}".encode()).hexdigest() for file in core["outputs"]}
        core.update(configuration_id="a" * 64, generation_status="complete", produced_outputs=core["outputs"],
                    missing_outputs=[], deferred_jobs={}, output_sha256=digests, compression_provider=provider)
        compression = {**{key: core[key] for key in ("name", "mode", "platform", "commit",
                        "configuration_id", "product_enabled")}, "provider": provider,
                       "compression_status": "complete", "compression_outputs": compressed,
                       "produced_outputs": compressed, "missing_outputs": [],
                       "output_sha256": {file: digests[file] for file in compressed}}
        platform_dir = ROOT / "egp-tools/xmake/platforms"
        comparison = profile.removeprefix("native_")
        profiles = json.loads((engine / "xmake/target_profiles.json").read_text(encoding="utf-8"))
        legacy = {key: val for key, val in profiles[comparison].items() if val is not None}
        selection["service_profile"] = {key: val for key, val in selection["service_profile"].items()
                                        if val is not None}
        fixture = {
            "command": COMMAND.as_posix(), "helpers": (engine / "xmake").as_posix(),
            "spec_file": (platform_dir / "spec.lua").as_posix(),
            "protocols": json.loads((platform_dir / "wayland-protocols.json").read_text(encoding="utf-8")),
            "case": case, "platform": platform, "comparison": comparison, "mode": mode, "action": "full",
            "commit": commit, "core": core, "compression": compression, "selection": selection, "legacy": legacy,
        }
        setup, marker, _ = SPEC.read_text(encoding="utf-8").partition("assert(loadfile(fixture.command))()")
        self.assertTrue(marker, "Missing command fixture setup")
        self.run_program(f"local fixture = {lua_literal(fixture)}\n{setup}\n{COMPOSED}")

    def test_composed_producer_command_adapter_all_graphical_shapes(self):
        for profile, mode, extras in GRAPHICAL_CASES:
            for platform in ("linux", "windows"):
                with self.subTest(profile=profile, mode=mode, platform=platform):
                    self.composed(profile, mode, extras, platform)

    def test_composed_adapter_failure_publishes_no_report(self):
        self.composed(*GRAPHICAL_CASES[0], "linux", case="vendor_failure")


if __name__ == "__main__":
    unittest.main()
