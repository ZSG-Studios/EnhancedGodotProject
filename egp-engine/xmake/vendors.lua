-- Separate object targets retain duplicate-source ABI/ISA variants.
local helpers = os.scriptdir()
-- C libraries built as C23 (owner's ruling on -Wunused-parameter for C: C23 [[maybe_unused]] where GCC
-- and MSVC both accept the library; test-compiled before any patch relies on it).
local c23 = {["sdl"] = true, ["jpeg-common"] = true, ["jpeg-8"] = true, ["jpeg-12"] = true, ["libtheora"] = true}
local names = {"misc", "brotli", "pcre2", "clipper2", "zlib", "minizip", "zstd", "glslang", "freetype", "graphite", "harfbuzz", "icu4c", "jpeg-common", "jpeg-8", "jpeg-12", "libpng", "libogg", "libvorbis", "libwebp", "embree-sse2", "sdl", "astcenc", "basis-universal", "manifold", "cvtt", "etcpak", "ufbx", "libktx", "psa-crypto", "mbedtls", "mbedtls-platform", "meshoptimizer", "msdfgen", "rvo2-2d", "recast", "rvo2-3d", "thorvg", "libtheora", "tinyexr", "vhacd", "xatlas", "qoa", "spirv-reflect", "fsr2", "volk", "vulkan-allocator", "re-spirv", "openxr", "jolt-physics"}
for _, name in ipairs(names) do
    target("egp-engine-vendor-" .. name)
        set_kind("object")
        set_policy("build.ccache", false)
        set_default(false)
        set_languages("c17", "cxx17")
        set_symbols("none")
        -- No set_warnings: the bundled libraries get the engine's own warnings (warnings.lua).
        add_deps("egp-engine-generated")
        on_load(function (target)
            local config = import("core.project.config")
            local graph = import("graph", {rootdir = helpers})
            local vendors = import("vendor", {rootdir = helpers})
            local p = graph.layout(target)
            target:set("objectdir",path.join(p.base,"objects",target:name()))
            target:set("dependir",path.join(p.base,"dependencies",target:name()))
            target:set("autogendir",path.join(p.base,"autogen",target:name()))
            local groups = vendors.groups(p, target:plat(), graph.architecture(target), config.get("mode") or "debug")
            local group = groups[name]
            if not group then target:set("kind", "phony"); return end
            local platform=import("spec",{rootdir=path.join(p.workspace,"egp-tools/xmake/platforms")})
            local spec=platform.describe(target:plat(),graph.architecture(target),p.source,p.generated,{workspace=p.workspace,input_root=p.original,graphics=config.get("egp_graphics"),x11=config.get("egp_x11"),wayland=config.get("egp_wayland")})
            target:add("includedirs", graph.includes(p.source), spec.includedirs, group.includedirs)
            target:add("defines", graph.definitions(target:plat()), spec.defines, group.defines)
            target:set("optimize", graph.optimization(target:plat()))
            if group.optimize then target:set("optimize", group.optimize) end
            if target:plat() == "linux" then
                target:set("languages", name == "astcenc" and "gnuxx20" or "gnuxx17")
                target:add("cflags", c23[name] and "-std=gnu23" or "-std=gnu17", {force = true})
                target:add("defines", "LINUXBSD_ENABLED", "UNIX_ENABLED", "_FILE_OFFSET_BITS=64")
                target:add("cxflags", "-pipe", "-ffp-contract=off", "-msse4.2", "-fPIE", {force = true})
                target:add("cxxflags", "-fno-exceptions", {force = true})
            elseif target:plat() == "windows" then
                target:set("runtimes", "MT")
                if name == "astcenc" then target:set("languages", "c17", "cxx20") end
                if name == "manifold" then target:add("defines", "MANIFOLD_MSVC") end
                if c23[name] then target:set("languages", "clatest", "cxx17") end
                target:add("defines", "WINDOWS_ENABLED", "WIN32", "_WIN64", "NOMINMAX", "_HAS_EXCEPTIONS=0")
                target:add("cxflags", "/utf-8", "/bigobj", {force = true})
                local msvc=graph.msvc_flags()
                target:add("cxflags",msvc.cxflags,{force=true})
                target:add("cxxflags",msvc.cxxflags,{force=true})
                if name == "vulkan-allocator" then
                    -- Volk provides opaque Win32 Vulkan types, not the API
                    -- declarations required by VMA_EXTERNAL_MEMORY_WIN32.
                    target:add("cxflags", "/FIwindows.h", {force = true})
                end
            end
            for _, key in ipairs({"cxflags","cflags","cxxflags"}) do
                if group[key] and #group[key]>0 then target:add(key,group[key],{force=true}) end
            end
            import("warnings", {rootdir = helpers}).apply(target)
            local paths=import("paths",{rootdir=helpers})
            for _, file in ipairs(group.files) do paths.add_source(target,file) end
        end)
    target_end()
end

target("egp-engine-vendors")
    set_kind("phony")
    set_default(false)
    on_load(function(target)
        local config=import("core.project.config")
        local graph=import("graph",{rootdir=helpers})
        local vendor=import("vendor",{rootdir=helpers})
        local p=graph.layout(target)
        target:set("objectdir",path.join(p.base,"objects",target:name()))
        target:set("dependir",path.join(p.base,"dependencies",target:name()))
        target:set("autogendir",path.join(p.base,"autogen",target:name()))
        local groups=vendor.groups(p,target:plat(),graph.architecture(target),config.get("mode") or "debug")
        local ordered=table.keys(groups)
        table.sort(ordered)
        for _,name in ipairs(ordered) do
            if #groups[name].files>0 then target:add("deps","egp-engine-vendor-"..name) end
        end
    end)
target_end()
