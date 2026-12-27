-- EGP first-party build entrypoint. Component graphs live with their owners.
set_project("EnhancedGodotProject")
set_version("4.9.0-dev")
set_xmakever("3.0.0")
set_allowedplats("linux", "windows")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local workspace = os.scriptdir()
set_config("builddir", path.join(workspace, ".egp-data", "build", "xmake"))
set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")
set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")
set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")

-- Explicit isolated scalar value fixture; no default product registration.
local scalar_choice_only = os.getenv("EGP_NATIVE_SCALAR_CHOICE_ONLY")
if scalar_choice_only ~= nil then
    if scalar_choice_only ~= "1" then
        raise("EGP_NATIVE_SCALAR_CHOICE_ONLY must be 1 when set")
    end
    if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1"
        or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1"
        or os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then
        raise("Select one isolated graph")
    end
    includes("egp-tools/xmake/native_guest_scalar_choice.lua")
    return
end

if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1" then
    includes("egp-tools/xmake/native_jolt_smoke.lua")
    return
end

if os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1" then
    if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then
        raise("Select one isolated graph")
    end
    includes("egp-tools/xmake/native_profiles.lua")
    includes("egp-tools/xmake/native_product_plan.lua")
    return
end

if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then
    includes("egp-tools/xmake/native_world.lua")
    includes("egp-tools/xmake/native_world_extended.lua")
    includes("egp-tools/xmake/native_world_systems.lua")
    includes("egp-tools/xmake/native_world_runtime.lua")
    includes("egp-tools/xmake/native_world_session.lua")
    includes("egp-tools/xmake/native_world_dedicated.lua")
    includes("egp-tools/xmake/native_world_authoring.lua")
    includes("egp-tools/xmake/native_world_continuity.lua")
    includes("egp-tools/xmake/native_world_transition.lua")
    includes("egp-tools/xmake/native_world_session_pump.lua")
    includes("egp-tools/xmake/native_world_editor_input.lua")
    includes("egp-tools/xmake/native_world_mutations.lua")
    includes("egp-tools/xmake/native_world_observers.lua")
    includes("egp-tools/xmake/native_world_session_observer.lua")
    includes("egp-tools/xmake/native_world_component_features.lua")
    includes("egp-tools/xmake/native_world_component_switches.lua")
    includes("egp-tools/xmake/native_world_authoring_storage.lua")
    includes("egp-tools/xmake/native_world_dedicated_lifecycle.lua")
    includes("egp-tools/xmake/native_world_roundtrip.lua")
    includes("egp-tools/xmake/native_world_tags.lua")
    includes("egp-tools/xmake/native_world_prefab.lua")
    includes("egp-tools/xmake/native_world_parity.lua")
    includes("egp-tools/xmake/native_world_runtime_tags.lua")
    includes("egp-tools/xmake/native_world_authoring_edits.lua")
    includes("egp-tools/xmake/native_world_references.lua")
    includes("egp-tools/xmake/native_world_discard.lua")
    includes("egp-tools/xmake/native_world_record.lua")
    includes("egp-tools/xmake/native_world_scene_roles.lua")
    return
end

-- egp.pathmap (defined in egp-tools/xmake/platforms/options.lua) must be applied
-- here: an included file's root-scope add_rules does not reach other files' targets.
add_rules("egp.pathmap")

-- The integration workspace requires every authored lane. Missing files fail
-- explicitly instead of presenting a partial graph as a complete workspace.
local components = {
    "egp-tools/xmake/platforms/options.lua",
    "egp-tools/xmake/dependencies/xmake.lua",
    "egp-engine/xmake.lua",
    "egp-gde/xmake.lua",
    "egp-tools/xmake/managed/xmake.lua",
    "egp-tools/xmake/validation/xmake.lua",
    "egp-tools/xmake/validation/quality.lua",
    "egp-tools/xmake/docs/ecosystem.lua",
    "egp-tools/xmake/packaging/xmake.lua",
    "egp-tools/fbx2gltf/xmake.lua"
}
rule("egp.workspace")
    on_load(function ()
        for _, component in ipairs(components) do
            assert(os.isfile(path.join(workspace, component)), "Missing EGP build component: " .. component)
        end
    end)
rule_end()
add_rules("egp.workspace")
for _, component in ipairs(components) do
    if os.isfile(path.join(workspace, component)) then includes(component) end
end

target("egp-help")
    set_kind("phony")
    set_default(true)
    set_group("workspace")
    on_build(function ()
        print("EGP xmake workspace: select an explicit target.")
        print("  egp-editor        Verified local editor + matching GodotSharp bundle")
        print("  egp-engine        Native Mono editor")
        print("  egp-sdk           Matching managed API/tools/SDK")
        print("  egp-base          Required addons (isolated outputs)")
        print("  egp-native-tests  Socket-free native fixtures")
        print("  egp-quality-regressions  Explicit selected server-only quality checks")
        print("  egp-project       Managed project consumer")
        print("  egp-fbx2gltf / egp-fbx2gltf-install  Windows x64 converter")
        print("  egp-project-import  Build and import an isolated consumer")
        print("  egp-sdk-source-generator-tests  Eligible native-host SDK generator tests")
        print("  egp-docs / egp-website  External documentation/site compilers")
        print("Migration status and prerequisites: README.md and MODULES.md")
    end)
target_end()
