-- Standalone scene-role proof using the shared World archive.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-scene-roles")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "documents.cpp"),
        path.join(fixtures, "scene_roles.cpp"))
    add_headerfiles(
        path.join(world, "documents.h"),
        path.join(world, "field_migration.h"),
        path.join(fixtures, "scene_role_cases.h"),
        path.join(fixtures, "scene_role_observation.h"),
        path.join(fixtures, "scene_role_membership_cases.h"))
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
