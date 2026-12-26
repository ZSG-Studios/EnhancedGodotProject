-- Reviewed Godot bundled extracts use native xmake compilation, not upstream
-- configure scripts (many upstream build descriptions are intentionally absent).
-- This module never reads or invokes SCons/SCsub. source_root may be a mirror.
local dependency_module_root = os.scriptdir()
function source_groups(source_root, plat, arch, mode, opt)
    import("core.base.json")
    opt = opt or {}
    if arch == "x64" then arch = "x86_64" end
    assert(arch == "x86_64", "engine vendor metadata currently qualifies x86_64 only; ARM64 remains TODO")
    assert(plat == "linux" or plat == "windows", "engine vendor metadata currently supports Linux/Windows only")
    local recipe_root = opt.recipe_root or (opt.workspace and path.join(opt.workspace,"egp-tools/xmake/dependencies")) or dependency_module_root
    local data = json.loadfile(path.join(recipe_root, "engine-lists.json"))
    local result = {}
    local function add(name, list, base, inc, defs, exports)
        local group = {name = name, files = {}, includedirs = {}, defines = defs or {},
            cxflags = {}, cflags = {}, cxxflags = {}, exports = exports or {}}
        for _, file in ipairs(list) do table.insert(group.files, path.join(source_root, base, file)) end
        for _, dir in ipairs(inc or {}) do table.insert(group.includedirs, path.join(source_root, dir)) end
        group.exports.includedirs = group.exports.includedirs or group.includedirs
        group.exports.defines = group.exports.defines or {}
        table.insert(result, group)
        return group
    end
    local function files(name) return table.copy(data.groups[name].files) end
    local function tp(name) return "thirdparty/" .. name end
    add("misc", files("misc"), tp("misc"))
    local brotli = add("brotli", files("brotli"), tp("brotli"), {tp("brotli/include")})
    brotli.includedirs = table.join(brotli.includedirs, {path.join(source_root, tp("brotli"))})
    add("pcre2", files("pcre2"), tp("pcre2/src"), {tp("pcre2/src")},
        {"PCRE2_STATIC", "HAVE_CONFIG_H", "SUPPORT_UNICODE", "SUPPORT_JIT", "PCRE2_CODE_UNIT_WIDTH=32"})
    add("clipper2", files("clipper2"), tp("clipper2"), {tp("clipper2/include")}, {"CLIPPER2_ENABLED"},
        {defines = {"CLIPPER2_ENABLED"}})
    add("zlib", files("zlib"), tp("zlib"), {tp("zlib")})
    add("minizip", files("minizip"), tp("minizip"), {tp("zlib")})
    local zstd = files("zstd")
    if plat ~= "windows" then table.insert(zstd, "decompress/huf_decompress_amd64.S") end
    add("zstd", zstd, tp("zstd"), {tp("zstd"),tp("zstd/common")}, {"ZSTD_STATIC_LINKING_ONLY"},
        {defines = {"ZSTD_STATIC_LINKING_ONLY"}})
    local glslang = files("glslang")
    table.insert(glslang, "glslang/OSDependent/" .. (plat == "windows" and "Windows" or "Unix") .. "/ossource.cpp")
    add("glslang", glslang, tp("glslang"),
        {tp("glslang"), "thirdparty", tp("spirv-headers/include/spirv/unified1")}, {"ENABLE_OPT=0"})
    local freetype = files("freetype")
    table.insert(freetype, "src/sfnt/sfnt.c")
    local ftdefs = {"FT2_BUILD_LIBRARY", "FT_CONFIG_OPTION_USE_PNG", "FT_CONFIG_OPTION_SYSTEM_ZLIB",
        "FT_CONFIG_OPTION_USE_HARFBUZZ", "FT_CONFIG_OPTION_USE_BROTLI"}
    -- Upstream modules/freetype/SCsub: with debug features (editor, template_debug), whatever the build mode.
    if opt.debug_features then table.insert(ftdefs,"FT_CONFIG_OPTION_ERROR_STRINGS") end
    add("freetype", freetype, tp("freetype"), {tp("freetype/include"), tp("libpng"), tp("zlib"),
        tp("harfbuzz/src"),tp("brotli/include")}, ftdefs)
    local suffix = {"U_STATIC_IMPLEMENTATION", "U_HAVE_LIB_SUFFIX=1", "U_LIB_SUFFIX_C_NAME=_godot"}
    local hb = files("harfbuzz")
    table.insert(hb,"src/hb-ft.cc")
    local hbdefs = table.join(suffix, {"HAVE_ICU", "HAVE_ZLIB", "HAVE_PNG", "HAVE_ICU_BUILTIN", "HAVE_FREETYPE"})
    if plat == "linux" then table.insert(hbdefs,"HAVE_PTHREAD") end
    if opt.graphite ~= false then
        table.insert(hb,"src/hb-graphite2.cc")
        table.join2(hbdefs,{"HAVE_GRAPHITE2", "GRAPHITE2_STATIC"})
        local graphite = files("graphite")
        table.insert(graphite,plat == "windows" and "src/call_machine.cpp" or "src/direct_machine.cpp")
        add("graphite", graphite, tp("graphite"),{tp("graphite/src"),tp("graphite/include")},
            {"GRAPHITE2_STATIC", "GRAPHITE2_NFILEFACE", "GRAPHITE2_NTRACING"})
    end
    add("harfbuzz", hb, tp("harfbuzz"), {tp("harfbuzz/src"),tp("icu4c/common"),tp("icu4c/i18n"),
        tp("freetype/include"),tp("graphite/include"),tp("zlib"),tp("libpng")}, hbdefs,
        {defines = {"HAVE_ICU_BUILTIN"}})
    add("icu4c", files("icu4c"), tp("icu4c"), {tp("icu4c/common"),tp("icu4c/i18n")},
        table.join(suffix, {"U_COMMON_IMPLEMENTATION", "UCONFIG_NO_COLLATION", "UCONFIG_NO_CONVERSION",
            "UCONFIG_NO_FORMATTING", "UCONFIG_NO_SERVICE", "UCONFIG_NO_IDNA", "UCONFIG_NO_FILE_IO",
            "UCONFIG_NO_TRANSLITERATION", "UCONFIG_NO_REGULAR_EXPRESSIONS", "PKGDATA_MODE=static", "U_ENABLE_DYLOAD=0"}),
        {defines = table.join(suffix, {"ICU_STATIC_DATA"}),
         generated_headers = {{input = path.join(source_root,"thirdparty/icu4c/icudt_godot.dat"),
            output = "icudata.gen.h", owner = "egp-engine-generated"}}})
    -- JPEG duplicate sources intentionally become separate object/static targets.
    add("jpeg-common", files("jpeg-common"), tp("libjpeg-turbo/src"),{tp("libjpeg-turbo/src")})
    for _, bits in ipairs({8,12}) do
        add("jpeg-"..bits, files("jpeg-bits"), tp("libjpeg-turbo/src"),{tp("libjpeg-turbo/src")},
            {"BITS_IN_JSAMPLE="..bits})
    end
    local png = files("libpng")
    table.join2(png,{"intel/intel_init.c","intel/filter_sse2_intrinsics.c"})
    add("libpng", png, tp("libpng"),{tp("libpng"),tp("zlib")},{"PNG_INTEL_SSE"})
    add("libogg",files("libogg"),tp("libogg"),{tp("libogg")})
    local vorbis=files("libvorbis")
    table.join2(vorbis,{"analysis.c","vorbisenc.c"})
    add("libvorbis",vorbis,tp("libvorbis"),{tp("libvorbis"),tp("libogg")})
    add("libwebp",files("libwebp"),tp("libwebp"),{tp("libwebp"),tp("libwebp/src")})
    local embree=add("embree-sse2",files("embree"),tp("embree"),{tp("embree"),tp("embree/include")},
        {"EMBREE_TARGET_SSE2", "EMBREE_LOWEST_ISA", "TASKING_INTERNAL", "NDEBUG"})
    if plat == "windows" then
        table.join2(embree.defines,{"__SSE__","__SSE2__","__SSE3__","__SSSE3__","__SSE4_1__","__SSE4_2__"})
    else
        embree.cxxflags={"-fno-strict-overflow","-fno-delete-null-pointer-checks","-fwrapv",
            "-fsigned-char","-fno-strict-aliasing","-fno-tree-vectorize","-fvisibility=hidden","-fvisibility-inlines-hidden"}
    end
    embree.optimize = "fastest" -- legacy forces optimization even in debug
    local sdl = files("sdl")
    table.join2(sdl,files("sdl-"..plat))
    add("sdl",sdl,tp("sdl"),{tp("sdl"),tp("sdl/include"),tp("sdl/include/build_config"),
        "drivers/sdl",tp("sdl/core/linux")},{"SDL_PLATFORM_PRIVATE"})
    local extra = import("engine_extra", {rootdir = recipe_root})
    extra.append(result, source_root, plat, arch, mode, data, opt)
    if os.isfile(path.join(recipe_root,"engine_modules.lua")) then
        local modules = import("engine_modules", {rootdir = recipe_root})
        table.join2(result, modules.source_groups(source_root,plat,arch,mode,opt))
    else
        result.missing_module_metadata = "Worker3 engine_modules.lua prerequisite not yet present"
    end
    for _, group in ipairs(result) do
        for _, flag in ipairs(plat == "windows" and {"/d2archSSE42"} or {"-msse4.2", "-mpopcnt"}) do
            local found = false
            for _, existing in ipairs(group.cxflags) do
                if existing == flag then found = true; break end
            end
            if not found then table.insert(group.cxflags, flag) end
        end
    end
    result.coverage = {"core codecs/compression", "glslang/SPIRV headers", "freetype/harfbuzz/ICU suffix+data edge",
        "JPEG8/12 separate objects", "SDL Godot private config", "Embree reduced SSE2 subset"}
    result.unsupported = {"Remaining integration: verify full engine link/export sets and generated MbedTLS/PSA configs; no full engine build acceptance yet",
        "Graphite defaults on and may be explicitly disabled; ARM64 not qualified", "Generated ICU header belongs Worker1; never reuse old generated source headers"}
    return result
end
