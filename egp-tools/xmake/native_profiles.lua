-- Included only by the isolated profile-generation branch of the root graph.
local workspace = path.absolute(path.join(os.scriptdir(), "../.."))

option("egp_native_profile")
    set_showmenu(true)
    set_description("Explicit graphical module profile")
    set_values("native_editor", "native_template_debug", "native_template_release")
option_end()
option("egp_engine_target")
    set_showmenu(true)
    set_description("Opt into source inventory with the matching comparison profile")
    set_default("modules_only")
    set_values("modules_only", "editor", "template_debug", "template_release")
option_end()
option("egp_core_action")
    set_showmenu(true)
    set_description("Plan core inputs, generate the base subset, or request full compression and shader generation")
    set_default("plan")
    set_values("plan", "generate", "full")
option_end()
option("egp_wayland_action")
    set_showmenu(true)
    set_description("Generate and verify Wayland protocol files in the isolated Linux profile directory")
    set_default("skip")
    set_values("skip", "generate")
option_end()
option("egp_profile_output")
    set_showmenu(true)
    set_description("Fresh absolute profile output directory below workspace .egp-data")
option_end()
option("egp_python")
    set_showmenu(true)
    set_description("Absolute local Python interpreter for native module generation")
option_end()

-- Pass the authored engine identity to the isolated planner or generator.
-- Generation writes its own receipt. Never substitute a plan on failure.
local core_action = [[
import json, sys
from pathlib import Path
engine, output, inventory = map(Path, sys.argv[1:4])
sys.path.insert(0, str(engine / "xmake"))
selection = json.loads((output / "selection.json").read_text(encoding="utf-8"))
commit = dict(git_hash=sys.argv[4], git_timestamp=int(sys.argv[5]))
if sys.argv[6] in ("generate", "full"):
    from native_core_inputs import generate
    if sys.argv[6] == "full":
        receipt = generate(engine, output, selection, commit, inventory, full=True)
    else:
        receipt = generate(engine, output, selection, commit, inventory)
    if not receipt["produced_outputs"] or bool(receipt["missing_outputs"]) != bool(receipt["deferred_jobs"]):
        raise ValueError("inconsistent core generation or deferral record")
    if receipt != json.loads((output / "core-generation.json").read_text(encoding="utf-8")):
        raise ValueError("core generation receipt differs from generated result")
else:
    from native_core_inputs import plan
    _, _, receipt = plan(engine, output, selection, commit, inventory)
    print(json.dumps(receipt, sort_keys=True))
]]

target("egp-native-profiles")
    set_kind("phony")
    set_default(false)
    set_group("native/profiles")
    on_build(function (target)
        local plat, arch = target:plat(), target:arch()
        local name, mode = get_config("egp_native_profile"), get_config("mode")
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")), "Expected native Windows x64 or Linux x86_64")
        assert((mode == "debug" or mode == "release") and (name == "native_editor"
            or name == "native_template_" .. mode), "Missing or mismatched native profile and mode")

        local comparison = get_config("egp_engine_target")
        local action = get_config("egp_core_action") or "plan"
        local generate = action == "generate" or action == "full"
        assert(action == "plan" or generate, "Unknown core action")
        assert(not generate or (comparison and comparison ~= "modules_only"),
            "Core generation requires a matching --egp_engine_target")
        if comparison and comparison ~= "modules_only" then
            assert(name == "native_" .. comparison, "Mismatched comparison profile")
        end

        local wayland_action = get_config("egp_wayland_action") or "skip"
        assert(wayland_action == "skip" or wayland_action == "generate", "Unknown Wayland action")
        assert(wayland_action == "skip" or plat == "linux",
            "Wayland generation requires the native Linux profile")

        local layout = import("layout", {rootdir = path.join(workspace, "egp-tools/xmake")})
        local root = layout.generated_root(workspace)
        local output = get_config("egp_profile_output")
        assert(output and path.is_absolute(output), "Require --egp_profile_output=<fresh absolute directory>")
        output = layout.contained_path(output, root)
        assert(output ~= root and not os.isdir(output) and not os.isfile(output), "Profile output must be new")

        local json = import("core.base.json")
        local status = path.join(output, "status.json")
        local receipt = {schema = 1, name = name, mode = mode, platform = plat, arch = arch,
            enabled = false, product_enabled = false, status = "incomplete", stage = "inputs"}
        -- Record intent before any work. Module-only requests have no core action.
        if action == "plan" and comparison and comparison ~= "modules_only" then receipt.core_action = action end
        if action == "generate" then receipt.core_action = action end
        if action == "full" then receipt.core_action = action end
        os.mkdir(output)
        json.savefile(status, receipt)
        local failure
        try { function ()
            local python = get_config("egp_python")
            assert(python and path.is_absolute(python) and os.isfile(python), "Require --egp_python=<local executable>")
            local engine = path.join(workspace, "egp-engine")
            local helpers = path.join(engine, "xmake")
            for _, input in ipairs({"native_profiles.lua", "native_service_profiles.lua",
                    "native_module_graph.lua", "native_generate.py", "generators/support.py"}) do
                assert(os.isfile(path.join(helpers, input)), "Missing profile input: " .. input)
            end

            local adapter = import("native_module_graph", {rootdir = helpers})
            local selection = adapter.describe(engine, name, mode, plat)
            assert(selection.module_inputs_ready and selection.service_profile,
                selection.reason or "Incomplete native module inputs")
            assert(selection.name == name and selection.mode == mode and selection.platform == plat
                and selection.enabled == false and selection.product_enabled == false
                and selection.service_profile.enabled == false and selection.service_profile.product_enabled == false,
                "Expected a disabled graphical candidate")
            local modules = selection.modules
            assert(#modules > 0 and #selection.sources > 0, "Empty native input graph")
            receipt.module_count, receipt.source_count = #modules, #selection.sources
            receipt.stage = "generation"
            json.savefile(status, receipt)
            local files = adapter.generate(engine, selection, python, path.join(output, "selection.json"))
            local header = "modules/modules_enabled.gen.h"
            local source = "modules/register_module_types.gen.cpp"

            -- The adapter checks compiler inputs. Also verify the actual emitted calls.
            local function check(text, pattern, expected)
                local count = 0
                for value in text:gmatch(pattern) do
                    count = count + 1
                    assert(value == expected(count), "Generated module mismatch at " .. count)
                end
                assert(count == #modules, "Unexpected generated module count")
            end
            local sorted = {}
            for i, module in ipairs(modules) do sorted[i] = module end
            table.sort(sorted)
            check(files[header], "#define MODULE_([%w_]+)_ENABLED", function (i) return sorted[i] and sorted[i]:upper() end)
            check(files[source], '#include "modules/([%w_]+)/register_types.h"', function (i) return modules[i] end)
            check(files[source], "\tinitialize_([%w_]+)_module%(p_level%);", function (i) return modules[i] end)
            check(files[source], "\tuninitialize_([%w_]+)_module%(p_level%);",
                function (i) return modules[#modules - i + 1] end)

            receipt.stage = "write"
            json.savefile(status, receipt)
            os.mkdir(path.join(output, "modules"))
            for _, relative in ipairs({header, source}) do
                local file = path.join(output, relative)
                io.writefile(file, files[relative])
                assert(io.readfile(file) == files[relative], "Profile output mismatch: " .. relative)
            end

            local function describe_platform()
                local platform = import("spec", {rootdir = path.join(workspace, "egp-tools/xmake/platforms")})
                return platform.describe(plat, arch, engine, output,
                    {workspace = workspace, input_root = engine, graphics = "vulkan"})
            end

            local spec
            if wayland_action == "generate" then
                receipt.stage = "wayland_generation"
                json.savefile(status, receipt)
                assert(os.isfile(path.join(helpers, "native_wayland_inputs.lua")), "Missing native Wayland helper")
                spec = describe_platform()
                local wayland = import("native_wayland_inputs", {rootdir = helpers})
                local protocol = wayland.generate(python, output, spec)
                assert(protocol.enabled == false and protocol.product_enabled == false
                    and protocol.startup_verified == false, "Expected disabled Wayland output")
                local header_count, source_count = #protocol.headers, #protocol.sources
                assert(source_count > 0 and header_count == source_count and source_count == #spec.generated_sources,
                    "Incomplete Wayland output counts")
                receipt.wayland = {
                    status = "generated",
                    receipt = path.relative(protocol.receipt, output):gsub("\\", "/"),
                    receipt_sha256 = hash.sha256(protocol.receipt):lower(),
                    protocol_count = source_count,
                    header_count = header_count,
                    source_count = source_count
                }
                json.savefile(status, receipt)
            end

            if comparison and comparison ~= "modules_only" then
                receipt.comparison = comparison
                receipt.stage = generate and "core_generation" or "core_plan"
                json.savefile(status, receipt)
                local inventory = path.join(workspace, "egp-tools/xmake/dependencies/inventory.json")
                local core, problem
                try { function ()
                    local gitdir = path.join(engine, ".git")
                    assert(os.isfile(gitdir) or os.isdir(gitdir), "Missing authored engine checkout")
                    local revision = os.iorunv("git", {"-C", engine, "log", "-1", "--format=%H %ct", "HEAD"})
                    local commit, stamp = revision:match("^([0-9a-f]+) (%d+)%s*$")
                    assert(commit and #commit == 40, "Missing engine revision")
                    local data = os.iorunv(python, {"-B", "-c", core_action, engine, output, inventory, commit, stamp, action})
                    local candidate
                    if generate then
                        candidate = json.loadfile(path.join(output, "core-generation.json"))
                        assert(candidate.generation_status == "partial" or candidate.generation_status == "complete",
                            "Unfinished core generation")
                    else
                        candidate = json.decode(data)
                    end
                    assert(candidate.commit.git_hash == commit and candidate.commit.git_timestamp == tonumber(stamp)
                        and candidate.product_enabled == false, "Invalid core input identity")
                    core = candidate
                end, catch { function (errors) problem = errors end } }
                if generate then
                    receipt.core_status = core and core.generation_status or "failed"
                    if problem then raise("%s", tostring(problem)) end
                else
                    receipt.core_status = core and "planned" or "unavailable"
                    json.savefile(path.join(output, "core-inputs.json"), core or {
                        name = name, platform = plat, mode = mode, status = "unavailable", product_enabled = false
                    })
                end

                receipt.stage = "source_manifest"
                json.savefile(status, receipt)
                spec = spec or describe_platform()
                local bridge = import("native_source_manifest", {rootdir = helpers})
                local manifest = bridge.describe(engine, selection, spec, output, core)
                json.savefile(path.join(output, "sources.json"), manifest)
                receipt.source_manifest_status = manifest.status
                receipt.missing_authored = #manifest.missing_authored
                receipt.missing_generated = #manifest.missing_generated
                assert(manifest.enabled == false and manifest.product_enabled == false,
                    "Expected a disabled source inventory")
                if problem then
                    receipt.stage = "core_plan"
                    raise("%s", tostring(problem))
                end
                if generate then
                    assert(manifest.startup_verified == false and manifest.core_generation_status == receipt.core_status
                        and manifest.core_configuration_id == core.configuration_id
                        and manifest.core_produced_count == #core.produced_outputs
                        and manifest.core_missing_count == #core.missing_outputs,
                        manifest.reason or "Core generation verification mismatch")
                    receipt.core_configuration_id = manifest.core_configuration_id
                    receipt.core_produced_count = manifest.core_produced_count
                    receipt.core_missing_count = manifest.core_missing_count
                    receipt.startup_verified = false
                end
                assert(manifest.parity and (manifest.status == "missing_generated"
                    or manifest.status == "listed_inputs_present"), manifest.reason or manifest.status)
            end
        end, catch { function (errors) failure = errors end } }
        if failure then
            receipt.status = "failed"
            json.savefile(status, receipt)
            io.writefile(path.join(output, "failure.txt"), "Native profile failed at " .. receipt.stage .. "\n")
            raise("%s", tostring(failure))
        end
        receipt.status, receipt.stage = "generated", "complete"
        if generate and (receipt.core_status ~= "complete" or receipt.source_manifest_status ~= "listed_inputs_present") then
            receipt.status = "partial"
        end
        json.savefile(status, receipt)
        print("egp-native-profiles %s %s %s modules=%d sources=%d product_enabled=false%s%s",
            name, plat, mode, receipt.module_count, receipt.source_count,
            receipt.source_manifest_status and (" inventory=" .. receipt.source_manifest_status) or "",
            generate and (" core=" .. receipt.core_status .. " status=" .. receipt.status) or "")
    end)
target_end()
