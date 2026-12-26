-- Only inert source, selection and cached recipe records enter the adapters.
local plat, profile, mode = fixture.platform, fixture.profile, fixture.mode
local windows, tools = plat == "windows", profile == "editor"
local workspace, engine, mirror = "/fixture", "/fixture/engine", "/fixture/mirror"
local macro = "ETCPAK_COMPRESS_ENABLED"
local modules = {"etcpak", "mp3"}
local module_sources = {
    "modules/etcpak/register_types.cpp", "modules/etcpak/image_compress_etcpak.cpp", "modules/mp3/audio_stream_mp3.cpp",
}
local firstparty = {"main/main.cpp", "core/string/regex.cpp", "modules/register_module_types.gen.cpp",
    "platform/register_platform_apis.gen.cpp"}
for _, file in ipairs(module_sources) do table.insert(firstparty, file) end
if tools then
    for _, file in ipairs({"editor/export/register_exporters.gen.cpp", "platform/windows/export/export.cpp",
            "platform/linuxbsd/export/export.cpp"}) do table.insert(firstparty, file) end
end
local desktop = windows and {"platform/windows/godot_windows.cpp", "platform/windows/cpu_feature_validation.c",
    tools and "platform/windows/godot_res.rc" or "platform/windows/godot_res_template.rc"}
    or {"platform/linuxbsd/godot_linuxbsd.cpp", "platform/linuxbsd/x11/display_server_x11.cpp"}

local function copy(row)
    local result = {}
    for key, value in pairs(row) do result[key] = value end
    return result
end
local function contains(values, wanted)
    for _, value in ipairs(values) do if value == wanted then return true end end
    return false
end
local function keys(row)
    local result = {}
    for key in pairs(row) do result[#result + 1] = key end
    return result
end
local function same(a, b)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    for key, value in pairs(a) do if not same(value, b[key]) then return false end end
    for key in pairs(b) do if a[key] == nil then return false end end
    return true
end
local function join(...) return table.concat({...}, "/") end
local function append(left, right)
    local result = copy(left)
    for _, value in ipairs(right) do result[#result + 1] = value end
    return result
end
local present, desktop_paths = {}, {}
for _, file in ipairs(firstparty) do present[join(engine, file)] = true end
for i, file in ipairs(desktop) do
    present[join(engine, file)], desktop_paths[i] = true, join(mirror, file)
end
local service = {name="native_" .. profile, tools=tools, debug_features=tools or mode=="debug",
    enabled=false, product_enabled=false, mono=false, gde=false, engine_tests=false, required_vendor_groups={}}
local selection = {name=service.name, platform=plat, mode=mode, enabled=false, product_enabled=false,
    module_inputs_ready=true, modules=modules, sources=module_sources, service_profile=service}
local layout = {workspace=workspace, original=engine, source=mirror, generated=mirror}
local spec = {input_root=engine, compile_root=mirror, arch="x86_64", graphics="vulkan",
    sources=desktop_paths, generated_sources={}}
local platform = {name=selection.name, platform=plat, mode=mode, arch=windows and "x64" or "x86_64",
    renderer="forward_plus", enabled=false, product_enabled=false, source=mirror, generated=mirror, compile={defines={}}}

local recipes = {}
for _, group in ipairs({"misc", "brotli", "pcre2", "clipper2", "zlib", "zstd", "libpng", "sdl", "qoa",
        "spirv-reflect", "fsr2", "volk", "vulkan-allocator", "re-spirv", "etcpak"}) do
    recipes[group] = {name=group, files={join(mirror, "vendor", group .. ".cpp")}, defines={"VENDOR_BUILD"},
        exports={defines={"GENERAL_EXPORT"}}}
end
local raw = recipes.etcpak
raw.exports = {defines={"EXPORT_A", macro .. "=0", "EXPORT_B", macro}, includedirs={join(mirror, "thirdparty/etcpak")}}
for i = 2, 5 do raw.files[i] = join(mirror, "vendor", "etcpak" .. i .. ".cpp") end
local original_export = copy(raw.exports.defines)
local raw_options = {}

local loaded = {
    ["core.project.config"] = {get=function(key) if key == "mode" then return mode end end},
    native_module_graph = {describe=function() return selection end},
    vendor = {validate=function() return recipes end},
}
local function import(name)
    if not loaded[name] then
        local env = setmetatable({
            import=import,
            table=setmetatable({copy=copy, keys=keys, contains=contains, join=append}, {__index=table}),
            os={scriptdir=function() return join(engine, "xmake") end, isfile=function(file) return present[file] == true end},
            path={join=join, normalize=function(file) return file end,
                relative=function(file, root)
                    assert(file:sub(1, #root + 1) == root .. "/")
                    return file:sub(#root + 2)
                end,
                is_absolute=function(file) return file:sub(1, 1) == "/" end},
        }, {__index=_G})
        setfenv(assert(loadstring(assert(authored[name]), name)), env)()
        loaded[name] = env
    end
    return loaded[name]
end
local graph = import("graph")
graph.profile = function() return {name=profile, tools=tools, debug_features=service.debug_features} end
graph.graphics = function() return "vulkan" end
graph.native_firstparty = function() return firstparty end
local graph_options = graph.file_options
graph.file_options = function(file, root, selected_platform)
    if raw_options[file] then return raw_options[file] end
    local options = graph_options(file, root, selected_platform)
    if file:match("^modules/etcpak/") then
        assert(same(options.defines, {macro}), "legacy ETCpak baseline drift")
        options.defines = {"CALLER_A", macro, "CALLER_B", macro .. "=0"}
    end
    -- The real Windows shim path updates its options in place per call.
    if not file:match("cpu_feature_validation%.c$") then raw_options[file] = options end
    return options
end
local source_api, vendor_api = import("native_product_sources"), import("native_product_vendors")

local function compose(opt, enabled)
    selection.etcpak_export_templates = opt
    local sources = source_api.describe(engine, selection, spec, mirror)
    local vendors = vendor_api.describe(layout, selection, platform)
    assert(not sources.enabled and not sources.product_enabled and not sources.startup_verified)
    assert(not vendors.enabled and not vendors.product_enabled and not vendors.full_vendor_closure_known)
    assert(sources.tools == tools and vendors.tools == tools and vendors.debug_features == service.debug_features)
    local affected = 0
    for _, unit in ipairs(sources.units) do
        local file = unit.relative
        if file:match("^modules/etcpak/") then
            affected = affected + 1
            assert(not unit.generated and unit.origin == "firstparty")
            assert(same(unit.options.defines, enabled and {"CALLER_A", "CALLER_B", macro} or {"CALLER_A", "CALLER_B"}))
            assert(same(unit.options.includedirs, raw_options[file].includedirs))
            assert(same(raw_options[file].defines, {"CALLER_A", macro, "CALLER_B", macro .. "=0"}))
        elseif file:match("^modules/mp3/") then
            assert(same(unit.options.defines, {"DR_MP3_ONLY_MP3"}))
        elseif file == "core/string/regex.cpp" then
            assert(same(unit.options.defines, {"PCRE2_STATIC"}))
        elseif file == "platform/windows/cpu_feature_validation.c" then
            assert(same(unit.options.cxflags, {"/arch:SSE2"}))
        else
            assert(same(unit.options, raw_options[file]))
        end
    end
    assert(affected == 2 and #sources.units == #firstparty + #desktop)
    local group = vendors.groups.etcpak
    assert(group ~= raw and group.exports ~= raw.exports and contains(vendors.objects, "etcpak"))
    assert(#group.files == 5 and same(group.files, raw.files) and same(group.defines, raw.defines))
    assert(same(group.exports.includedirs, raw.exports.includedirs))
    assert(same(group.exports.defines, enabled and {"EXPORT_A", "EXPORT_B", macro} or {"EXPORT_A", "EXPORT_B"}))
    assert(same(raw.exports.defines, original_export))
    -- Compare both full data plans with only the intended field omitted.
    for _, unit in ipairs(sources.units) do
        if unit.relative:match("^modules/etcpak/") then unit.options.defines = nil end
    end
    group.exports.defines = nil
    return {sources=sources, vendors=vendors}
end

local baseline = compose(nil, tools)
assert(same(baseline, compose(true, true)), "opt-in changed an unrelated plan field")
assert(same(baseline, compose(false, tools)), "explicit false changed an unrelated plan field")
assert(same(baseline, compose(nil, tools)), "cached recipe leaked into a later default plan")
for _, bad in ipairs({"true", 1}) do
    selection.etcpak_export_templates = bad
    local source_ok, source_error = pcall(source_api.describe, engine, selection, spec, mirror)
    local vendor_ok, vendor_error = pcall(vendor_api.describe, layout, selection, platform)
    local diagnostic = "etcpak_export_templates must be boolean"
    assert(not source_ok and tostring(source_error):find(diagnostic, 1, true), tostring(source_error))
    assert(not vendor_ok and tostring(vendor_error):find(diagnostic, 1, true), tostring(vendor_error))
    assert(same(raw.exports.defines, original_export))
end
