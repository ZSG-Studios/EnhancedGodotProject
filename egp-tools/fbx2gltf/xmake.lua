-- First-party converter graph; vendor native sources are isolated adapter targets.
local tool=os.scriptdir()
local workspace=path.absolute(path.join(tool,"../.."))
local standalone=path.absolute(os.projectdir())==path.absolute(tool)
if standalone then
    set_project("egp_fbx2gltf")
    set_version("0.1.0")
    set_xmakever("3.0.0")
    set_allowedmodes("debug","release")
    add_rules("mode.debug","mode.release")
    includes(path.join(workspace,"egp-tools/xmake/platforms/options.lua"))
    local data=get_config("egp_generated_root") or path.join(workspace,".egp-data")
    set_config("builddir",path.join(data,"build/xmake/fbx2gltf-standalone"))
end
for _,field in ipairs({{"egp_fbx_dependency_cache","Read-only cache containing exact pinned FBX archives"},
                       {"egp_fbx_install_prefix","FBX install prefix under selected generated root"}}) do
    option(field[1])
        set_showmenu(true)
        set_description(field[2])
    option_end()
end
option("egp_fbx_writer_baselines")
    set_default(false)
    set_showmenu(true)
    set_description("Include optional cgltf/fastgltf writer benchmark in standalone default build")
option_end()

rule("egp.fbx.environment")
    on_load(function()
        if standalone then
            local build=import("build",{rootdir=tool,alias="fbx_build"})
            local p=build.plan(tool)
            for _,name in ipairs({"XMAKE_CONFIGDIR","XMAKE_GLOBALDIR"}) do
                local value=os.getenv(name)
                assert(value,"Set "..name.." under selected .egp-data before standalone FBX configuration")
                local relative=path.relative(path.absolute(value),p.data_root):gsub("\\","/")
                assert(relative~=".." and relative:sub(1,3)~="../" and not path.is_absolute(relative),name.." must remain under selected .egp-data")
            end
        end
    end)
rule_end()
local supported=is_plat("windows") and (get_config("arch")=="x64" or get_config("arch")=="x86_64")
if not supported then
    for _,name in ipairs({"egp-fbx2gltf","egp-fbx-writer-baselines","egp-fbx2gltf-install"}) do
        target(name)
            set_kind("phony")
            add_rules("egp.fbx.environment")
            set_default(standalone and name=="egp-fbx2gltf")
            on_build(function() raise("egp-fbx2gltf supports Windows x64 only; unsupported platform/architecture rejected before dependency preparation or compilation") end)
        target_end()
    end
else
    local function common()
        add_rules("egp.fbx.environment")
        set_default(false)
        set_languages("c11","cxx20")
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        set_policy("build.intermediate_directory",false)
        after_load(function(target)
            local build=import("build",{rootdir=tool,alias="fbx_build"})
            build.compact_objects(target)
        end)
    end
    for _,dependency in ipairs({"rapidjson","yyjson","cgltf","fastgltf","simdjson","simdutf"}) do
        local id=dependency
        target("egp-fbx-source-"..id)
            set_kind("phony")
            set_default(false)
            set_policy("build.fence",true)
            on_build(function()
                local build=import("build",{rootdir=tool,alias="fbx_build"})
                build.execute(tool,"prepare",{"--dependency",id})
            end)
        target_end()
    end
    target("egp-fbx-codecs")
        set_kind("static")
        common()
        on_load(function(target)
            local build=import("build",{rootdir=tool,alias="fbx_build"})
                local p=build.plan(tool)
                build.location(target,p)
            for _,rel in ipairs(p.spec.engine_sources) do
                local file=path.join(p.engine,rel)
                assert(os.isfile(file),"Missing matching engine codec source: "..file)
                target:add("files",file)
            end
            target:add("includedirs",path.join(p.engine,"thirdparty/ufbx"),path.join(p.engine,"thirdparty/meshoptimizer"),{public=true})
        end)
    target_end()
    for _,dependency in ipairs({"yyjson","simdjson","simdutf","fastgltf"}) do
        local id=dependency
        target("egp-fbx-vendor-"..id)
            set_kind("static")
            common()
            add_deps("egp-fbx-source-"..id)
            if id=="fastgltf" then add_deps("egp-fbx-vendor-simdjson","egp-fbx-vendor-simdutf") end
            if id=="fastgltf" then
                add_defines("FASTGLTF_USE_64BIT_FLOAT=0",{public=true})
                add_cxxflags("/EHsc","/utf-8","/W4",{tools="cl"})
                if is_mode("debug") then add_cxxflags("/Ob2",{tools="cl"})
                else add_cxxflags("/O2","/Ob3","/Ot",{tools="cl"}) end
            elseif id=="simdutf" then add_cxxflags("/WX","/W3","/sdl","/w34714",{tools="cl"}) end
            on_load(function(target)
                local build=import("build",{rootdir=tool,alias="fbx_build"})
                local p=build.plan(tool)
                build.location(target,p)
                local source=p.dependencies[id].source
                for _,file in ipairs(p.spec.vendor_sources[id]) do target:add("files",path.join(source,file),{always_added=true}) end
                local include=id=="yyjson" and "src" or id=="simdjson" and "singleheader" or "include"
                target:add("sysincludedirs",path.join(source,include),{public=true})
                if id=="simdutf" then target:add("includedirs",path.join(source,"src")) end
            end)
        target_end()
    end
    for _,entry in ipairs({{"egp-fbx2gltf","converter"},{"egp-fbx-writer-baselines","benchmark"}}) do
        local name,kind=entry[1],entry[2]
        target(name)
            set_kind("binary")
            common()
            set_default(standalone and (kind=="converter" or get_config("egp_fbx_writer_baselines")))
            if kind=="converter" then
                add_deps("egp-fbx-codecs","egp-fbx-vendor-yyjson","egp-fbx-source-rapidjson")
                add_defines("NOMINMAX","WIN32_LEAN_AND_MEAN","EGP_CONVERTER_VERSION=\"0.1.0\"")
                add_syslinks("windowscodecs","ole32","psapi")
                add_cxxflags("/W4","/permissive-","/utf-8","/EHsc",{tools="cl"})
            else add_deps("egp-fbx-source-cgltf","egp-fbx-vendor-fastgltf") end
            on_load(function(target)
                local build=import("build",{rootdir=tool,alias="fbx_build"})
                local p=build.plan(tool)
                build.location(target,p)
                for _,file in ipairs(p.spec[kind.."_sources"]) do target:add("files",path.join(tool,file)) end
                local id=kind=="converter" and "rapidjson" or "cgltf"
                target:add("sysincludedirs",path.join(p.dependencies[id].source,kind=="converter" and "include" or ""))
            end)
            after_build(function(target)
                local build=import("build",{rootdir=tool,alias="fbx_build"})
                build.execute(tool,"receipt",{"--kind",kind,"--binary",target:targetfile()})
            end)
        target_end()
    end
    target("egp-fbx2gltf-install")
        set_kind("phony")
        set_default(false)
        add_deps("egp-fbx2gltf")
        on_build(function(target)
            local build=import("build",{rootdir=tool,alias="fbx_build"})
            build.execute(tool,"install",{"--binary",target:dep("egp-fbx2gltf"):targetfile()})
        end)
    target_end()
end
