-- Explicit compiler-only consumers. No GDScript fixture execution or SDK builds.
local workspace=path.directory(path.directory(os.scriptdir()))
for _,name in ipairs({"tutorial","tests"}) do
    local consumer=name
    target("egp-cpp-"..consumer.."-api")
        set_kind("static")
        add_rules("egp.gde.generated-root")
        set_default(false)
        set_languages("cxx17")
        set_policy("build.fence",true)
        set_policy("build.ccache",false)
        add_files(path.join(workspace,"egp-gde/godot-cpp/src/**.cpp"))
        add_defines("GDEXTENSION","THREADS_ENABLED","HOT_RELOAD_ENABLED",{public=true})
        if is_mode("debug") then add_defines("DEBUG_ENABLED",{public=true}) end
        if is_plat("windows") then
            set_runtimes("MT")
            -- Match the main CPP producer and export to compiled consumers.
            add_defines("WINDOWS_ENABLED","TYPED_METHOD_BIND",{public=true})
            add_cxxflags("/utf-8","/Zc:__cplusplus",{tools="cl"})
        else
            add_cxxflags("-fPIC","-fno-exceptions","-fno-gnu-unique",{force=true})
            if is_plat("linux") then add_defines("LINUX_ENABLED","UNIX_ENABLED",{public=true}) end
        end
        on_load(function(target)
            local profile=import("cpp_profile",{rootdir=path.join(workspace,"egp-gde/xmake")})
            local p=profile.plan(workspace,consumer)
            target:set("targetdir",path.join(p.base,"lib"))
            target:set("objectdir",path.join(p.base,"objects/cpp"))
            target:set("dependir",path.join(p.base,"deps/cpp"))
            target:add("includedirs",p.source_include,p.generated_include,{public=true})
            for i=0,127 do target:add("files",path.join(p.generated,"shards",string.format("bindings_%03d.cpp",i)),{always_added=true}) end
            target:data_set("egp.cpp.profile.plan",p)
        end)
        before_build(function(target)
            local profile=import("cpp_profile",{rootdir=path.join(workspace,"egp-gde/xmake")})
            profile.generate(workspace,consumer)
        end)
        after_build(function(target)
            local profile=import("cpp_profile",{rootdir=path.join(workspace,"egp-gde/xmake")})
            profile.receipt(target,workspace,consumer)
        end)
    target_end()
end

target("egp-cpp-tutorial")
    set_kind("phony")
    add_rules("egp.gde.generated-root")
    set_default(false)
    add_deps("egp-cpp-tutorial-api")
    on_build(function(target)
        target:data_set("egp.cpp.profile",target:dep("egp-cpp-tutorial-api"):data("egp.cpp.profile"))
    end)
target_end()

target("egp-cpp-test-extension")
    set_kind("shared")
    add_rules("egp.gde.generated-root")
    set_default(false)
    set_languages("cxx17")
    add_deps("egp-cpp-tests-api")
    add_files(path.join(workspace,"egp-gde/godot-cpp/test/src/*.cpp"))
    add_includedirs(path.join(workspace,"egp-gde/godot-cpp/test/src"))
    if is_plat("windows") then
        set_runtimes("MT")
        add_defines("WIN32")
        add_cxxflags("/utf-8","/Zc:__cplusplus",{tools="cl"})
    else add_cxxflags("-fPIC","-fvisibility=hidden",{force=true}) end
    on_load(function(target)
        local profile=import("cpp_profile",{rootdir=path.join(workspace,"egp-gde/xmake")})
        local p=profile.plan(workspace,"tests")
        target:set("targetdir",path.join(p.base,"extension"))
        target:set("objectdir",path.join(p.base,"objects/extension"))
        target:set("dependir",path.join(p.base,"deps/extension"))
        if get_config("mode") ~= "release" then
            target:add("files",path.join(p.generated,"test-docs.cpp"),{always_added=true})
        end
    end)
    before_build(function(target)
        local profile=import("cpp_profile",{rootdir=path.join(workspace,"egp-gde/xmake")})
        profile.generate(workspace,"tests")
        if get_config("mode")~="release" then
            local p=profile.plan(workspace,"tests")
            local layout=import("layout",{rootdir=path.join(workspace,"egp-tools/xmake")})
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),
                {path.join(workspace,"egp-gde/xmake/generate.py"),"docs","--root",workspace,
                 "--data-root",layout.generated_root(workspace,get_config("egp_generated_root")),
                 "--source",path.join(workspace,"egp-gde/godot-cpp/test/doc_classes"),
                 "--output",path.join(p.generated,"test-docs.cpp")})
        end
    end)
    on_run(function() raise("Compile-only CPP extension; GDScript runtime suite is outside supported EGP scope") end)
target_end()

target("egp-cpp-tests")
    set_kind("phony")
    add_rules("egp.gde.generated-root")
    set_default(false)
    add_deps("egp-cpp-test-extension")
    on_run(function() raise("egp-cpp-tests compiles the extension only; no runtime test suite is scheduled") end)
target_end()
