-- EGP first-party build entrypoint. Component graphs live with their owners.
set_project("EnhancedGodotProject")
set_version("4.8.0-rc")
set_xmakever("3.0.0")
set_allowedplats("linux", "windows")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local workspace = os.scriptdir()
set_config("builddir", path.join(workspace, ".egp-data", "build", "xmake"))
set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")
set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")
set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")

-- Shipped binaries must not embed build-host paths (__FILE__, debug info, PDB
-- path). Map the authored workspace, generated root and build directory to
-- neutral prefixes for every xmake-compiled target.
rule("egp.pathmap")
    on_load(function (target)
        local config = import("core.project.config")
        local generated = config.get("egp_generated_root")
        local roots = {
            {workspace, "egp"},
            {generated or path.join(workspace, ".egp-data"), "egp-data"},
            {path.absolute(config.builddir(), workspace), "egp-build"}
        }
        for _, entry in ipairs(roots) do
            local root = path.normalize(path.absolute(entry[1]))
            if target:is_plat("windows") then
                local back, forward = (root:gsub("/", "\\")), (root:gsub("\\", "/"))
                for _, spelled in ipairs({back .. "\\", forward .. "/"}) do
                    target:add("cxflags", "/d1trimfile:" .. spelled, {tools = "cl", force = true})
                end
                target:add("cxflags", "/clang:-ffile-prefix-map=" .. forward .. "=" .. entry[2], {tools = "clang_cl", force = true})
            else
                target:add("cxflags", "-ffile-prefix-map=" .. root .. "=" .. entry[2], {force = true})
            end
        end
        if target:is_plat("windows") then
            target:add("ldflags", "/PDBALTPATH:%_PDB%", {tools = "link", force = true})
            target:add("shflags", "/PDBALTPATH:%_PDB%", {tools = "link", force = true})
        end
    end)
rule_end()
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
    "egp-tools/xmake/remote/xmake.lua",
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
