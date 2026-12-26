-- Inspection only. The caller owns the matched adapter selection, platform
-- description and output mirror. No target, configuration or files are changed.
local helpers = os.scriptdir()
local profiles = {
    native_editor = "editor",
    native_template_debug = "template_debug",
    native_template_release = "template_release"
}

local function relative(file, root)
    return path.relative(file, root):gsub("\\", "/")
end

local function compare(report, expected, actual)
    local index = 1
    for _, file in ipairs(expected) do
        -- Keep all fixed inputs and every retained module in legacy order.
        if not file:find("^modules/mono/") then
            if file ~= actual[index] then
                report.difference = {index = index, expected = file, actual = actual[index] or "<end>"}
                return false
            end
            index = index + 1
        end
    end
    if actual[index] then
        report.difference = {index = index, expected = "<end>", actual = actual[index]}
        return false
    end
    return true
end

local function check_startup(report, spec, seen, tools, header)
    local flags = {}
    for _, flag in ipairs(spec.defines) do flags[flag] = true end
    assert(flags.VULKAN_ENABLED, "Missing Vulkan platform definition")
    if report.platform == "windows" then
        report.entry_symbol = "ShimMainCRTStartup"
        report.shim = "platform/windows/cpu_feature_validation.c"
        report.resource = tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"
        assert(flags.WINDOWS_ENABLED and not flags.LINUXBSD_ENABLED
            and seen[report.shim] and seen[report.resource]
            and seen["platform/windows/os_windows.cpp"] and seen["platform/windows/display_server_windows.cpp"]
            and seen["platform/windows/rendering_context_driver_vulkan_windows.cpp"]
            and not seen["platform/windows/console_wrapper_windows.cpp"],
            "Incomplete Windows graphical startup")
        -- Linker and per-file flags belong to the target, not this source inventory.
        report.required_entry_flag = "/ENTRY:ShimMainCRTStartup"
        report.required_shim_flag = "/arch:SSE2"
        return
    end

    report.entry_symbol = "main"
    assert(flags.LINUXBSD_ENABLED and flags.UNIX_ENABLED and not flags.WINDOWS_ENABLED
        and seen["platform/linuxbsd/os_linuxbsd.cpp"] and (flags.X11_ENABLED or flags.WAYLAND_ENABLED),
        "Missing Linux graphical startup or display selection")
    for _, backend in ipairs({"x11", "wayland"}) do
        local enabled = flags[backend:upper() .. "_ENABLED"]
        local prefix = "platform/linuxbsd/" .. backend .. "/"
        assert(seen[prefix .. "display_server_" .. backend .. ".cpp"] == enabled
            and seen[prefix .. "rendering_context_driver_vulkan_" .. backend .. ".cpp"] == enabled,
            "Mismatched Linux display and Vulkan sources: " .. backend)
    end
    if flags.WAYLAND_ENABLED then
        assert(spec.wayland_manifest and os.isfile(spec.wayland_manifest)
            and spec.wayland_generator and os.isfile(spec.wayland_generator), "Missing Wayland generator inputs")
        local protocols = import("core.base.json").loadfile(spec.wayland_manifest)
        assert(#protocols > 0 and #protocols == #spec.generated_sources, "Incomplete Wayland source set")
        for _, pair in ipairs(protocols) do
            local stem = "platform/linuxbsd/wayland/protocol/" .. pair[1] .. ".gen."
            assert(seen[stem .. "c"], "Missing Wayland protocol unit: " .. pair[1])
            header(stem .. "h", true)
        end
    else
        assert(#spec.generated_sources == 0, "Unexpected Linux protocol sources without Wayland")
    end
end

local function count_keys(values)
    local n = 0
    for _ in pairs(values) do n = n + 1 end
    return n
end

-- The editor's generated translation units still include staged headers.
-- Check both copies, but never add the staging tree to the compilation list.
local function check_compression(core, generated, files)
    local stage = path.join(generated, "compression")
    local record = path.join(stage, "compression-generation.json")
    local provider = core.compression_provider
    if #files == 0 then
        assert(provider == nil and not os.isfile(record), "Unexpected native compression receipt")
        return
    end
    assert(provider and os.isfile(record), "Missing native compression receipt or provider")
    local receipt = import("core.base.json").loadfile(record)
    assert(receipt.name == core.name and receipt.mode == core.mode and receipt.platform == core.platform
        and receipt.commit.git_hash == core.commit.git_hash and receipt.commit.git_timestamp == core.commit.git_timestamp
        and receipt.configuration_id == core.configuration_id and receipt.product_enabled == false
        and receipt.compression_status == "complete" and #receipt.missing_outputs == 0
        and #receipt.compression_outputs == #files and #receipt.produced_outputs == #files
        and count_keys(receipt.output_sha256) == #files, "Inconsistent staged compression receipt")
    local actual = receipt.provider
    -- Python's stdlib reports a version tuple, zstandard a dotted string.
    local library = provider.library
    assert(provider.module and provider.module == actual.module and provider.version
        and provider.version == actual.version and library and type(library) == type(actual.library),
        "Mismatched compression provider")
    if type(library) == "table" then
        assert(#library > 0 and #library == #actual.library, "Mismatched compression library")
        for i, part in ipairs(library) do
            assert(part == actual.library[i], "Mismatched compression library")
        end
    else
        assert(library == actual.library, "Mismatched compression library")
    end
    for i, file in ipairs(files) do
        local physical = path.join(stage, file)
        assert(receipt.compression_outputs[i] == file and receipt.produced_outputs[i] == file
            and receipt.output_sha256[file] == core.output_sha256[file] and os.isfile(physical)
            and hash.sha256(physical):lower() == core.output_sha256[file],
            "Missing, changed or unordered staged compression output: " .. file)
    end
end

local function check_subsets(report, core, generated)
    local deferred, compressed, present = {}, {}, {}
    for _, file in ipairs(core.outputs) do
        local shader = file:match("^(.*%.glsl)%.gen%.h$")
        local job = file:match("^editor/translations/([%w_]+_translations)%.gen%.%w+$")
        if file == "core/extension/gdextension_interface_dump.gen.h" then job = "gdextension_interface_dump" end
        if file == "editor/doc/doc_data_compressed.gen.h" then job = "documentation" end
        if shader then job = "shader_" .. shader end
        local written = core.output_sha256[file] ~= nil
        if job then
            local group = shader and "shader" or "compression"
            assert(present[group] == nil or present[group] == written, "Incomplete native subset: " .. group)
            present[group] = written
            if not written then
                local reason = core.deferred_jobs[job]
                assert(type(reason) == "string" and #reason > 0, "Missing deferred job: " .. job)
                deferred[job] = reason
            elseif not shader then
                table.insert(compressed, file)
            end
        else
            assert(written, "Unexpected deferred core output: " .. file)
        end
    end
    assert(count_keys(deferred) == count_keys(core.deferred_jobs), "Unexpected deferred job")
    check_compression(core, generated, compressed)
    report.core_deferred_jobs = deferred
    report.core_compression_provider = core.compression_provider
end

local function collect(report, engine, selection, spec, generated, core)
    local graph = import("graph", {rootdir = helpers})
    local legacy = graph.profile()
    if not profiles[selection.name] or profiles[selection.name] ~= legacy.name then
        report.reason = "Set egp_engine_target to the matching comparison profile"
        return
    end
    local plat = selection.platform
    if not spec or spec.arch ~= "x86_64" or spec.graphics ~= "vulkan"
        or spec.input_root ~= engine or not spec.compile_root or not generated then
        report.reason = "Missing matching desktop platform description or generated root"
        return
    end
    report.name, report.mode, report.platform = selection.name, selection.mode, plat
    report.comparison = legacy.name
    local sources = graph.native_firstparty(engine, plat, selection)
    report.firstparty = sources
    local service = selection.service_profile
    assert(service.tools == legacy.tools and service.debug_features == legacy.debug_features
        and (legacy.tools or legacy.mode == selection.mode), "Mismatched comparison features")
    local excluded = {mono = true}
    for _, name in ipairs(legacy.excluded_modules) do excluded[name] = true end
    for _, name in ipairs(selection.modules) do
        assert(not excluded[name], "Module excluded from this target: " .. name)
    end
    -- Include header-only providers in the comparison, even if no .cpp would
    -- reveal a missing registration. Do not reorder the generator's input.
    local names = {}
    for i, name in ipairs(selection.modules) do names[i] = name end
    table.sort(names)
    local retained = {}
    for _, name in ipairs(graph.modules(engine)) do
        if name ~= "mono" then table.insert(retained, name) end
    end
    if #retained ~= #names then
        report.reason = "Retained module count differs"
        return
    end
    for i, name in ipairs(retained) do
        if names[i] ~= name then
            report.reason = "Retained module mismatch: " .. name
            return
        end
    end
    report.parity = compare(report, graph.firstparty(engine, plat), sources)
    if not report.parity then
        report.reason = "Retained first-party order or membership differs"
        return
    end

    local seen, headers = {}, {}
    local function check(file, generated_input)
        local root = generated_input and generated or engine
        if not os.isfile(path.join(root, file)) then
            table.insert(generated_input and report.missing_generated or report.missing_authored, file)
        end
    end
    local function header(file, generated_input)
        if headers[file] then return end
        headers[file] = true
        table.insert(report.headers, file)
        check(file, generated_input)
    end
    local function source(file, generated_input)
        assert(not seen[file], "Repeated compilation input: " .. file)
        seen[file] = true
        table.insert(report.sources, file)
        check(file, generated_input)
        if generated_input then
            table.insert(report.generated_sources, file)
        elseif file:match("%.cpp$") then
            -- Companion headers are optional. Registration headers below are
            -- required even for providers with no corresponding translation unit.
            local companion = file:gsub("%.cpp$", ".h")
            if os.isfile(path.join(engine, companion)) then header(companion) end
        end
    end

    for _, file in ipairs(sources) do source(file, file:find("%.gen%.") ~= nil) end
    for _, file in ipairs(spec.sources) do source(relative(file, spec.compile_root), false) end
    for _, file in ipairs(spec.generated_sources) do source(relative(file, generated), true) end

    local windows = plat == "windows"
    local win_entry = "platform/windows/godot_windows.cpp"
    local linux_entry = "platform/linuxbsd/godot_linuxbsd.cpp"
    report.entry = windows and win_entry or linux_entry
    assert(seen[report.entry] and not seen[windows and linux_entry or win_entry],
        "Wrong desktop entrypoint selection")
    assert(seen["main/main.cpp"] and seen["modules/register_module_types.gen.cpp"]
        and seen["platform/register_platform_apis.gen.cpp"], "Missing startup or registration unit")
    check_startup(report, spec, seen, legacy.tools, header)

    header("main/main.h")
    header("modules/register_module_types.h")
    header("modules/modules_enabled.gen.h", true)
    header("platform/register_platform_apis.h")
    if legacy.tools then header("editor/export/register_exporters.h") end
    for _, name in ipairs(selection.modules) do
        header("modules/" .. name .. "/register_types.h")
    end
    -- The core planner owns generated headers. Its C++ units already occur
    -- in firstparty and must never be appended a second time.
    if core then
        assert(core.name == selection.name and core.mode == selection.mode and core.platform == plat
            and core.product_enabled == false and #core.modules == #selection.modules,
            "Mismatched native core plan")
        for i, name in ipairs(selection.modules) do
            assert(core.modules[i] == name, "Core module order differs")
        end
        local planned, cpp_count = {}, 0
        for _, file in ipairs(core.outputs) do
            assert(not planned[file], "Repeated core output: " .. file)
            planned[file] = true
            local owner = file:match("^modules/([^/]+)/")
            assert(not excluded[owner] and (legacy.tools or not file:match("^editor/")),
                "Excluded generated input: " .. file)
            if file:match("%.cpp$") then
                cpp_count = cpp_count + 1
                assert(core.generated_sources[cpp_count] == file and seen[file]
                    and file ~= "modules/register_module_types.gen.cpp"
                    and file ~= "core/script_encryption_key.gen.cpp",
                    "Unexpected generated compilation input: " .. file)
            elseif file:match("%.h$") then
                header(file, true)
            end
        end
        assert(cpp_count == #core.generated_sources, "Core generated source count differs")
        for _, file in ipairs({"core/version_generated.gen.h", "core/version_commit.gen.h", "main/app_icon.gen.h", "main/splash.gen.h"}) do
            assert(planned[file], "Core plan omits startup header: " .. file)
        end
        if legacy.tools then
            assert(planned["editor/doc/doc_data_class_path.gen.h"], "Missing editor documentation plan")
        end
        -- plan() and generate() share the same ordered output inventory.
        -- A generation receipt additionally identifies the exact subset written.
        if core.generation_status or core.produced_outputs or core.missing_outputs or core.output_sha256
            or core.compression_provider or core.deferred_jobs then
            assert(core.generation_status == "partial" or core.generation_status == "complete",
                "Native core generation did not finish")
            local produced, missing = core.produced_outputs, core.missing_outputs
            assert((core.generation_status == "complete") == (#missing == 0)
                and #produced + #missing == #core.outputs, "Inconsistent core generation totals")
            assert(type(core.configuration_id) == "string" and #core.configuration_id == 64,
                "Missing core configuration identity")
            local written, deferred = 0, 0
            for _, file in ipairs(core.outputs) do
                local physical = path.join(generated, file)
                if produced[written + 1] == file then
                    assert(os.isfile(physical) and hash.sha256(physical):lower() == core.output_sha256[file],
                        "Missing or changed core output: " .. file)
                    written = written + 1
                else
                    assert(missing[deferred + 1] == file and not os.isfile(physical),
                        "Unexpected core output or receipt order: " .. file)
                    deferred = deferred + 1
                end
            end
            assert(written == #produced and deferred == #missing, "Incomplete core output partition")
            assert(count_keys(core.output_sha256) == written, "Unexpected core output hashes")
            check_subsets(report, core, generated)
            report.core_generation_status = core.generation_status
            report.core_configuration_id = core.configuration_id
            report.core_produced_count, report.core_missing_count = written, deferred
        else
            report.core_generation_status = "planned"
        end
        for _, file in ipairs(report.generated_sources) do
            if file:match("%.cpp$") and file ~= "modules/register_module_types.gen.cpp"
                and file ~= "core/script_encryption_key.gen.cpp" then
                assert(planned[file], "Core plan omits source: " .. file)
            end
        end
    else
        report.reason = "Native core output plan unavailable"
    end
    table.sort(report.headers)
    if #report.missing_authored > 0 then
        report.status = "missing_authored"
    elseif not core then
        report.status = "missing_core_plan"
    elseif #report.missing_generated > 0 then
        report.status = "missing_generated"
    else
        report.status = "listed_inputs_present"
    end
end

-- spec comes from the existing platforms/spec.lua describe() call. Pass the
-- same generated root used there, separate from the authored engine checkout.
function describe(engine, selection, spec, generated, core)
    local report = {schema = 1, enabled = false, product_enabled = false,
        status = "unsupported", startup_verified = false, parity = false, sources = {}, generated_sources = {},
        headers = {}, missing_authored = {}, missing_generated = {}}
    try { function ()
        collect(report, engine, selection, spec, generated, core)
    end, catch { function (errors)
        report.status = "unsupported"
        report.reason = tostring(errors)
    end } }
    return report
end
