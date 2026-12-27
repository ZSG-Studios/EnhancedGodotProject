-- Real native engine compilation. This file never invokes a legacy build tool.
local engine_lane = os.scriptdir()
local workspace = path.directory(engine_lane)
if os.projectdir() == engine_lane then
    set_project("EGP-Engine")
    set_xmakever("3.0.0")
    set_allowedplats("linux", "windows")
    set_allowedmodes("debug", "release")
    add_rules("mode.debug", "mode.release")
    if os.isfile(path.join(workspace, "egp-tools/xmake/platforms/options.lua")) then
        includes(path.join(workspace, "egp-tools/xmake/platforms/options.lua"))
    else
        raise("Standalone engine requires matching integration egp-tools/xmake platform/dependency lanes; stage the pinned workspace. No SCons fallback exists.")
    end
    set_config("builddir", path.join(workspace, ".egp-data/build/xmake"))
end

option("egp_engine_tests")
    set_default(false)
    set_showmenu(true)
    set_description("Opt-in existing internal test variant; isolated engine-tests output, no automatic test execution")
option_end()

option("egp_selected_desktop")
    set_default(false)
    set_description("Isolated editor with guarded World providers")
option_end()

local selected_desktop = has_config("egp_selected_desktop")
local helper_root = path.join(engine_lane, "xmake")
target("egp-engine-contract")
    set_kind("phony")
    set_default(false)
    on_load(function(target)
        local graph=import("graph",{rootdir=helper_root})
        local p=graph.layout(target)
        target:set("objectdir",path.join(p.base,"objects",target:name()))
        target:set("dependir",path.join(p.base,"dependencies",target:name()))
        target:set("autogendir",path.join(p.base,"autogen",target:name()))
    end)
    on_build(function (target)
        local graph = import("graph", {rootdir = helper_root})
        local vendor = import("vendor", {rootdir = helper_root})
        local config = import("core.project.config")
        local p = graph.layout(target)
        graph.graphics()
        graph.platform(target:plat())
        assert(graph.architecture(target) == "x86_64", "Desktop graph requires x86_64")
        assert(config.get("egp_mono") ~= false, "Non-Mono editor variant is not implemented")
        assert(config.get("egp_precision") ~= "double", "Double precision variant acceptance is pending")
        if config.get("egp_engine_tests") then assert(target:plat()=="linux" or target:plat()=="windows","Internal test variant supports Linux and Windows only; platform execution requires separate qualification") end
        local profile=graph.profile()
        if not profile.tools then
            assert((config.get("mode") or "debug")==profile.mode,"Template profile/mode mismatch: "..profile.name)
            assert(not config.get("egp_engine_tests"),"Template/test profiles cannot share outputs")
        end
        vendor.validate(p,target:plat(),graph.architecture(target),config.get("mode") or "debug")
        local platform = import("spec", {rootdir = path.join(p.workspace, "egp-tools/xmake/platforms")})
        local spec = platform.describe(target:plat(),graph.architecture(target),p.source,p.generated,{workspace=p.workspace,input_root=p.original,graphics=config.get("egp_graphics"),x11=config.get("egp_x11"),wayland=config.get("egp_wayland"),accesskit=config.get("egp_accesskit"),accesskit_sdk=config.get("egp_accesskit_sdk") or os.getenv("EGP_ACCESSKIT_SDK")})

    end)
target_end()

target("egp-engine-generated")
    set_kind("phony")
    -- Consumers need the authored mirror and generated headers before compiling.
    -- add_deps alone permits source jobs to overlap dependency targets.
    set_policy("build.fence", true)
    set_default(false)
    add_deps("egp-engine-contract")
    on_load(function(target)
        local graph=import("graph",{rootdir=helper_root})
        local p=graph.layout(target)
        target:set("objectdir",path.join(p.base,"objects",target:name()))
        target:set("dependir",path.join(p.base,"dependencies",target:name()))
        target:set("autogendir",path.join(p.base,"autogen",target:name()))
    end)
    on_build(function (target)
        local graph = import("graph", {rootdir = helper_root})
        local config = import("core.project.config")
        local p = graph.layout(target)
        graph.graphics()
        local python = config.get("egp_python") or (is_host("windows") and "python" or "python3")
        os.vrunv(python, {path.join(helper_root, "snapshot.py"), "--source", p.original, "--output", p.source})
        local args={path.join(helper_root,"generate.py"),"--source",p.source,"--output",p.generated,"--platform",target:plat()=="linux" and "linuxbsd" or target:plat(),"--modules",table.concat(graph.modules(p.original),","),"--target",graph.profile().name,"--commit-source",p.original}
        if config.get("egp_engine_tests") then table.insert(args,"--tests") end
        os.vrunv(python,args,{envs={PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0"}})
        local platform = import("spec", {rootdir = path.join(p.workspace, "egp-tools/xmake/platforms")})
        if target:plat() == "linux" and config.get("egp_wayland") ~= false then
            platform.generate_wayland(python, p.original, p.generated, {workspace = p.workspace})
        end
    end)
target_end()

includes(path.join(helper_root, "vendors.lua"))
if selected_desktop then
    includes(path.join(helper_root, "main_providers.lua"))
end

target("egp-engine")
    set_kind("binary")
    set_policy("build.ccache", false)
    set_default(false)
    set_group("engine")
    set_basename("godot")
    set_languages("c17", "cxx17")
    set_symbols("none")
    add_deps("egp-engine-generated")
    if selected_desktop then
        add_deps("egp-selected-world-objects")
        add_defines("EGP_SELECTED_DESKTOP")
        if is_plat("linux") then add_ldflags("-pthread", {force = true}) end
    end
    on_load(function (target)
        local graph = import("graph", {rootdir = helper_root})
        local config = import("core.project.config")
        local p = graph.layout(target)
        graph.graphics()
        local vendors = import("vendor", {rootdir = helper_root})
        if selected_desktop then
            target:add("includedirs", path.join(p.source, "core/egp_world/bridge/caller"))
        end
        local groups = vendors.groups(p, target:plat(), graph.architecture(target), config.get("mode") or "debug")
        local ordered_groups=table.keys(groups)
        table.sort(ordered_groups)
        for _,name in ipairs(ordered_groups) do
            local group=groups[name]
            if #group.files > 0 then target:add("deps", "egp-engine-vendor-" .. name) end
            if group.exports then
                if group.exports.includedirs then target:add("includedirs", group.exports.includedirs) end
                if group.exports.defines then target:add("defines", group.exports.defines) end
            end
        end
        target:set("optimize", graph.optimization(target:plat()))
        target:data_set("egp.engine.target",graph.profile().name)
        target:data_set("egp.engine.tools",graph.profile().tools)
        if target:is_plat("windows") and not config.get("egp_engine_tests") then target:add("deps","egp-engine-console") end
        target:data_set("egp.engine.tests",config.get("egp_engine_tests")==true)
        if config.get("egp_engine_tests") then target:set("basename","godot-tests") end
        target:data_set("egp.engine.source", p.source)
        target:data_set("egp.engine.generated", p.generated)
        target:data_set("egp.engine.bin", p.bin)
        target:set("targetdir", p.bin)
        target:set("objectdir", path.join(p.base,"objects",target:name()))
        target:set("dependir", path.join(p.base,"dependencies",target:name()))
        target:set("autogendir", path.join(p.base,"autogen",target:name()))
        local platform = import("spec", {rootdir = path.join(p.workspace, "egp-tools/xmake/platforms")})
        local spec = platform.describe(target:plat(), graph.architecture(target), p.source, p.generated, {workspace = p.workspace, input_root = p.original, graphics = config.get("egp_graphics"), x11 = config.get("egp_x11"), wayland = config.get("egp_wayland"), accesskit = config.get("egp_accesskit"), accesskit_sdk = config.get("egp_accesskit_sdk") or os.getenv("EGP_ACCESSKIT_SDK")})
        target:data_set("egp.engine.platform", spec)
        target:add("includedirs", graph.includes(p.source), spec.includedirs)
        target:add("defines", graph.definitions(target:plat()), spec.defines)
        target:add("syslinks", spec.links)
        if spec.linkdirs then target:add("linkdirs", spec.linkdirs) end
        if spec.static_links then target:add("links", spec.static_links) end
        if target:plat() == "linux" then
            target:set("languages", "gnuxx17")
            target:add("cflags", "-std=gnu17", {force = true})
            target:add("cxflags", "-pipe", "-ffp-contract=off", "-fvisibility=hidden", "-msse4.2", "-fPIE", {force = true})
            target:add("cxxflags", "-fno-exceptions", {force = true})
            target:add("ldflags", "-Wl,--gc-sections", "-pie", "-Wl,-z,relro", "-Wl,-z,now", {force = true})
        elseif target:plat() == "windows" then
            target:set("runtimes", "MT")
            target:add("defines", "_HAS_EXCEPTIONS=0")
            local msvc=graph.msvc_flags()
            target:add("cxflags",msvc.cxflags,{force=true})
            target:add("cxxflags",msvc.cxxflags,{force=true})
            if spec.cxflags then target:add("cxflags", spec.cxflags, {force = true}) end
            target:add("ldflags", "/SUBSYSTEM:WINDOWS", "/ENTRY:ShimMainCRTStartup", "/STACK:8388608", {force = true})
        end
        import("warnings", {rootdir = helper_root}).apply(target)
        local paths=import("paths",{rootdir=helper_root})
        local tests
        if config.get("egp_engine_tests") then tests=import("internal_tests",{rootdir=helper_root}).describe(p.original,config.get("egp_python")) end
        for _, rel in ipairs(graph.firstparty(p.original, target:plat())) do
            if not (tests and tests.inline_implementations[rel]) then
            local options = graph.file_options(rel, p.source, target:plat())
            options.always_added = true
            if rel == "platform/windows/cpu_feature_validation.c" then options.cxflags = {"/arch:SSE2"} end
            paths.add_source(target,path.join(p.source,rel),options)
            end
        end
        if tests then
            target:data_set("egp.engine.test_graph",tests)
            for _,list in ipairs({tests.cpp,tests.module_cpp}) do
                for _,rel in ipairs(list) do paths.add_source(target,path.join(p.source,rel),graph.file_options(rel,p.source,target:plat())) end
            end
        end
        -- The platform folder's own files; upstream builds them with /d2archSSE42 like the rest (graph.file_options).
        for _, file in ipairs(spec.sources) do
            paths.add_source(target,file,target:is_plat("windows") and {cxflags = {"/d2archSSE42"}} or nil)
        end
        for _, file in ipairs(spec.generated_sources) do paths.add_source(target,file) end
    end)
    before_link(function (target)
        import("command_check", {rootdir = helper_root}).run(target)
    end)
    before_build(function (target)
        local graph = import("graph", {rootdir = helper_root})
        local config = import("core.project.config")
        local p = graph.layout(target)
        graph.graphics()
        graph.platform(target:plat())
        assert(graph.architecture(target) == "x86_64", "Desktop graph requires x86_64")
        assert(config.get("egp_mono") ~= false, "This graph builds the Mono editor; egp_mono=false is unsupported")
        assert(config.get("egp_precision") ~= "double", "Double precision engine source variants are not yet accepted")
        assert(os.isfile(path.join(p.workspace, "egp-tools/xmake/dependencies/engine.lua")), "Engine bundled vendor ABI/source-group recipe is not yet available; cannot claim a complete native build")
    end)
target_end()

-- The console launcher is a distinct genuine Windows program, never an editor copy.
includes(path.join(helper_root,"templates.lua"))
