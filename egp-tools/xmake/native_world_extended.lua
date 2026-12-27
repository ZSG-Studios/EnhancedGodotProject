-- Loaded by the root alongside the first standalone World proof.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")

target("egp-world-extended")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_files(
        path.join(world, "world.cpp"),
        path.join(world, "scheduler.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "query.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(root, "egp-validation/tests/native_world/extended.cpp"))
    add_headerfiles(
        path.join(world, "world.h"),
        path.join(world, "scheduler.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "query.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "utility_selection.h"),
        path.join(root, "egp-validation/tests/native_world/utility_selection_cases.h"))
    if is_plat("linux") then
        add_cxxflags("-pthread")
        add_ldflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World proof requires native Windows x64 or Linux x86_64")
    end)
target_end()
