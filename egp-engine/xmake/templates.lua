-- Authored upstream Windows console launcher, built independently of engine main.
-- Every Windows product gets one: the editor (godot.exe) and both export templates.
-- The internal-tests binary is godot-tests.exe, which the launcher cannot find, so it gets none.
local helpers=os.scriptdir()
target("egp-engine-console")
    set_kind("binary")
    set_default(false)
    set_languages("cxx17")
    set_symbols("none")
    set_optimize("fastest")
    add_deps("egp-engine-generated")
    on_load(function(target)
        local graph=import("graph",{rootdir=helpers})
        local p=graph.layout(target)
        local config=import("core.project.config")
        if not target:is_plat("windows") or config.get("egp_engine_tests") then
            target:set("kind","phony")
            return
        end
        target:set("filename","godot.console.exe")
        target:set("targetdir",p.bin)
        target:set("objectdir",path.join(p.base,"objects",target:name()))
        target:set("dependir",path.join(p.base,"dependencies",target:name()))
        target:set("autogendir",path.join(p.base,"autogen",target:name()))
        target:set("runtimes","MT")
        target:add("includedirs",p.source)
        target:add("defines","NOMINMAX","WIN32","_WIN64")
        target:add("syslinks","version","Shlwapi","shell32","user32","kernel32")
        target:add("ldflags","/SUBSYSTEM:CONSOLE",{force=true})
        local paths=import("paths",{rootdir=helpers})
        paths.add_source(target,path.join(p.source,"platform/windows/console_wrapper_windows.cpp"),{always_added=true})
        -- The launcher resource matches the product it starts, as godot_res.rc/godot_res_template.rc do for engine main.
        local resource=graph.profile().tools and "godot_res_wrap.rc" or "godot_res_wrap_template.rc"
        paths.add_source(target,path.join(p.source,"platform/windows",resource),{always_added=true})
    end)
    before_build(function(target)
        local config=import("core.project.config")
        assert(target:is_plat("windows") and not config.get("egp_engine_tests"),"Console launcher requires a Windows editor or template product")
    end)
target_end()
