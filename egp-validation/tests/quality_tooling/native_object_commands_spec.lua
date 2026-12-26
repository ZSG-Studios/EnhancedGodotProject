-- The file identities and switches are synthetic and never passed to a compiler.
assert(loadfile(fixture.helper))()

local windows = fixture.platform == "windows"
local arch = windows and "x64" or "x86_64"
local family = windows and "msvc" or "gcc"
local id = string.rep("a", 64)
local main = "main/main.cpp"
local mp3 = "modules/mp3/audio_stream_mp3.cpp"
local shim = "platform/windows/cpu_feature_validation.c"
local resource = "platform/windows/godot_res.rc"
local sdl = "thirdparty/sdl/fixture.c"
local zlib = "thirdparty/zlib/fixture.c"
local per_file = "-fno-strict-aliasing"

local function unit(file, options)
    return {file = "/fixture/" .. file, relative = file, options = options or {}}
end

local units = {unit(main), unit(mp3, windows and {} or {cxflags = {per_file}})}
if windows then
    units[3], units[4] = unit(shim), unit(resource)
end

local plan = {
    status = "described", source_manifest_matched = true,
    enabled = false, product_enabled = false, startup_verified = false,
    core_status = "complete", stage = "inventory", core_configuration_id = id,
    required_generated = {"fixture.gen.cpp"}, missing_generated = {},
    platform_plan = {
        platform = fixture.platform, arch = arch, mode = "release",
        name = "native_template_release", renderer = "forward_plus",
        enabled = false, product_enabled = false, startup_verified = false,
        tools = false, debug_features = false, shim = shim, resource = resource, units = units,
        compile = {optimize = "fastest", defines = {"TEMPLATE_FIXTURE"}},
    },
    vendors = {
        platform = fixture.platform, arch = arch, mode = "release",
        name = "native_template_release", renderer = "forward_plus", graphics = "vulkan",
        enabled = false, product_enabled = false, tools = false, debug_features = false,
        objects = {"sdl", "zlib"},
        groups = {
            sdl = {name = "sdl", files = {"/fixture/" .. sdl}},
            zlib = {name = "zlib", files = {"/fixture/" .. zlib}, exports = {defines = {"FIXTURE_VENDOR_API"}}},
        },
    },
}

local function flags(role)
    local result
    if windows then
        result = {
            "/c", "/O2", "/MT", "/fp:strict", "/permissive-", "/D_HAS_EXCEPTIONS=0",
            "/DRD_ENABLED", "/DFORWARD_RD_ENABLED", "/DVULKAN_ENABLED", "/DSDL_ENABLED",
            "/DTEMPLATE_FIXTURE",
        }
    else
        result = {
            "-c", "-O3", "-m64", "-fPIE", "-msse4.2", "-ffp-contract=off",
            "-DRD_ENABLED", "-DFORWARD_RD_ENABLED", "-DVULKAN_ENABLED", "-DSDL_ENABLED", "-DTEMPLATE_FIXTURE",
        }
    end
    local function add(...)
        for _, flag in ipairs({...}) do result[#result + 1] = flag end
    end
    if role == "main" or role == "mp3" or role == "shim" then
        add(windows and "/DFIXTURE_VENDOR_API" or "-DFIXTURE_VENDOR_API")
    end
    if role == "main" or role == "mp3" then
        if windows then
            add("/std:c++17", "/d2archSSE42", "/Zc:__cplusplus", "/DENABLE_PREFER_HIGH_PERFORMANCE_GPU")
        else
            add("-std=gnu++17", "-fno-exceptions", "-fvisibility=hidden")
        end
        if role == "mp3" then
            add(windows and "/DDR_MP3_ONLY_MP3" or "-DDR_MP3_ONLY_MP3")
            if not windows then add(per_file) end
        end
    elseif role == "shim" then
        add("/std:c17", "/arch:SSE2", "/DENABLE_PREFER_HIGH_PERFORMANCE_GPU")
    elseif windows then
        add(role == "sdl" and "/std:clatest" or "/std:c17", "/d2archSSE42",
            "/utf-8", "/bigobj", "/DWINDOWS_ENABLED", "/DWIN32", "/D_WIN64", "/DNOMINMAX")
    else
        add(role == "sdl" and "-std=gnu23" or "-std=gnu17", "-mpopcnt",
            "-DLINUXBSD_ENABLED", "-DUNIX_ENABLED", "-D_FILE_OFFSET_BITS=64")
    end
    return result
end

local function batch(kind, paths, switches)
    local sources, objects = {}, {}
    for i, file in ipairs(paths) do
        sources[i], objects[i] = "/fixture/" .. file, "/objects/" .. file .. ".obj"
    end
    return {sourcekind = kind, sourcefiles = sources, objectfiles = objects, flags = switches}
end

local function record(name, batches)
    return {
        name = name, kind = "object", platform = fixture.platform, arch = arch, mode = "release",
        core_configuration_id = id, family = family, batches = batches,
    }
end

local engine = batch("cxx", {main, mp3}, {flags("main"), flags("mp3")})
local product = {engine}
if windows then
    product[2] = batch("cc", {shim}, {flags("shim")})
    product[3] = batch("rc", {resource}, {{}})
end
local records = {
    record("egp-native-vendor-sdl", {batch("cc", {sdl}, {flags("sdl")})}),
    record("egp-native-vendor-zlib", {batch("cc", {zlib}, {flags("zlib")})}),
    record("egp-native-product-objects", product),
}

local function remove_flag(row, flag)
    for i, value in ipairs(row) do
        if value == flag then
            table.remove(row, i)
            return
        end
    end
    error("fixture is missing its authored switch")
end

local mutate = {
    complete = function() end,
    reordered_units = function()
        -- Batch order can differ from the plan as long as each triple stays aligned.
        for _, rows in ipairs({engine.sourcefiles, engine.objectfiles, engine.flags}) do
            rows[1], rows[2] = rows[2], rows[1]
        end
    end,
    reordered_targets = function()
        records[1], records[2] = records[2], records[1]
        return "Wrong native object owner, configuration or driver"
    end,
    partial_plan = function()
        plan.missing_generated[1] = "fixture.gen.cpp"
        return "Expected a matched complete native object inventory"
    end,
    missing_unit = function()
        engine.sourcefiles[2], engine.objectfiles[2], engine.flags[2] = nil, nil, nil
        return "Missing native object sources"
    end,
    short_batch = function()
        engine.flags[2] = nil
        return "Unaligned source batch"
    end,
    repeated_unit = function()
        engine.sourcefiles[2] = engine.sourcefiles[1]
        return "Extra, repeated or misclassified native source"
    end,
    repeated_object = function()
        engine.objectfiles[1] = records[1].batches[1].objectfiles[1]
        return "Repeated native object output"
    end,
    wrong_plan_abi = function()
        plan.platform_plan.arch = "x64"
        return "Unsupported native object ABI"
    end,
    wrong_record_abi = function()
        records[2].arch = "x86_64"
        return "Wrong native object owner, configuration or driver"
    end,
    wrong_driver = function()
        records[3].family = "msvc"
        return "Wrong native object owner, configuration or driver"
    end,
    wrong_crt_override = function()
        table.insert(engine.flags[2], "/MD")
        return "Wrong Windows CRT, FP or ISA"
    end,
    wrong_linux_bits_override = function()
        table.insert(engine.flags[2], "-m32")
        return "Wrong optimization or ABI"
    end,
    mp3_flag_elsewhere = function()
        remove_flag(engine.flags[2], "-DDR_MP3_ONLY_MP3")
        table.insert(engine.flags[1], "-DDR_MP3_ONLY_MP3")
        return "Missing or overridden compiler define"
    end,
    mp3_define_overridden = function()
        table.insert(engine.flags[2], "-UDR_MP3_ONLY_MP3")
        return "Missing or overridden compiler define"
    end,
    required_file_option_missing = function()
        remove_flag(engine.flags[2], per_file)
        return "Missing required compiler switch"
    end,
    wrong_shim_isa = function()
        table.insert(product[2].flags[1], "/d2archSSE42")
        return "Wrong Windows CRT, FP or ISA"
    end,
    missing_vendor_group = function()
        plan.vendors.groups.zlib = nil
        return "Invalid vendor recipe"
    end,
    missing_vendor_target = function()
        table.remove(records, 2)
        return "Wrong native object target count"
    end,
}

local diagnostic = assert(mutate[fixture.case], "unknown fixture case")()
local ok, result = pcall(check, plan, records)
if diagnostic then
    assert(not ok, fixture.case .. " unexpectedly accepted")
    assert(tostring(result):find(diagnostic, 1, true), fixture.case .. ": " .. tostring(result))
else
    assert(ok, tostring(result))
    assert(result.targets == 3 and result.compiled == (windows and 5 or 4))
    assert(result.resources == (windows and 1 or 0) and result.core_configuration_id == id)
    assert(result.product_enabled == false and result.startup_verified == false and result.link_verified == false)
end
