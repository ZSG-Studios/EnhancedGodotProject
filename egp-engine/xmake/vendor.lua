-- Combine shared dependency recipes with engine-specific bundled integration.
local module_dir = os.scriptdir()
local cache = {}
function groups(p, plat, arch, mode)
    local graph = import("graph", {rootdir = module_dir})
    graph.platform(plat)
    local profile = graph.profile()
    local graphics = graph.graphics()
    local key = table.concat({p.workspace,p.original,p.source,plat,arch,mode,profile.name,tostring(profile.tools),graphics}, "|")
    if cache[key] then return cache[key] end
    local recipe_path = path.join(p.workspace,"egp-tools/xmake/dependencies")
    if not os.isfile(path.join(recipe_path,"engine.lua")) then return {} end
    local shared = import("engine",{rootdir=recipe_path})
    local all = shared.source_groups(p.original,plat,arch,mode,{graphite=true,workspace=p.workspace,editor=profile.tools,debug_features=profile.debug_features,vulkan=graphics=="vulkan"})
    local windows_link_sources = {}
    if plat == "windows" then
        -- Object targets reach the Windows link as individual .obj files, so
        -- providers for selected subset/PDF/bidi units cannot remain omitted.
        -- Keep Linux's qualified source selection and all compile flags intact.
        local json = import("core.base.json")
        local data = json.loadfile(path.join(recipe_path,"engine-lists.json"))
        for _, name in ipairs({"harfbuzz", "icu4c"}) do
            local entry = data.groups[name]
            assert(entry and type(entry.windows_link_sources) == "table",
                "Missing Windows " .. name .. " link-source metadata; stage matching engine-lists.json")
            windows_link_sources[name] = entry.windows_link_sources
        end
    end
    local result = {}
    local paths=import("paths",{rootdir=module_dir})
    local function remap(file)
        return paths.remap(file,p.original,p.source)
    end
    for _, group in ipairs(all) do
        -- Source metadata may alias exports.includedirs to includedirs. Never
        -- mutate either array while deriving the separate compile mirror view.
        local mapped = table.copy(group)
        mapped.files, mapped.includedirs = {}, {}
        for _, file in ipairs(group.files) do table.insert(mapped.files,remap(file)) end
        for _, file in ipairs(windows_link_sources[group.name] or {}) do
            local base = group.name == "harfbuzz" and "harfbuzz" or "icu4c"
            local authored = path.join(p.original,"thirdparty",base,file)
            assert(os.isfile(authored),"Missing Windows text link provider: " .. authored)
            local selected = remap(authored)
            assert(not table.contains(mapped.files,selected),"Duplicate Windows text link provider: " .. selected)
            table.insert(mapped.files,selected)
        end
        for _, dir in ipairs(group.includedirs) do table.insert(mapped.includedirs,remap(dir)) end
        if group.exports and group.exports.includedirs then
            local dirs={}
            for _,dir in ipairs(group.exports.includedirs) do table.insert(dirs,remap(dir)) end
            mapped.exports=table.copy(group.exports)
            mapped.exports.includedirs=dirs
        end
        assert(not result[group.name], "Duplicate engine vendor group: " .. group.name)
        result[group.name] = mapped
    end
    -- The jolt-physics group comes from egp-tools engine-modules.json. Jolt aborts at start-up when
    -- its feature bits differ, so the group must compile the library with, and export to its callers,
    -- exactly the module's defines (graph.jolt_defines).
    local jolt = result["jolt-physics"]
    if jolt then
        local expected = table.copy(graph.jolt_defines())
        table.sort(expected)
        expected = table.concat(expected, " ")
        for _, use in ipairs({{"compiles with", jolt.defines}, {"exports", jolt.exports.defines}}) do
            local actual = table.copy(use[2])
            table.sort(actual)
            actual = table.concat(actual, " ")
            assert(expected == actual, "jolt-physics " .. use[1] .. " " .. actual .. " but modules/jolt_physics uses " .. expected)
        end
    end
    cache[key]=result
    return result
end

function validate(p, plat, arch, mode)
    local selected = groups(p,plat,arch,mode)
    local required = {"misc","brotli","pcre2","clipper2","zlib","minizip","zstd","glslang","freetype","graphite","harfbuzz","icu4c","jpeg-common","jpeg-8","jpeg-12","libpng","libogg","libvorbis","libwebp","embree-sse2","sdl","astcenc","basis-universal","manifold","cvtt","etcpak","ufbx","libktx","psa-crypto","mbedtls","mbedtls-platform","meshoptimizer","msdfgen","rvo2-2d","recast","rvo2-3d","thorvg","libtheora","tinyexr","vhacd","xatlas","qoa","spirv-reflect","fsr2","openxr","jolt-physics"}
    table.join2(required,{"volk","vulkan-allocator","re-spirv"})
    for _,name in ipairs(required) do
        local group = selected[name]
        assert(group and #group.files>0,"Required engine source group missing/empty: "..name.."; complete Worker3/Worker5 metadata before native build")
    end
    local paths=import("paths",{rootdir=module_dir})
    for name,group in pairs(selected) do
        for _,file in ipairs(group.files) do
            local authored = paths.remap(file,p.source,p.original)
            assert(os.isfile(authored),"Missing authored vendor input ("..name.."): "..authored)
        end
    end
    -- A nonempty group is insufficient: partial platform lists can compile and
    -- fail only at final link. Check retained native platform source variants
    -- before snapshot generation or any compiler job.
    local json = import("core.base.json")
    local required_sources = json.loadfile(path.join(module_dir,"required-sources.json"))
    local sdl_files = {}
    for _,file in ipairs(selected.sdl.files) do
        sdl_files[path.relative(file,path.join(p.source,"thirdparty/sdl")):gsub("\\","/")] = true
    end
    local missing = {}
    for _,file in ipairs(required_sources.sdl[plat] or {}) do
        if not sdl_files[file] then table.insert(missing,file) end
    end
    assert(#missing == 0,"Required SDL "..plat.." platform sources missing ("..#missing.."): "..table.concat(missing,", ").."; dependency recipe owner must complete the platform variant before native build")
    return selected
end
