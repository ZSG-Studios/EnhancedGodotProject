-- Loaded only by the standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-record")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_includedirs(path.join(root, "egp-gde/gde-glaze/glaze/include"))
    add_deps("egp-world")
    add_files(
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "field_migration.cpp"),
        path.join(world, "document_migration.cpp"),
        path.join(world, "scene_operations.cpp"),
        path.join(world, "inspector.cpp"),
        path.join(world, "authoring_json_writer.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(fixtures, "authoring_record.cpp"))
    add_headerfiles(
        path.join(world, "documents.h"),
        path.join(world, "document_history.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "document_migration.h"),
        path.join(world, "scene_operations.h"),
        path.join(world, "inspector.h"),
        path.join(world, "authoring_json_writer.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "authoring_image.h"),
        path.join(world, "authoring_record.h"),
        path.join(world, "utility_selection.h"),
        path.join(fixtures, "authoring_record_cases.h"),
        path.join(fixtures, "authoring_json_writer_cases.h"),
        path.join(fixtures, "authoring_image_cases.h"),
        path.join(fixtures, "authoring_snapshot_cases.h"),
        path.join(fixtures, "document_migration_cases.h"),
        path.join(fixtures, "scene_export_cases.h"),
        path.join(fixtures, "scene_role_cases.h"),
        path.join(fixtures, "scene_role_observation.h"),
        path.join(fixtures, "scene_role_record_cases.h"),
        path.join(fixtures, "scene_role_versions_cases.h"),
        path.join(fixtures, "scene_role_writer_cases.h"),
        path.join(fixtures, "utility_data_cases.h"))
    if is_plat("linux") then
        add_cxxflags("-pthread")
        add_ldflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/Zc:lambda", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World proof requires native Windows x64 or Linux x86_64")
    end)
target_end()
