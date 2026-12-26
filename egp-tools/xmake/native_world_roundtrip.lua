-- Loaded only by the standalone World proof graph.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")

target("egp-world-roundtrip")
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    add_files(
        path.join(world, "documents.cpp"),
        path.join(world, "document_history.cpp"),
        path.join(world, "field_migration.cpp"),
        path.join(world, "document_migration.cpp"),
        path.join(world, "scene_operations.cpp"),
        path.join(world, "inspector.cpp"),
        path.join(world, "physics_pose.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "read_frame.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(fixtures, "roundtrip.cpp"))
    add_headerfiles(
        path.join(world, "documents.h"),
        path.join(world, "document_history.h"),
        path.join(world, "field_migration.h"),
        path.join(world, "document_migration.h"),
        path.join(world, "scene_operations.h"),
        path.join(world, "inspector.h"),
        path.join(world, "physics_pose.h"),
        path.join(world, "transform.h"),
        path.join(world, "component_store.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "component_state.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "read_frame.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "authoring_image.h"),
        path.join(fixtures, "authoring_snapshot_cases.h"),
        path.join(fixtures, "history_reopen_cases.h"),
        path.join(fixtures, "document_migration_cases.h"),
        path.join(fixtures, "physics_pose_cases.h"),
        path.join(fixtures, "registry_identity_cases.h"),
        path.join(fixtures, "authoring_image_cases.h"),
        path.join(fixtures, "authoring_image_conflict_cases.h"))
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
