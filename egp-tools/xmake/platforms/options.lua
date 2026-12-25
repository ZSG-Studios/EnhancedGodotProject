-- Shared options; no tool installation or dependency probing at parse time.
option("egp_graphics")
    set_showmenu(true)
    set_description("Sole Vulkan graphics backend; auto selects Vulkan on supported platforms")
    set_default("auto")
    set_values("auto", "vulkan")
option_end()

option("egp_generated_root")
    set_showmenu(true)
    set_description("Absolute isolated .egp-data root for mutable callback output; distinct from authored workspace")
option_end()
option("egp_install_prefix")
    set_showmenu(true)
    set_description("Explicit verified artifact installation prefix")
option_end()

for name, description in pairs({egp_editor = "Explicit matching editor for engine API generation", egp_api = "Optional existing matching engine API dump", egp_engine_source = "Optional authored engine source snapshot"}) do
    option(name)
        set_showmenu(true)
        set_description(description)
    option_end()
end
option("egp_python")
    set_showmenu(true)
    set_default(is_host("windows") and "python" or "python3")
    set_description("Python generator interpreter")
option_end()
for name, default in pairs({egp_mono = true, egp_x11 = true, egp_wayland = true, egp_accesskit = true}) do
    option(name)
        set_showmenu(true)
        set_default(default)
    option_end()
end
-- The AccessKit driver (screen readers, as upstream Godot) links the prebuilt static accesskit-c pinned in
-- egp-tools/pins/tools.json (common.accesskit_c). No default path: the build fails when the driver is on and
-- this is not set; the environment variable EGP_ACCESSKIT_SDK is read when the option is absent.
option("egp_accesskit_sdk")
    set_showmenu(true)
    set_description("Extracted accesskit-c SDK (the pinned zip's top folder) for the AccessKit driver")
option_end()
option("egp_precision")
    set_showmenu(true)
    set_default("single")
    set_values("single", "double")
option_end()

for name, description in pairs({egp_project = "Explicit managed consumer project", egp_workspace = "Integration workspace for standalone lane entrypoints"}) do
    option(name)
        set_showmenu(true)
        set_description(description)
    option_end()
end
for _, name in ipairs({"egp_no_restore", "egp_rebuild"}) do
    option(name)
        set_showmenu(true)
        set_default(false)
    option_end()
end



option("egp_engine_target")
    set_default("editor")
    set_showmenu(true)
    set_values("editor","template_debug","template_release")
    set_description("Native Mono profile; templates use isolated tools-disabled generated/object/bin roots")
option_end()

-- Workspace root of this lane (egp-tools/xmake/platforms/../../..).
local egp_workspace = path.normalize(path.absolute(path.join(os.scriptdir(), "../../..")))

-- Shipped binaries must not embed build-host paths (__FILE__, debug info, PDB
-- path). Map the authored workspace, generated root and build directory to
-- neutral prefixes for every xmake-compiled target.
rule("egp.pathmap")
    on_load(function (target)
        local config = import("core.project.config")
        local generated = config.get("egp_generated_root")
        local roots = {
            {egp_workspace, "egp"},
            {generated or path.join(egp_workspace, ".egp-data"), "egp-data"},
            {path.absolute(config.builddir(), egp_workspace), "egp-build"}
        }
        -- xmake compiles every source file by its path relative to the project
        -- directory, so GDE binding/doc shards under the generated root reach debug
        -- info as ../<x>/.egp-data/... or .egp-data/...: map those spellings too.
        -- Only GDE graph targets (addons, godot-cpp); engine flags are unchanged.
        local gde_root = path.join(egp_workspace, "egp-gde")
        local scriptdir = path.normalize(path.absolute(target:scriptdir()))
        if is_host("windows") then gde_root, scriptdir = gde_root:lower(), scriptdir:lower() end
        if scriptdir == gde_root or scriptdir:startswith(gde_root .. "/") or scriptdir:startswith(gde_root .. "\\") then
            for i = 2, 3 do
                local relative = path.relative(path.normalize(path.absolute(roots[i][1])), os.projectdir())
                if relative ~= "." and not path.is_absolute(relative) then
                    table.insert(roots, {relative, roots[i][2], relative = true})
                end
            end
        end
        local function spelling(entry)
            return entry.relative and entry[1] or path.normalize(path.absolute(entry[1]))
        end
        if target:is_plat("windows") then
            -- /d1trimfile strips the first matching prefix without substituting one:
            -- trim nested roots (generated root, builddir) before the workspace.
            table.sort(roots, function (a, b)
                return #spelling(a) > #spelling(b)
            end)
        end
        for _, entry in ipairs(roots) do
            local root = spelling(entry)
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
            -- The editor loads a copy of an addon library and writes the name of its symbol copy ("~<name>_999.pdb")
            -- over this path, so it needs room for five more characters.
            target:add("shflags", "/PDBALTPATH:.\\.\\.\\%_PDB%", {tools = "link", force = true})
        end
    end)
    -- The engine is set_symbols("none") and sets its targetdir in on_load: link a
    -- separate PDB there (shipped without it; /PDBALTPATH embeds only its name).
    after_load(function (target)
        if target:is_plat("windows") then
            -- MAX_PATH: object paths repeat the build root, variant, target name and
            -- plat/arch/mode (template objects exceed 260 characters). After every
            -- on_load has set its isolated dirs, move objects and dependencies to
            -- <builddir>/o|d/<hash of the full original dir>, which keeps each target,
            -- variant and mode isolated, and drop xmake's plat/arch/mode suffix. The
            -- policy also covers the autogen dir: pin it under its full original
            -- (mode-specific) path, to which xmake then appends only the target name.
            local config = import("core.project.config")
            local builddir = path.absolute(config.builddir(), egp_workspace)
            local objectdir = path.normalize(path.absolute(target:objectdir()))
            local dependir = path.normalize(path.absolute(target:dependir()))
            local autogendir = target:autogendir()
            target:set("policy", "build.intermediate_directory", false)
            target:set("objectdir", path.join(builddir, "o", hash.strhash32(objectdir)))
            target:set("dependir", path.join(builddir, "d", hash.strhash32(dependir)))
            target:set("autogendir", autogendir)
        end
        if target:is_plat("windows") and target:name() == "egp-engine" then
            local config = import("core.project.config")
            local pdb = (config.get("egp_engine_tests") and "godot-tests" or "godot") .. ".pdb"
            -- Upstream folds identical code only in release templates; editor and debug template keep it apart.
            local icf = config.get("egp_engine_target") == "template_release" and "/OPT:ICF" or "/OPT:NOICF"
            target:add("ldflags", "/DEBUG:FULL", "/PDB:" .. path.join(target:targetdir(), pdb),
                       "/INCREMENTAL:NO", "/OPT:REF", icf, {tools = "link", force = true})
        end
    end)
rule_end()
-- Each entry graph applies it with add_rules("egp.pathmap") (root xmake.lua):
-- root-scope add_rules in an included file does not reach other files' targets.
