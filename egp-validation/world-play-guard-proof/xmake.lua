set_project("egp-world-play-guard-proof")
set_xmakever("3.0.0")
set_allowedplats("windows", "linux")
set_allowedmodes("debug")

local here = os.scriptdir()
local root = path.absolute(path.join(here, "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local caller = path.join(world, "bridge/caller")
local provider = path.join(world, "bridge/provider")
local fixtures = path.join(root, "egp-validation/tests/native_world")
local output = path.join(root, ".egp-data/build/world-play-guard-proof")

set_config("builddir", output)
set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

rule("egp.world-play-guard-native")
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World bridge proof requires native Windows x64 or Linux x86_64")
        assert(is_mode("debug"), "World bridge proof requires debug mode")
    end)
rule_end()

local function bridge_abi()
    set_default(false)
    set_policy("build.ccache", false)
    add_rules("egp.world-play-guard-native")
    add_defines("NDEBUG")
    if is_plat("windows") then
        set_toolchains("msvc")
        set_runtimes("MT")
        add_defines("_HAS_EXCEPTIONS=0")
        add_cxxflags("/EHs-c-", "/permissive-", "/fp:strict", "/Zc:__cplusplus", {force = true})
    else
        set_toolchains("gcc")
        add_cxxflags("-fno-exceptions", "-fPIE", "-fvisibility=hidden", "-msse4.2",
                     "-ffp-contract=off", "-pthread", {force = true})
    end
end

target("egp-world-play-guard-objects")
    set_kind("object")
    bridge_abi()
    set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
    add_includedirs(caller, provider, engine, fixtures, path.join(here, "caller"))
    add_files(path.join(provider, "session_bridge.cpp"),
              path.join(provider, "editor_mixed.cpp"),
              path.join(here, "provider/setup.cpp"),
              path.join(world, "change_set.cpp"),
              path.join(world, "component_store.cpp"),
              path.join(world, "document_history.cpp"),
              path.join(world, "documents.cpp"),
              path.join(world, "editor_session.cpp"),
              path.join(world, "fixed_step.cpp"),
              path.join(world, "hierarchy.cpp"),
              path.join(world, "inspector.cpp"),
              path.join(world, "lifecycle.cpp"),
              path.join(world, "manipulation.cpp"),
              path.join(world, "play_session.cpp"),
              path.join(world, "presentation.cpp"),
              path.join(world, "query.cpp"),
              path.join(world, "scheduler.cpp"),
              path.join(world, "session_host_60.cpp"),
              path.join(world, "session_host.cpp"),
              path.join(world, "session_pump.cpp"),
              path.join(world, "sparse_tags.cpp"),
              path.join(world, "standalone.cpp"),
              path.join(world, "system_graph.cpp"),
              path.join(world, "tag_snapshot.cpp"),
              path.join(world, "transform.cpp"),
              path.join(world, "type_registry.cpp"),
              path.join(world, "viewport_controller.cpp"),
              path.join(world, "viewport_selection.cpp"),
              path.join(world, "world_runtime.cpp"),
              path.join(world, "world.cpp"))
    add_headerfiles(path.join(provider, "selection_launch.h"),
              path.join(provider, "editor_launch.h"),
              path.join(provider, "editor_launch_input.h"),
              path.join(here, "provider/editor_setup.h"),
              path.join(provider, "editor_play_owner.h"),
              path.join(world, "authoring_image.h"),
              path.join(world, "behavior_player.h"),
              path.join(world, "change_set.h"),
              path.join(world, "component_state.h"),
              path.join(world, "component_store.h"),
              path.join(world, "cooked_scene.h"),
              path.join(world, "document_history.h"),
              path.join(world, "document_migration.h"),
              path.join(world, "documents.h"),
              path.join(world, "editor_session.h"),
              path.join(world, "field_migration.h"),
              path.join(world, "fixed_step.h"),
              path.join(world, "hierarchy.h"),
              path.join(world, "inspector.h"),
              path.join(world, "lifecycle.h"),
              path.join(world, "manipulation.h"),
              path.join(world, "physics_participant.h"),
              path.join(world, "play_session.h"),
              path.join(world, "presentation.h"),
              path.join(world, "query.h"),
              path.join(world, "runtime_tag_policy.h"),
              path.join(world, "scene_operations.h"),
              path.join(world, "scheduler.h"),
              path.join(world, "session_host_60.h"),
              path.join(world, "session_host.h"),
              path.join(world, "session_pump.h"),
              path.join(world, "sparse_tags.h"),
              path.join(world, "standalone.h"),
              path.join(world, "system_graph.h"),
              path.join(world, "tag_snapshot.h"),
              path.join(world, "terrain_identity.h"),
              path.join(world, "transform.h"),
              path.join(world, "type_registry.h"),
              path.join(world, "viewport_controller.h"),
              path.join(world, "viewport_selection.h"),
              path.join(world, "world_runtime.h"),
              path.join(world, "world.h"),
              path.join(fixtures, "authoring_image_cases.h"),
              path.join(fixtures, "authoring_snapshot_cases.h"),
              path.join(fixtures, "cooked_scene_cases.h"),
              path.join(fixtures, "document_migration_cases.h"),
              path.join(fixtures, "editor_cook_fixture.h"))
    if is_plat("windows") then
        add_cxxflags("/Zc:preprocessor", "/Zc:lambda", "/utf-8", {force = true})
    end
target_end()

target("egp-world-play-guard-proof")
    set_kind("binary")
    bridge_abi()
    set_languages(is_plat("windows") and "cxx17" or "gnuxx17")
    add_includedirs(caller)
    add_files(path.join(here, "caller/observer.cpp"))
    add_headerfiles(path.join(caller, "session_bridge.h"),
              path.join(caller, "editor_mixed.h"),
              path.join(caller, "session_loop.h"),
              path.join(here, "caller/mixed_play.h"),
              path.join(caller, "play_owner.h"))
    add_deps("egp-world-play-guard-objects")
    if is_plat("linux") then
        add_ldflags("-pthread", "-pie", {force = true})
    end
target_end()
