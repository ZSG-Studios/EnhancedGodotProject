-- Pure inspection of trusted, projected compile switches, never raw command
-- lines. The caller supplies batches and the same live plan used to register.
local c23 = {sdl = true, ["jpeg-common"] = true, ["jpeg-8"] = true, ["jpeg-12"] = true, libtheora = true}
local kinds = {c = "cc", cpp = "cxx", cc = "cxx", cxx = "cxx", rc = "rc"}

local function key(file, windows)
    assert(type(file) == "string" and file ~= "", "Missing source or object identity")
    file = file:gsub("\\", "/")
    return windows and file:lower() or file
end

-- The Linux recipe appends this one preprocessed source after the C list.
-- Require the projected assembler driver and language independently of the
-- target family. C/C++ dialect and optimization switches do not apply.
local zstd_asm = "thirdparty/zstd/decompress/huf_decompress_amd64.S"

local function check_assembly(batch, flags)
    assert(batch.driver == "gcc" and batch.arch == "x86_64" and batch.language == "assembler-with-cpp",
        "Unknown Zstandard assembly driver, ABI or preprocessing mode")
    local compile = false
    for _, flag in ipairs(flags) do
        if flag == "-c" then compile = true end
        assert(flag ~= "-E" and flag ~= "-S" and flag ~= "-fsyntax-only"
            and flag ~= "-mx32" and (not flag:match("^%-m%d+$") or flag == "-m64")
            and (not flag:match("^%-x") or flag == "-xassembler-with-cpp"),
            "Conflicting Zstandard assembly driver switch")
    end
    assert(compile, "Missing assembly compile switch")
end

-- Preserve ordering when a later switch supersedes an earlier one.
local function switches(flags, windows)
    local has, defines, last = {}, {}, {}
    local function normalize(flag)
        if windows then return (flag:gsub("^/", "-")) end
        return flag
    end
    for _, raw in ipairs(flags) do
        local flag = normalize(raw)
        has[flag] = true
        local op, name = flag:match("^%-([DU])([%w_]+)")
        if op then defines[name] = op == "D" and flag:sub(3) or nil end
        if flag:match("^%-O[%w]*$") and (not windows or flag:match("^%-O[12dx]$")) then last.opt = flag
        elseif flag:match("^%-std[:=]") then last.std = flag
        elseif flag:match("^%-M[DT]d?$") then last.crt = flag
        elseif flag:match("^%-fp:") then last.fp = flag
        elseif flag:match("^%-ffp%-contract=") then last.contract = flag
        elseif flag:match("^%-fvisibility=") then last.visibility = flag
        elseif flag == "-fexceptions" or flag == "-fno-exceptions" then last.exceptions = flag
        elseif flag == "-msse4.2" or flag == "-mno-sse4.2" then last.sse = flag
        elseif flag == "-mpopcnt" or flag == "-mno-popcnt" then last.popcnt = flag
        elseif flag:match("^%-m%d+$") then last.bits = flag
        elseif flag:match("^%-f[Pp][Ii][EeCc]$") or flag:match("^%-fno%-[Pp][Ii][EeCc]$") then last.pie = flag
        elseif flag:match("^%-arch:") or flag:match("^%-d2arch") then last.isa = flag end
    end
    local function need(flag)
        assert(has[normalize(flag)], "Missing required compiler switch")
    end
    local function defined(value, enabled)
        local name = value:match("^([%w_]+)")
        if enabled == false then
            assert(not defines[name], "Unexpected profile define")
        else
            assert(defines[name] == value, "Missing or overridden compiler define")
        end
    end
    return need, defined, last
end

-- The resolved export and per-file options must agree independently. Either
-- one can supply the switch observed on an engine translation unit.
local etcpak_macro = "ETCPAK_COMPRESS_ENABLED"

local function compression_declared(settings)
    local enabled = false
    for _, value in ipairs(settings and settings.defines or {}) do
        if value:match("^([%w_]+)") == etcpak_macro then
            assert(value == etcpak_macro and not enabled, "Invalid ETCpak compression declaration")
            enabled = true
        end
    end
    return enabled
end

local function check_flags(platform, group, unit, kind, flags, exports, compression)
    local windows = platform.platform == "windows"
    local name = group and group.name
    local cpp = kind == "cxx"
    local need, defined, last = switches(flags, windows)
    need("-c")
    local forced = name == "astcenc" or name == "embree-sse2"
    local optimization = (group and group.optimize) or platform.compile.optimize
    local level = (windows or (platform.debug_features and not forced)) and "-O2" or "-O3"
    assert(optimization == ((windows or level == "-O3") and "fastest" or "faster"),
        "Unexpected recipe optimization")
    assert(last.opt == level and (not last.bits or last.bits == "-m64"), "Wrong optimization or ABI")
    local dialect = cpp and (name == "astcenc" and "++20" or "++17") or (c23[name] and "23" or "17")
    local standard = windows and ("-std:c" .. dialect) or ("-std=gnu" .. dialect)
    if windows and not cpp and c23[name] then standard = "-std:clatest" end
    assert(last.std == standard, "Wrong object language standard")
    for _, flag in ipairs({"RD_ENABLED", "FORWARD_RD_ENABLED", "VULKAN_ENABLED", "SDL_ENABLED"}) do defined(flag) end
    for _, value in ipairs(platform.compile.defines) do defined(value) end
    if unit then
        for _, value in ipairs(exports) do defined(value) end
    end
    defined("TOOLS_ENABLED", platform.tools)
    defined("NO_EDITOR_SPLASH", platform.tools)
    defined("DEBUG_ENABLED", platform.debug_features)
    defined("GD_MONO_HOT_RELOAD", false)
    defined("MODULE_MONO_ENABLED", false)
    defined("TESTS_ENABLED", false)
    if windows then
        local shim = unit and unit.relative == platform.shim
        assert(last.crt == "-MT" and last.fp == "-fp:strict"
            and last.isa == (shim and "-arch:SSE2" or "-d2archSSE42"), "Wrong Windows CRT, FP or ISA")
        defined("_HAS_EXCEPTIONS=0")
        need("-permissive-")
        if cpp then need("-Zc:__cplusplus") end
        if unit then
            defined("ENABLE_PREFER_HIGH_PERFORMANCE_GPU")
        else
            need("-utf-8")
            need("-bigobj")
            for _, value in ipairs({"WINDOWS_ENABLED", "WIN32", "_WIN64", "NOMINMAX"}) do defined(value) end
        end
        if name == "manifold" then defined("MANIFOLD_MSVC") end
        if name == "vulkan-allocator" then need("-FIwindows.h") end
    else
        assert(last.pie == "-fPIE" and last.sse == "-msse4.2" and last.contract == "-ffp-contract=off",
            "Wrong Linux PIE, ISA or FP settings")
        if cpp then assert(last.exceptions == "-fno-exceptions", "Expected disabled C++ exceptions") end
        if unit then assert(last.visibility == "-fvisibility=hidden", "Expected hidden engine symbols") end
        if group then
            assert(last.popcnt == "-mpopcnt", "Expected vendor POPCNT")
            defined("LINUXBSD_ENABLED")
            defined("UNIX_ENABLED")
            defined("_FILE_OFFSET_BITS=64")
        end
    end
    if name == "freetype" then defined("FT_CONFIG_OPTION_ERROR_STRINGS", platform.debug_features) end
    if name == "jpeg-8" or name == "jpeg-12" then defined("BITS_IN_JSAMPLE=" .. name:sub(6)) end
    if unit and unit.relative:match("^modules/mp3/") then defined("DR_MP3_ONLY_MP3") end
    if name == "etcpak" then
        -- Exports are for callers only, even in the editor.
        defined(etcpak_macro, false)
    elseif unit and key(unit.relative, windows):match("^modules/etcpak/") then
        assert(compression_declared(unit.options) == compression, "Mismatched ETCpak consumer and export")
        defined(etcpak_macro, compression)
    end
    local settings = group or unit.options
    for _, value in ipairs(settings.defines or {}) do defined(value) end
    for _, flag in ipairs(settings.cxflags or {}) do need(flag) end
    for _, flag in ipairs(settings[cpp and "cxxflags" or "cflags"] or {}) do need(flag) end
end

function check(plan, records)
    local platform, vendors = plan.platform_plan, plan.vendors
    local windows = platform.platform == "windows"
    local id = plan.core_configuration_id
    assert(plan.status == "described" and plan.source_manifest_matched == true and plan.enabled == false
        and plan.product_enabled == false and plan.startup_verified == false and plan.core_status == "complete"
        and plan.stage == "inventory" and #plan.required_generated > 0 and #plan.missing_generated == 0
        and type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"),
        "Expected a matched complete native object inventory")
    assert((windows and platform.arch == "x64") or (platform.platform == "linux" and platform.arch == "x86_64"),
        "Unsupported native object ABI")
    assert(#vendors.objects > 0 and #records == #vendors.objects + 1, "Wrong native object target count")
    assert(platform.enabled == false and platform.product_enabled == false and platform.startup_verified == false
        and vendors.enabled == false and vendors.product_enabled == false and vendors.graphics == "vulkan"
        and platform.renderer == "forward_plus" and (platform.mode == "debug" or platform.mode == "release")
        and platform.tools == (platform.name == "native_editor")
        and (platform.tools or platform.name == "native_template_" .. platform.mode)
        and platform.debug_features == (platform.tools or platform.mode == "debug"), "Invalid native profile")
    for _, field in ipairs({"platform", "arch", "name", "mode", "renderer", "tools", "debug_features"}) do
        assert(platform[field] == vendors[field], "Mismatched vendor profile")
    end
    local etcpak = vendors.groups.etcpak
    local compression
    if etcpak then
        compression = compression_declared(etcpak.exports)
        assert(not platform.tools or compression, "Missing editor ETCpak compression export")
        assert(not compression_declared(etcpak), "Unexpected ETCpak implementation define")
    end
    local exports = {}
    for _, group in pairs(vendors.groups) do
        for _, value in ipairs(group.exports and group.exports.defines or {}) do
            table.insert(exports, value)
        end
    end
    local result = {targets = #records, compiled = 0, resources = 0, product_enabled = false,
        startup_verified = false, link_verified = false, core_configuration_id = id}
    local owners, objects, groups = {}, {}, {}
    local function inspect(record, name, group)
        assert(record.name == name and record.kind == "object" and record.platform == platform.platform
            and record.arch == platform.arch and record.mode == platform.mode and record.core_configuration_id == id
            and record.family == (windows and "msvc" or "gcc"), "Wrong native object owner, configuration or driver")
        local expected, remaining = {}, 0
        local assembly
        if not windows and group and group.name == "zstd" then
            assembly = key(group.files[#group.files], false)
            assert(assembly == zstd_asm or assembly:sub(-#zstd_asm - 1) == "/" .. zstd_asm,
                "Missing final Linux Zstandard assembly source")
        end
        for _, item in ipairs(group and group.files or platform.units) do
            local file = key(group and item or item.file, windows)
            local previous = owners[file]
            local owner = group and group.name or "engine"
            if previous then
                assert((previous == "jpeg-8" and owner == "jpeg-12") or (previous == "jpeg-12" and owner == "jpeg-8"),
                    "Duplicate native source owner")
                owner = "paired-jpeg"
            end
            owners[file], expected[file] = owner, item
            remaining = remaining + 1
        end
        assert(remaining > 0, "Empty native object group")
        for _, batch in ipairs(record.batches) do
            local count = #batch.sourcefiles
            assert(count > 0 and #batch.objectfiles == count and #batch.flags == count, "Unaligned source batch")
            for i, source in ipairs(batch.sourcefiles) do
                local file = key(source, windows)
                local item = expected[file]
                local kind = file == assembly and "as" or kinds[file:match("%.([%w]+)$")]
                assert(item and kind and kind == batch.sourcekind, "Extra, repeated or misclassified native source")
                local object = key(batch.objectfiles[i], windows)
                assert(not objects[object], "Repeated native object output")
                objects[object], expected[file] = true, nil
                remaining = remaining - 1
                if kind == "rc" then
                    assert(windows and not group and item.relative == platform.resource and #batch.flags[i] == 0,
                        "Unexpected resource batch")
                    result.resources = result.resources + 1
                else
                    if kind == "as" then
                        check_assembly(batch, batch.flags[i])
                    else
                        check_flags(platform, group, not group and item, kind, batch.flags[i], exports, compression)
                    end
                    result.compiled = result.compiled + 1
                end
            end
        end
        assert(remaining == 0, "Missing native object sources")
    end
    for i, name in ipairs(vendors.objects) do
        local group = vendors.groups[name]
        assert(group and group.name == name and not groups[name] and not group.headeronly, "Invalid vendor recipe")
        groups[name] = true
        inspect(records[i], "egp-native-vendor-" .. name, group)
    end
    for name, group in pairs(vendors.groups) do
        assert(groups[name] or (group.headeronly and #group.files == 0), "Missing vendor object target")
    end
    inspect(records[#records], "egp-native-product-objects")
    assert(result.resources == (windows and 1 or 0), "Wrong resource count")
    return result
end
