-- Direct tutorial compilation against a qualified, read-only EGP-CPP profile.
local workspace = path.absolute(get_config("egp_workspace") or path.join(os.scriptdir(), "../../.."))
local sample = get_config("egp_example_source") or
    (os.projectdir() ~= workspace and os.projectdir() or path.join(workspace, "egp-docs/tutorials/scripting/cpp/files/cpp_example"))
for _, key in ipairs({"egp_example_cpp_library", "egp_example_cpp_generated", "egp_example_source", "egp_example_output"}) do
    option(key)
        set_showmenu(true)
        set_description("Explicit tutorial input/output: " .. key)
    option_end()
end

target("egp-docs-cpp-example")
    set_kind("shared")
    set_basename("gdexample")
    set_default(false)
    set_languages("c++17")
    -- The default sample folder may hold no sources (only its SConstruct): add files only when they exist,
    -- so loading the build does not warn; building this target without them fails in before_build.
    if os.isdir(path.join(sample, "src")) then
        add_files(path.join(sample, "src/*.cpp"))
    end
    add_includedirs(path.join(sample, "src"), path.join(workspace, "egp-gde/godot-cpp/include"), path.join(workspace, "egp-gde/godot-cpp/gdextension"))
    add_defines("GDEXTENSION", "THREADS_ENABLED", "HOT_RELOAD_ENABLED")
    if is_mode("debug") then add_defines("DEBUG_ENABLED") end
    if is_plat("linux") then
        add_defines("LINUX_ENABLED", "UNIX_ENABLED")
        add_cxflags("-fPIC")
        add_ldflags("-Wl,--no-undefined", {force = true})
    elseif is_plat("windows") then
        add_defines("WINDOWS_ENABLED", "WIN32")
        set_runtimes("MT")
    end
    local generated = get_config("egp_example_cpp_generated")
    local library = get_config("egp_example_cpp_library")
    if generated then add_includedirs(path.join(generated, "gen/include")) end
    if library then
        add_linkdirs(path.directory(path.absolute(library)))
        add_links((path.basename(library):gsub("^lib", "")))
    end
    on_load(function (target)
        local output = path.absolute(get_config("egp_example_output") or path.join(workspace,
            ".egp-data/build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", "docs-cpp-example"), workspace)
        local relative = path.relative(output, path.join(workspace, ".egp-data")):gsub("\\", "/")
        assert(relative ~= ".." and relative:sub(1, 3) ~= "../" and not path.is_absolute(relative), "Tutorial output must stay under workspace .egp-data")
        target:set("targetdir", path.join(output, "bin"))
        target:set("objectdir", path.join(output, "objects"))
        target:set("dependir", path.join(output, "deps"))
        target:set("autogendir", path.join(output, "generated"))
    end)
    before_build(function (target)
        assert(target:plat() == "linux" or target:plat() == "windows", "Tutorial supports only Linux/Windows desktop profiles")
        assert(target:arch() == "x86_64" or target:arch() == "x64", "Tutorial requires x86_64 profile")
        assert(os.isdir(path.join(sample, "src")), "Tutorial sources missing: set egp_example_source to a folder with src/*.cpp")
        assert(library and os.isfile(library), "Set egp_example_cpp_library to a matching qualified EGP-CPP static library")
        assert(generated and os.isfile(path.join(generated, "gen/include/godot_cpp/classes/sprite2d.hpp")), "Tutorial requires matching Sprite2D profile headers")
        os.execv(is_host("windows") and "python" or "python3", {path.join(workspace, "egp-tools/xmake/docs/example_inputs.py"),
            "--library", library, "--generated", generated, "--platform", target:plat(), "--mode", get_config("mode") or "debug"})
    end)
target_end()
