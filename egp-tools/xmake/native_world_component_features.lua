-- Standalone World proof using the shared World archive.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")

target("egp-world-component-features")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "step_timeline.cpp"),
        path.join(world, "timers.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "component_buffer.cpp"),
        path.join(world, "field_migration.cpp"),
        path.join(root, "egp-validation/tests/native_world/component_features.cpp"))
    add_headerfiles(
        path.join(world, "sparse_tags.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "step_timeline.h"),
        path.join(world, "timers.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "component_store.h"),
        path.join(world, "component_buffer.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "documents.h"))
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
