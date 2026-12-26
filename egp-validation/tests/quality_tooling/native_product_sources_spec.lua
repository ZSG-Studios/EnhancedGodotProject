-- Run with xmake lua <this-file> <workspace>. Source-only, no generated files.
local function normalized(file, root)
    return (path.relative(file, root):gsub("\\", "/"))
end

local function same_list(actual, expected)
    actual, expected = actual or {}, expected or {}
    assert(#actual == #expected, "Unexpected compile option count")
    for i, value in ipairs(expected) do
        assert(actual[i] == value, "Unexpected compile option: " .. tostring(actual[i]))
    end
end

local function same_options(actual, expected)
    for field, values in pairs(expected) do
        if type(values) == "table" then
            same_list(actual[field], values)
        else
            assert(actual[field] == values, "Unexpected compile option: " .. field)
        end
    end
    for field in pairs(actual) do assert(expected[field], "Unexpected compile option field: " .. field) end
end

local function check_plan(plan, selection, graph, engine, spec, generated)
    local plat = selection.platform
    assert(plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false)
    assert(plan.name == selection.name and plan.mode == selection.mode and plan.platform == plat)
    assert(plan.tools == selection.service_profile.tools)

    -- The comparison graph and adapter descriptors supply independent base
    -- and module inventories; do not use native_firstparty as the oracle.
    local selected, expected, seen_modules = {}, {}, {}
    for _, rel in ipairs(selection.sources) do selected[rel] = true end
    for _, rel in ipairs(graph.firstparty(engine, plat)) do
        if rel:sub(1, 13) ~= "modules/mono/" then
            if rel:match("^modules/[^/]+/.+%.cpp$") then
                assert(selected[rel], "Unexpected comparison module unit: " .. rel)
                seen_modules[rel] = true
            end
            table.insert(expected, {rel, "firstparty", rel:find("%.gen%.") ~= nil})
        end
    end
    for rel in pairs(selected) do assert(seen_modules[rel], "Missing comparison module unit: " .. rel) end
    for _, file in ipairs(spec.sources) do
        table.insert(expected, {normalized(file, spec.compile_root), "platform", false})
    end
    for _, file in ipairs(spec.generated_sources) do
        table.insert(expected, {normalized(file, generated), "protocol", true})
    end

    assert(#plan.units == #expected, "Wrong product unit count")
    local units = {}
    for i, wanted in ipairs(expected) do
        local unit = plan.units[i]
        local rel, origin, is_generated = wanted[1], wanted[2], wanted[3]
        assert(unit.relative == rel and unit.origin == origin and unit.generated == is_generated,
               "Wrong unit identity at " .. i .. ": " .. rel)
        assert(unit.file == path.join(is_generated and generated or spec.compile_root, rel),
               "Wrong root for " .. rel)
        local key = plat == "windows" and rel:lower() or rel
        assert(not units[key], "Duplicate unit " .. rel)
        units[key] = unit
        local options = graph.file_options(rel, spec.compile_root, plat)
        if rel == "platform/windows/cpu_feature_validation.c" then options.cxflags = {"/arch:SSE2"} end
        if rel:match("^modules/etcpak/") and selection.name ~= "native_editor"
            and selection.etcpak_export_templates ~= true then
            local defines = {}
            for _, flag in ipairs(options.defines) do
                if flag ~= "ETCPAK_COMPRESS_ENABLED" then table.insert(defines, flag) end
            end
            options.defines = defines
        end
        same_options(unit.options, options)
        assert(not rel:match("^core/egp_world/") and not ("/" .. rel):find("/tests/", 1, true))
        if not plan.tools then
            assert(not ("/" .. rel):find("/editor/", 1, true) and not rel:match("^platform/[^/]+/export/"))
        end
    end

    assert(units["main/main.cpp"].origin == "firstparty")
    assert(units["modules/etcpak/register_types.cpp"].origin == "firstparty")
    assert(units["modules/etcpak/image_decompress_etcpak.cpp"].origin == "firstparty")
    assert(units["modules/register_module_types.gen.cpp"].generated)
    assert(table.contains(units["core/string/regex.cpp"].options.defines, "PCRE2_STATIC"))
    local jolt = units["modules/jolt_physics/register_types.cpp"].options.defines
    assert((table.contains(jolt, "JPH_DEBUG_RENDERER") == true) == plan.tools)
    assert((units["editor/export/register_exporters.gen.cpp"] ~= nil) == plan.tools)
    if plat == "windows" then
        assert(units["platform/windows/godot_windows.cpp"].origin == "platform")
        same_list(units["platform/windows/cpu_feature_validation.c"].options.cxflags, {"/arch:SSE2"})
        assert(units[plan.tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"])
    else
        assert(units["platform/linuxbsd/godot_linuxbsd.cpp"].origin == "platform")
    end
end

function main(workspace)
    workspace = path.absolute(workspace)
    local engine = path.join(workspace, "egp-engine")
    local helpers = path.join(engine, "xmake")
    local graph = import("graph", {rootdir = helpers})
    local adapter = import("native_module_graph", {rootdir = helpers})
    local source_plan = import("native_product_sources", {rootdir = helpers})
    local platform = import("spec", {rootdir = path.join(workspace, "egp-tools/xmake/platforms")})
    local config = import("core.project.config")
    local old_target, old_tests = config.get("egp_engine_target"), config.get("egp_engine_tests")
    local old_graphics = config.get("egp_graphics")
    local compile_root = path.join(workspace, ".egp-data/native-product-source-probe/authored")
    local generated = path.join(workspace, ".egp-data/native-product-source-probe/generated")
    local count, overrides, duplicates = 0, 0, 0
    local failure
    try {function()
        config.set("egp_engine_tests", false)
        config.set("egp_graphics", "vulkan")
        for _, profile in ipairs({
            {"editor", "debug"}, {"editor", "release"},
            {"template_debug", "debug"}, {"template_release", "release"},
        }) do
            config.set("egp_engine_target", profile[1])
            for _, plat in ipairs({"windows", "linux"}) do
                local selection = adapter.describe(engine, "native_" .. profile[1], profile[2], plat)
                assert(selection.module_inputs_ready and selection.enabled == false and selection.product_enabled == false)
                for _, wayland in ipairs(plat == "linux" and {false, true} or {false}) do
                    local spec = platform.describe(plat, "x86_64", compile_root, generated,
                        {workspace = workspace, input_root = engine, graphics = "vulkan", wayland = wayland})
                    check_plan(source_plan.describe(engine, selection, spec, generated), selection, graph, engine, spec, generated)
                    count = count + 1
                    if profile[1] ~= "editor" then
                        local opted_in = table.copy(selection)
                        opted_in.etcpak_export_templates = true
                        check_plan(source_plan.describe(engine, opted_in, spec, generated),
                                   opted_in, graph, engine, spec, generated)
                        overrides = overrides + 1
                    end
                    if wayland then
                        assert(#spec.generated_sources > 0)
                        local first = spec.generated_sources[1]
                        table.insert(spec.generated_sources, first)
                        local failure_message
                        try {function()
                            source_plan.describe(engine, selection, spec, generated)
                        end, catch {function(errors) failure_message = tostring(errors) end}}
                        assert(failure_message and failure_message:find("Repeated native translation unit", 1, true),
                               "Duplicate generated Wayland unit was not rejected by the source plan")
                        duplicates = duplicates + 1
                    end
                end
            end
        end
    end, catch {function(errors) failure = errors end}}
    config.set("egp_engine_target", old_target)
    config.set("egp_engine_tests", old_tests)
    config.set("egp_graphics", old_graphics)
    if failure then raise("%s", tostring(failure)) end
    assert(count == 12 and overrides == 6 and duplicates == 4)
    print("native product source plan: 12 defaults, 6 template ETCpak opt-ins and 4 duplicate controls passed")
end
