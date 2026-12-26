"""Offline source-contract checks for the native first-party manifest."""

import json
from pathlib import Path
import re
import unittest

from test_native_generate import GRAPHICAL_CASES
from test_native_profiles import (
    ENGINE,
    ROOT,
    RUNTIME_MODULES,
    lua_names,
    read,
    reviewed_service_metadata,
)


TOOLS = ROOT / "egp-tools/xmake"
PLATFORMS = TOOLS / "platforms"


def cpp_paths(module, tools):
    """Inventory ordinary authored module C++ paths, independent of xmake."""
    for path in (ENGINE / "modules" / module).rglob("*.cpp"):
        rel = path.relative_to(ENGINE)
        if (not path.is_file() or ".gen." in rel.as_posix()
                or {"tests", ".scu"} & set(rel.parts)
                or (not tools and "editor" in rel.parts)
                or rel.as_posix().startswith("modules/text_server_adv/icu_data/")):
            continue
        xr = re.fullmatch(r"modules/openxr/extensions/platform/openxr_(\w+)_extension\.cpp", rel.as_posix())
        if not xr or xr[1] == "vulkan":
            yield rel.as_posix()


def ordered_sources(modules, tools, camera):
    sources = [
        rel for module in modules
        for rel in (cpp_paths(module, tools) if module != "camera"
                    else (f"modules/camera/{file}" for file in camera))
    ]
    return sorted(sources)


class NativeManifestSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = read(ENGINE / "xmake/native_source_manifest.lua")
        cls.graph = read(ENGINE / "xmake/graph.lua")
        cls.spec = read(PLATFORMS / "spec.lua")
        cls.platform_sources = {}
        for prefix, literal in re.findall(r'files\("(platform/[^"]+)", \{([^{}]+)\}\)', cls.spec):
            cls.platform_sources.setdefault(prefix, []).extend(
                f"{prefix}/{name}" for name in re.findall(r'"([^"]+)"', literal)
            )

    def test_reviewed_module_membership_and_order_match_graph_inputs(self):
        policy, reserved, camera = reviewed_service_metadata()
        runtime = lua_names(re.search(r"local names = \{([^{}]*)\}", policy)[1])
        self.assertCountEqual(runtime, [*RUNTIME_MODULES, *reserved])
        mapping = dict(re.findall(r'(native_\w+)\s*=\s*"(\w+)"', self.manifest))
        profiles = json.loads(read(ENGINE / "xmake/target_profiles.json"))
        legacy_modules = {
            path.parent.name for path in (ENGINE / "modules").glob("*/register_types.h")
            if path.with_name("config.py").is_file()
        }
        legacy_camera = re.search(r'plat == "linux" and \{([^}]+)\} or \{([^}]+)\}', self.graph)
        self.assertIsNotNone(legacy_camera)
        camera_by_platform = {
            plat: re.findall(r'"([^"]+)"', legacy_camera[index])
            for plat, index in (("linux", 1), ("windows", 2))
        }
        self.assertEqual(camera, camera_by_platform)
        for (name, mode, extras), count in zip(GRAPHICAL_CASES, (45, 45, 41, 40), strict=True):
            legacy = profiles[mapping[name]]
            authored = legacy_modules - set(legacy["excluded_modules"]) - {"mono"}
            selected = set(runtime) | extras
            with self.subTest(name=name, mode=mode):
                self.assertEqual(len(selected), count)
                self.assertEqual(selected, authored)
                self.assertTrue(legacy["tools"] or legacy["mode"] == mode)
                for platform in ("linux", "windows"):
                    expected = ordered_sources(authored, legacy["tools"], camera_by_platform[platform])
                    actual = ordered_sources(selected, name == "native_editor", camera[platform])
                    self.assertEqual(actual, expected)
                    self.assertEqual(len(actual), len(set(actual)))
                    self.assertFalse(any(path.startswith("modules/mono/") for path in actual))

        self.assertIn("table.sort(result)", self.graph)
        self.assertIn("return collect_firstparty(original, plat, candidate.tools, selection)", self.graph)
        self.assertIn("report.parity = compare(report, graph.firstparty(engine, plat), sources)", self.manifest)
        self.assertIn('if not file:find("^modules/mono/") then', self.manifest)
        self.assertIn("if file ~= actual[index] then", self.manifest)
        self.assertIn("if actual[index] then", self.manifest)

    def test_desktop_entrypoints_and_startup_inputs_match(self):
        entrypoints = dict(re.findall(r'local (win_entry|linux_entry) = "([^"]+)"', self.manifest))
        for platform, prefix, key, opposite in (
            ("windows", "platform/windows", "win_entry", "linux_entry"),
            ("linux", "platform/linuxbsd", "linux_entry", "win_entry"),
        ):
            with self.subTest(platform=platform):
                sources = self.platform_sources[prefix]
                self.assertIn(entrypoints[key], sources)
                self.assertNotIn(entrypoints[opposite], sources)
                for source in sources:
                    self.assertTrue((ENGINE / source).is_file(), source)

        for file in ("platform/windows/cpu_feature_validation.c",
                     "platform/windows/godot_res.rc", "platform/windows/godot_res_template.rc"):
            self.assertIn(f'"{file}"', self.graph)
            self.assertIn(f'"{file}"', self.manifest)
            self.assertTrue((ENGINE / file).is_file())
        self.assertNotIn("platform/windows/console_wrapper_windows.cpp", self.platform_sources["platform/windows"])
        self.assertIn('report.entry_symbol = "ShimMainCRTStartup"', self.manifest)
        self.assertIn('report.entry_symbol = "main"', self.manifest)
        self.assertIn("seen[report.entry] and not seen[windows and linux_entry or win_entry]", self.manifest)
        startup = read(ENGINE / "xmake.lua")
        for flag in ("/ENTRY:ShimMainCRTStartup", "/arch:SSE2"):
            self.assertIn(f'"{flag}"', self.manifest)
            self.assertIn(flag, startup)

    def test_linux_display_routes_and_protocol_pairs(self):
        for backend in ("x11", "wayland"):
            prefix = f"platform/linuxbsd/{backend}"
            with self.subTest(backend=backend):
                self.assertIn(f'"{backend.upper()}_ENABLED"', self.spec)
                sources = self.platform_sources[prefix]
                for name in (f"display_server_{backend}.cpp", f"rendering_context_driver_vulkan_{backend}.cpp"):
                    path = f"{prefix}/{name}"
                    self.assertIn(path, sources)
                    self.assertTrue((ENGINE / path).is_file(), path)

        self.assertIn('seen[prefix .. "display_server_" .. backend .. ".cpp"] == enabled', self.manifest)
        self.assertIn('seen[prefix .. "rendering_context_driver_vulkan_" .. backend .. ".cpp"] == enabled', self.manifest)
        protocols = json.loads(read(PLATFORMS / "wayland-protocols.json"))
        names = [name for name, _ in protocols]
        self.assertTrue(names)
        self.assertEqual(len(set(names)), len(names))
        for name, path in protocols:
            authored = ENGINE / (path[1:] if path.startswith("#") else f"platform/linuxbsd/wayland/{path}")
            self.assertTrue(authored.is_file(), name)
        self.assertIn('pair[1] .. ".gen.c"', self.spec)
        self.assertIn("#protocols == #spec.generated_sources", self.manifest)
        self.assertIn('assert(seen[stem .. "c"]', self.manifest)
        self.assertIn('header(stem .. "h", true)', self.manifest)

    def test_incomplete_status_precedence_and_disabled_contract(self):
        branches = re.findall(
            r'(?:if|elseif) (#[\w.]+ > 0|not core) then\s*report.status = "(\w+)"',
            self.manifest,
        )
        expected = [
            ("#report.missing_authored > 0", "missing_authored"),
            ("not core", "missing_core_plan"),
            ("#report.missing_generated > 0", "missing_generated"),
        ]
        self.assertEqual(branches, expected)
        fallback = re.search(r'else\s+report.status = "(listed_inputs_present)"', self.manifest)[1]
        fixtures = (
            (["main/main.cpp"], False, ["core/version_generated.gen.h"], "missing_authored"),
            ([], False, ["core/version_generated.gen.h"], "missing_core_plan"),
            ([], True, ["core/version_generated.gen.h"], "missing_generated"),
            ([], True, [], "listed_inputs_present"),
        )
        for authored, core, generated, status in fixtures:
            with self.subTest(status=status):
                conditions = {
                    "#report.missing_authored > 0": bool(authored),
                    "not core": not core,
                    "#report.missing_generated > 0": bool(generated),
                }
                self.assertEqual(next((state for guard, state in branches if conditions[guard]), fallback), status)
        self.assertRegex(self.manifest, r'local report = \{schema = 1, enabled = false, product_enabled = false,\s*'
                         r'status = "unsupported", startup_verified = false, parity = false')
        for field in ("enabled", "product_enabled", "startup_verified"):
            self.assertNotRegex(self.manifest, rf"report\.{field}\s*=(?!=)")
        self.assertIn('assert(not seen[file], "Repeated compilation input: " .. file)', self.manifest)
        self.assertIn('assert(core.modules[i] == name, "Core module order differs")', self.manifest)
        self.assertIn('assert(planned[file], "Core plan omits startup header: " .. file)', self.manifest)
        target = read(TOOLS / "native_profiles.lua")
        self.assertIn("receipt.source_manifest_status = manifest.status", target)
        self.assertIn('manifest.status == "missing_generated"', target)
        self.assertIn('manifest.status == "listed_inputs_present"', target)


def lua_receipt_regression():
    """Return a self-contained Lua program for a real, reduced generator receipt."""
    from hashlib import sha256
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    import sys
    from test_native_core_inputs import COMMIT, INVENTORY, OUTPUT, platform_selection

    selection = platform_selection(*GRAPHICAL_CASES[-1], "linux")
    with TemporaryDirectory(dir=OUTPUT.parent) as scratch, patch.object(
            sys, "path", [str(ENGINE / "xmake"), *sys.path]):
        import native_core_inputs as planner
        output = Path(scratch) / "profile"
        jobs, opts, plan = planner.plan(ENGINE, output, selection, COMMIT, INVENTORY)
        shader = next(j["name"] for j in jobs if j["name"].startswith("shader_"))
        keep = {"version", "version_hash", "version_commit", "splash", "app_icon",
                "platform_apis", "gdextension_interface_dump", shader}
        jobs = [j for j in jobs if j["name"] in keep]
        paths = [Path(p).relative_to(output).as_posix() for j in jobs for p in j["outputs"]]
        plan.update(outputs=paths, generated_sources=[p for p in paths if p.endswith(".cpp")])
        with patch.object(planner, "plan", return_value=(jobs, opts, plan)):
            receipt = planner.generate(ENGINE, output, selection, COMMIT, INVENTORY)
        assert receipt["generation_status"] == "partial"
        assert set(receipt["deferred_jobs"]) == {"gdextension_interface_dump", shader}
        # Capture filesystem observations independently before releasing the fixture.
        digests = {p: sha256((output / p).read_bytes()).hexdigest()
                   for p in paths if (output / p).is_file()}

    def lua(value):
        if isinstance(value, dict):
            return "{" + ",".join(f"[{lua(k)}]={lua(v)}" for k, v in value.items()) + "}"
        if isinstance(value, list):
            return "{" + ",".join(map(lua, value)) + "}"
        return "nil" if value is None else json.dumps(value, ensure_ascii=False)

    profiles = json.loads(read(ENGINE / "xmake/target_profiles.json"))
    # Keep the real reduced plan above. The extra subsets use deterministic
    # byte observations rather than invoking shader or compression builders.
    samples = {name: sha256(f"manifest fixture: {name}\n".encode()).hexdigest()
               for name in ("shader", "interface", "documentation", "class_path",
                            "translations_header", "translations_source")}
    # Only model the xmake boundary. The manifest and receipt logic execute as authored.
    return ("os.scriptdir = function() return '.' end\n"
            + read(ENGINE / "xmake/native_source_manifest.lua")
            + f"\nlocal core, physical = {lua(receipt)}, {lua(digests)}\n"
            + f"local profile, editor, samples = {lua(profiles['template_release'])}, {lua(profiles['editor'])}, {lua(samples)}\n"
            + r"""
local modules = {}
for i, name in ipairs(core.modules) do modules[i] = name end
table.sort(modules)
local selection = {name=core.name, mode=core.mode, platform=core.platform,
                   modules=core.modules, service_profile=profile}
local units = {"main/main.cpp", "modules/register_module_types.gen.cpp",
               "core/version_hash.gen.cpp", "platform/register_platform_apis.gen.cpp"}
local spec = {arch="x86_64", graphics="vulkan", input_root="engine", compile_root="engine",
    defines={"VULKAN_ENABLED","LINUXBSD_ENABLED","UNIX_ENABLED","X11_ENABLED"},
    sources={"platform/linuxbsd/godot_linuxbsd.cpp","platform/linuxbsd/os_linuxbsd.cpp",
             "platform/linuxbsd/x11/display_server_x11.cpp",
             "platform/linuxbsd/x11/rendering_context_driver_vulkan_x11.cpp"}, generated_sources={}}
local stage_record = "compression/compression-generation.json"
local stage_receipt
local unpack = table.unpack or unpack
function import(name)
    if name == "core.base.json" then
        return {loadfile=function(file)
            assert(file == "out/" .. stage_record, file)
            return assert(stage_receipt)
        end}
    end
    assert(name == "graph")
    return {profile=function() return profile end, modules=function() return modules end,
            firstparty=function() return units end, native_firstparty=function() return units end}
end
path = {relative=function(p) return p end, join=function(root,p) return root.."/"..p end}
os.isfile = function(p) return p:match("^engine/") or physical[p:sub(5)] ~= nil end
hash = {sha256=function(p) return physical[p:sub(5)] end}
function catch(t) return t[1] end
function try(t) local ok, err = pcall(t[1]); if not ok then t[2](err) end end
local function check(reason)
    local r = describe("engine", selection, spec, "out", core)
    assert(r.enabled == false and r.product_enabled == false and r.startup_verified == false)
    if reason then
        assert(r.status == "unsupported" and r.reason:find(reason,1,true), r.reason or r.status)
    else
        assert(r.status == "missing_generated" and r.parity, r.reason or r.status)
        assert(r.core_generation_status == "partial" and r.core_configuration_id == core.configuration_id)
        assert(r.core_produced_count == 6 and r.core_missing_count == 2)
        for _,file in ipairs(core.missing_outputs) do
            assert(table.concat(r.missing_generated, "|"):find(file,1,true))
        end
    end
end
check()
local produced, missing = core.produced_outputs, core.missing_outputs
local file = produced[1]
local original = physical[file]
physical[file] = string.rep("0",64)
check("Missing or changed core output")
physical[file] = nil
check("Missing or changed core output")
physical[file] = original
physical[missing[1]] = original
check("Unexpected core output")
physical[missing[1]] = nil
for _,list in ipairs({produced,missing}) do
    list[1],list[2] = list[2],list[1]
    check("Unexpected core output or receipt order")
    list[1],list[2] = list[2],list[1]
end
core.generation_status = "complete"
check("Inconsistent core generation totals")
core.generation_status = "failed"
check("Native core generation did not finish")
core.generation_status = "partial"
check()
local shader, interface
for _, file in ipairs(core.missing_outputs) do
    if file:match("%.glsl%.gen%.h$") then shader = file else interface = file end
end
assert(shader and interface == "core/extension/gdextension_interface_dump.gen.h")
local shader_job = "shader_" .. shader:gsub("%.gen%.h$", "")
local fixed = core.output_sha256
local doc = "editor/doc/doc_data_compressed.gen.h"
local class_path = "editor/doc/doc_data_class_path.gen.h"
local translation_job = "editor_translations"
local translation_header = "editor/translations/" .. translation_job .. ".gen.h"
local translation_source = "editor/translations/" .. translation_job .. ".gen.cpp"
local positive, negative = 2, 7

local function variant(shader_written, compression_written, library, editor_mode)
    core.output_sha256, core.produced_outputs, core.missing_outputs, core.deferred_jobs = {}, {}, {}, {}
    core.compression_provider, stage_receipt = nil, nil
    local compressed = {interface}
    if editor_mode then
        table.insert(compressed, doc)
        table.insert(compressed, translation_header)
        table.insert(compressed, translation_source)
    end
    physical = {}
    for file, digest in pairs(fixed) do physical[file] = digest end
    physical[class_path] = editor_mode and samples.class_path or nil
    physical[shader] = shader_written and samples.shader or nil
    if compression_written then
        physical[interface] = samples.interface
        if editor_mode then
            physical[doc] = samples.documentation
            physical[translation_header] = samples.translations_header
            physical[translation_source] = samples.translations_source
        end
        local provider = {module="fixture", version="1", library=library}
        core.compression_provider = provider
        local copied_library = type(library) == "table" and {unpack(library)} or library
        stage_receipt = {name=core.name, mode=core.mode, platform=core.platform, commit=core.commit,
            configuration_id=core.configuration_id, product_enabled=false, compression_status="complete",
            missing_outputs={}, compression_outputs=compressed, produced_outputs={unpack(compressed)},
            output_sha256={}, provider={module=provider.module, version=provider.version, library=copied_library}}
        physical[stage_record] = true
        for _, file in ipairs(compressed) do
            physical["compression/" .. file] = physical[file]
            stage_receipt.output_sha256[file] = physical[file]
        end
    else
        core.deferred_jobs.gdextension_interface_dump = "fixture: deferred interface"
        if editor_mode then
            core.deferred_jobs.documentation = "fixture: deferred documentation"
            core.deferred_jobs[translation_job] = "fixture: deferred translation pair"
        end
    end
    if not shader_written then core.deferred_jobs[shader_job] = "fixture: deferred shader" end
    for _, file in ipairs(core.outputs) do
        if physical[file] then
            table.insert(core.produced_outputs, file)
            core.output_sha256[file] = physical[file]
        else
            table.insert(core.missing_outputs, file)
        end
    end
    core.generation_status = #core.missing_outputs == 0 and "complete" or "partial"
end

local function accepted()
    local r = describe("engine", selection, spec, "out", core)
    assert(r.status == "missing_generated" and r.parity, r.reason or r.status)
    assert(not r.enabled and not r.product_enabled and not r.startup_verified)
    assert(r.core_generation_status == core.generation_status)
    assert(r.core_produced_count == #core.produced_outputs and r.core_missing_count == #core.missing_outputs)
    assert(r.core_deferred_jobs[shader_job] == core.deferred_jobs[shader_job])
    assert(r.core_deferred_jobs.gdextension_interface_dump == core.deferred_jobs.gdextension_interface_dump)
    assert(r.core_compression_provider == core.compression_provider)
    assert(r.core_deferred_jobs[translation_job] == core.deferred_jobs[translation_job])
    local translation_units = 0
    for _, file in ipairs(r.generated_sources) do
        assert(not file:find("compression/", 1, true))
        if file == translation_source then translation_units = translation_units + 1 end
    end
    assert(translation_units == (profile.tools and 1 or 0))
    positive = positive + 1
end

local function rejected(reason)
    check(reason)
    negative = negative + 1
end

variant(true, false)
accepted()
physical[stage_record] = true
rejected("Unexpected native compression receipt")
variant(false, true, "1.5.7")
accepted()
physical[stage_record] = nil
rejected("Missing native compression receipt or provider")
variant(true, true, {1,5,7})
accepted()
physical[interface] = samples.shader
rejected("Missing or changed core output")
variant(true, true, {1,5,7})
physical["compression/" .. interface] = samples.shader
rejected("Missing, changed or unordered staged compression output")
variant(true, true, {1,5,7})
physical["compression/" .. interface] = nil
rejected("Missing, changed or unordered staged compression output")
variant(true, true, {1,5,7})
stage_receipt.provider.library[2] = 0
rejected("Mismatched compression library")
variant(true, true, "1.5.7")
stage_receipt.configuration_id = string.rep("0",64)
rejected("Inconsistent staged compression receipt")
variant(true, true, "1.5.7")
core.output_sha256.extra = samples.shader
rejected("Unexpected core output hashes")
variant(true, true, "1.5.7")
core.output_sha256[interface] = nil
rejected("Missing or changed core output")
variant(false, false)
core.deferred_jobs[shader_job] = ""
rejected("Missing deferred job")
variant(true, true, "1.5.7")
core.deferred_jobs[shader_job] = "stale"
rejected("Unexpected deferred job")

profile = editor
core.name, core.mode = "native_editor", "debug"
selection.name, selection.mode, selection.service_profile = core.name, core.mode, profile
table.insert(core.outputs, doc)
table.insert(core.outputs, class_path)
table.insert(core.outputs, translation_header)
table.insert(core.outputs, translation_source)
table.insert(core.generated_sources, translation_source)
table.insert(units, translation_source)
variant(true, true, "1.5.7", true)
accepted()
stage_receipt.produced_outputs[1], stage_receipt.produced_outputs[2] = doc, interface
rejected("Missing, changed or unordered staged compression output")
variant(true, false, nil, true)
accepted()
-- Produce only one member of the editor's two-file compression subset.
physical[interface] = samples.interface
core.output_sha256[interface] = samples.interface
core.produced_outputs, core.missing_outputs = {}, {}
for _, file in ipairs(core.outputs) do
    local list = physical[file] and core.produced_outputs or core.missing_outputs
    table.insert(list, file)
end
rejected("Incomplete native subset: compression")
variant(true, true, "1.5.7", true)
physical[translation_source] = nil
core.output_sha256[translation_source] = nil
core.deferred_jobs[translation_job] = "fixture: split translation pair"
assert(table.remove(core.produced_outputs) == translation_source)
table.insert(core.missing_outputs, translation_source)
core.generation_status = "partial"
rejected("Incomplete native subset: compression")
print(string.format("native manifest receipt: PASS (%d positive, %d negative)", positive, negative))
""")

if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--emit-lua"]:
        print(lua_receipt_regression())
    else:
        unittest.main()
