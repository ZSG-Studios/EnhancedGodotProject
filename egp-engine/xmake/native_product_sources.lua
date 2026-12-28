-- Data only. The caller owns the isolated source mirror and all generation.
-- Do not register targets, run generators or add the returned files here.
local helpers = os.scriptdir()

local function same_list(actual, expected, label)
    assert(#actual == #expected, "Mismatched native " .. label .. " count")
    for i, value in ipairs(expected) do
        assert(actual[i] == value, "Mismatched native " .. label .. " at index " .. i)
    end
end

local function check_selection(engine, selection, graph)
    local config = import("core.project.config")
    local legacy = graph.profile()
    -- graph.file_options uses the comparison tools switch for Jolt's ABI.
    assert(not config.get("egp_engine_tests") and selection.name == "native_" .. legacy.name
        and selection.service_profile and selection.service_profile.tools == legacy.tools
        and selection.service_profile.debug_features == legacy.debug_features,
        "Expected matching graphical profile without isolated tests")

    -- Validate the caller's generation input against the platform adapter,
    -- including header-only modules. Never append a second discovered list.
    local adapter = import("native_module_graph", {rootdir = helpers})
    local expected = adapter.describe(engine, selection.name, selection.mode, selection.platform)
    assert(expected.module_inputs_ready and expected.service_profile and expected.product_enabled == false,
        expected.reason or "Incomplete native module selection")
    same_list(selection.modules, expected.modules, "registration order")
    same_list(selection.sources, expected.sources, "module sources")
end

local function relative(paths, file, root)
    local rel = paths.relative_inside(file, root)
    assert(rel, "Source outside compile tree: " .. file)
    return (rel:gsub("\\", "/"))
end

local function check_unit(rel, tools)
    local name = "/" .. rel
    assert(not name:find("/tests/") and not name:find("/%.scu/")
        and not rel:find("^core/egp_world/") and not rel:find("^modules/mono/")
        and not rel:find("^platform/windows/console_wrapper_windows%.cpp$"),
        "Non-product source: " .. rel)
    assert(tools or (not name:find("/editor/") and not rel:find("^platform/[^/]+/export/")),
        "Editor source in template: " .. rel)
end

-- The module stays registered for decoding in every graphical profile.
-- Keep consumer flags and the native view of the cached vendor exports in
-- lockstep. Debug features alone never opt a template into compression.
function etcpak_defines(selection, defines)
    local opt = selection.etcpak_export_templates
    assert(opt == nil or type(opt) == "boolean", "etcpak_export_templates must be boolean")
    local enabled = selection.service_profile.tools or opt == true
    local result = {}
    for _, flag in ipairs(defines or {}) do
        if flag ~= "ETCPAK_COMPRESS_ENABLED" and not flag:find("^ETCPAK_COMPRESS_ENABLED=") then
            table.insert(result, flag)
        end
    end
    if enabled then table.insert(result, "ETCPAK_COMPRESS_ENABLED") end
    return result
end

-- selection is the disabled native_module_graph candidate passed to generation.
-- spec is the raw platforms/spec.lua description, including its compile root.
function describe(engine, selection, spec, generated)
    local graph = import("graph", {rootdir = helpers})
    local paths = import("paths", {rootdir = helpers})
    local plat = graph.platform(selection.platform)
    local windows = plat == "windows"
    assert(path.is_absolute(engine) and path.is_absolute(spec.compile_root) and path.is_absolute(generated)
        and spec.input_root == engine and generated ~= engine
        and spec.arch == "x86_64" and spec.graphics == "vulkan",
        "Expected matching desktop roots and Vulkan x86_64 spec")
    check_selection(engine, selection, graph)
    local tools = selection.service_profile.tools
    local plan = {
        enabled = false, product_enabled = false, startup_verified = false,
        name = selection.name, mode = selection.mode, platform = plat, tools = tools, units = {}
    }
    local seen = {}
    local function append(rel, origin, is_generated)
        local root = is_generated and generated or spec.compile_root
        assert(paths.contained_relative(rel), "Expected a relative source: " .. rel)
        local file = path.join(root, rel)
        rel = relative(paths, file, root)
        check_unit(rel, tools)
        local key = windows and rel:lower() or rel
        assert(not seen[key], "Repeated native translation unit: " .. rel)
        seen[key] = true
        assert(is_generated == (rel:find("%.gen%.") ~= nil), "Wrong source origin: " .. rel)
        if not is_generated then
            assert(os.isfile(path.join(engine, rel)), "Missing authored source: " .. rel)
        end
        local options = graph.file_options(rel, spec.compile_root, plat)
        if rel:find("^modules/etcpak/") then
            options = table.copy(options)
            options.defines = etcpak_defines(selection, options.defines)
        end
        if rel == "platform/windows/cpu_feature_validation.c" then
            options.cxflags = {"/arch:SSE2"}
        end
        table.insert(plan.units, {relative = rel, file = file, options = options,
            generated = is_generated, origin = origin})
    end

    -- This graph already includes selected modules, platform APIs/exporters,
    -- driver families, shared generated C++ and the Windows shim/resource.
    for _, rel in ipairs(graph.native_firstparty(engine, plat, selection)) do
        append(rel, "firstparty", rel:find("%.gen%.") ~= nil)
    end
    local prefix = windows and "platform/windows/" or "platform/linuxbsd/"
    for _, file in ipairs(spec.sources) do
        local rel = relative(paths, file, spec.compile_root)
        assert(rel:sub(1, #prefix) == prefix, "Platform source mismatch: " .. rel)
        append(rel, "platform", false)
    end
    for _, file in ipairs(spec.generated_sources) do
        local rel = relative(paths, file, generated)
        assert(not windows and rel:match("^platform/linuxbsd/wayland/protocol/[^/]+%.gen%.c$"),
            "Unexpected generated platform unit: " .. rel)
        append(rel, "protocol", true)
    end
    assert(seen["main/main.cpp"] and seen["modules/register_module_types.gen.cpp"]
        and seen["platform/register_platform_apis.gen.cpp"]
        and seen[windows and "platform/windows/godot_windows.cpp" or "platform/linuxbsd/godot_linuxbsd.cpp"],
        "Incomplete native startup sources")
    if tools then
        assert(seen["editor/export/register_exporters.gen.cpp"]
            and seen["platform/windows/export/export.cpp"] and seen["platform/linuxbsd/export/export.cpp"],
            "Incomplete desktop exporters")
    end
    if windows then
        assert(seen["platform/windows/cpu_feature_validation.c"]
            and seen[tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"],
            "Missing Windows startup unit")
    else
        local wayland = seen["platform/linuxbsd/wayland/display_server_wayland.cpp"] == true
        assert((wayland or seen["platform/linuxbsd/x11/display_server_x11.cpp"])
            and wayland == (#spec.generated_sources > 0), "Inconsistent desktop display sources")
    end
    return plan
end
