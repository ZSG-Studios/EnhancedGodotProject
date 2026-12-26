-- Native module inputs only. Import explicitly from the isolated graph.
local helpers = os.scriptdir()

-- Registration edges from generate.py. Missing providers must not silently
-- disappear from the dependency list when a profile changes.
local dependencies = {
    basis_universal = {"tinyexr"},
    ktx = {"basis_universal"},
    msdfgen = {"freetype"},
    vorbis = {"ogg"},
    theora = {"ogg", "vorbis"},
    fbx = {"gltf"},
    svg = {"jpg", "webp"},
    gltf = {"csg", "gridmap"},
    text_server_adv = {"freetype", "msdfgen", "svg"}
}

-- An added profile entry needs a reviewed registration policy here too.
-- These providers have no ordering edges in the current generator.
for _, name in ipairs({
    "astcenc", "bcdec", "betsy", "bmp", "csg", "cvtt", "dds", "etcpak",
    "freetype", "glslang", "gridmap", "hdr", "interactive_music", "jolt_physics",
    "jpg", "lightmapper_rd", "meshoptimizer", "mp3", "navigation_2d", "navigation_3d",
    "noise", "objectdb_profiler", "ogg", "raycast", "texture_streaming", "tga",
    "tinyexr", "vhacd", "visual_shader", "webp", "xatlas_unwrap"
}) do
    dependencies[name] = {}
end

local function disabled(reason)
    return {enabled = false, product_enabled = false, reason = reason}
end

local function registration_order(names, reserved)
    local pending, selected, ready, ordered = {}, {}, {}, {}
    for _, name in ipairs(names) do
        if not dependencies[name] and not reserved[name] then return nil, "unreviewed native module: " .. name end
        if selected[name] then return nil, "duplicate module: " .. name end
        selected[name] = true
        table.insert(pending, name)
    end
    -- Match the generator's descending traversal and deferred retries.
    table.sort(pending)
    local stalled = 0
    while #pending > 0 do
        local name = table.remove(pending)
        local blocked = false
        for _, provider in ipairs(dependencies[name] or {}) do
            if not selected[provider] then
                return nil, name .. " requires " .. provider
            end
            if not ready[provider] then blocked = true end
        end
        if blocked then
            table.insert(pending, 1, name)
            stalled = stalled + 1
            if stalled >= #pending then return nil, "cyclic module dependencies" end
        else
            ready[name] = true
            table.insert(ordered, name)
            stalled = 0
        end
    end
    return ordered
end

local function include_source(relative, tools)
    local xr = relative:match("^modules/openxr/extensions/platform/openxr_(%w+)_extension%.cpp$")
    return (not xr or xr == "vulkan") and not relative:find("%.gen%.")
        and not relative:find("/tests/")
        and not relative:find("/%.scu/")
        and not relative:find("^modules/text_server_adv/icu_data/")
        and (tools or not relative:find("/editor/"))
end

-- enabled means this module slice is available, never that a product may start.
function describe(original, name, mode, plat)
    if not original or not os.isdir(original) then return disabled("missing engine source") end
    if not os.isfile(path.join(helpers, "native_profiles.lua")) then
        return disabled("missing native profiles")
    end
    local policy = import("native_profiles", {rootdir = helpers})
    local profile = policy.profiles()[name]
    if not profile or profile.mono or profile.gde or profile.engine_tests then
        return disabled("unsupported native profile")
    end
    if (mode ~= "debug" and mode ~= "release") or (profile.mode and mode ~= profile.mode) then
        return disabled("native profile/mode mismatch")
    end
    if #profile.modules == 0 then
        return disabled("no legacy module lane for this profile")
    end

    local services, reserved = nil, {}
    if plat ~= nil then
        if plat ~= "linux" and plat ~= "windows" then return disabled("unsupported native platform") end
        if not os.isfile(path.join(helpers, "native_service_profiles.lua")) then
            return disabled("missing native service profiles")
        end
        local records = import("native_service_profiles", {rootdir = helpers}).profiles()
        local candidate, problem = policy.service_candidate(profile, records[name])
        if not candidate then return disabled(problem) end
        services = candidate
        if #services.reserved_modules ~= 5 or not services.camera_sources[plat] then
            return disabled("incomplete graphical service inputs")
        end
        for _, provider in ipairs(services.reserved_modules) do reserved[provider] = true end
    end

    local ordered, reason = registration_order((services or profile).modules, reserved)
    if not ordered then return disabled(reason) end
    local sources = {}
    for _, module in ipairs(ordered) do
        local directory = path.join(original, "modules", module)
        for _, marker in ipairs({"register_types.h", "config.py"}) do
            if not os.isfile(path.join(directory, marker)) then
                return disabled(module .. " missing " .. marker)
            end
        end
        -- Both font providers define their registration functions in the header.
        local registered = module == "freetype" or module == "msdfgen"
        local files = {}
        if module == "camera" then
            for _, filename in ipairs(services.camera_sources[plat]) do
                local file = path.join(directory, filename)
                if not os.isfile(file) then return disabled("missing camera source: " .. filename) end
                table.insert(files, file)
            end
        else
            files = os.files(path.join(directory, "**.cpp"))
        end
        for _, file in ipairs(files) do
            local relative = path.relative(file, original):gsub("\\", "/")
            if include_source(relative, profile.tools) then
                table.insert(sources, relative)
                if relative == "modules/" .. module .. "/register_types.cpp" then
                    registered = true
                end
            end
        end
        if not registered then return disabled(module .. " missing register_types.cpp") end
    end
    table.sort(sources)
    return {
        enabled = services == nil,
        module_inputs_ready = true,
        platform = plat,
        service_profile = services,
        product_enabled = false,
        name = name,
        mode = mode,
        modules = ordered,
        sources = sources
    }
end

-- Explicit generation action for an isolated, caller-owned selection file.
-- The generated text is returned for staging. No targets or services are enabled.
function generate(original, selection, python, selection_file)
    assert(python and selection_file, "native generation requires explicit Python and manifest")
    assert(selection.platform and selection.enabled == false and selection.product_enabled == false,
        "generation requires a disabled platform candidate")
    assert(selection.module_inputs_ready and selection.service_profile, selection.reason)
    local json = import("core.base.json")
    json.savefile(selection_file, selection)
    local output = os.iorunv(python, { "-B", path.join(helpers, "native_generate.py"),
        "--source", original, "--selection", selection_file })
    local result = json.decode(output)
    assert(result.name == selection.name and result.mode == selection.mode and result.platform == selection.platform
        and result.enabled == false and result.product_enabled == false, "native generator identity mismatch")
    for _, field in ipairs({"modules", "sources"}) do
        assert(#result[field] == #selection[field], "native generator count mismatch: " .. field)
        for i, value in ipairs(selection[field]) do
            assert(result[field][i] == value, "native generator input mismatch: " .. value)
        end
    end
    assert(result.files and result.files["modules/modules_enabled.gen.h"]
        and result.files["modules/register_module_types.gen.cpp"], "missing native module output")
    return result.files
end
