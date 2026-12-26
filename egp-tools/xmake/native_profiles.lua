-- Included only by the isolated profile-generation branch of the root graph.
local workspace = path.absolute(path.join(os.scriptdir(), "../.."))

option("egp_native_profile")
    set_showmenu(true)
    set_description("Explicit graphical module profile")
    set_values("native_editor", "native_template_debug", "native_template_release")
option_end()
option("egp_profile_output")
    set_showmenu(true)
    set_description("Fresh absolute profile output directory below workspace .egp-data")
option_end()
option("egp_python")
    set_showmenu(true)
    set_description("Absolute local Python interpreter for native module generation")
option_end()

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
        end, catch { function (errors) failure = errors end } }
        if failure then
            receipt.status = "failed"
            json.savefile(status, receipt)
            io.writefile(path.join(output, "failure.txt"), "Native profile failed at " .. receipt.stage .. "\n")
            raise("%s", tostring(failure))
        end
        receipt.status, receipt.stage = "generated", "complete"
        json.savefile(status, receipt)
        print("egp-native-profiles %s %s %s modules=%d sources=%d product_enabled=false",
            name, plat, mode, receipt.module_count, receipt.source_count)
    end)
target_end()
