-- Shared options; no tool installation or dependency probing at parse time.
option("egp_graphics")
    set_showmenu(true)
    set_description("Graphics backend; auto follows the supported platform")
    set_default("auto")
    set_values("auto", "vulkan", "d3d12", "metal")
option_end()

option("egp_generated_root")
    set_showmenu(true)
    set_description("Absolute isolated .egp-data root for mutable callback output; distinct from authored workspace")
option_end()
for _, name in ipairs({"egp_install_prefix", "egp_remote_workspace"}) do
    option(name)
        set_showmenu(true)
        set_description(name == "egp_install_prefix" and "Explicit verified artifact installation prefix" or "Isolated Windows remote workspace")
    option_end()
end
for name, description in pairs({egp_remote_ssh_host = "Explicit user SSH-config alias or DNS host", egp_remote_ssh_config = "Explicit user-owned SSH configuration file"}) do
    option(name)
        set_showmenu(true)
        set_description(description)
    option_end()
end
option("egp_remote_jobs")
    set_showmenu(true)
    set_default("auto")
    set_description("Remote native logical-CPU scheduler count, or an explicit supported job count")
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
for name, default in pairs({egp_mono = true, egp_x11 = true, egp_wayland = true, egp_accesskit = false}) do
    option(name)
        set_showmenu(true)
        set_default(default)
    option_end()
end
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

option("egp_mesa_root")
    set_showmenu(true)
    set_description("Optional isolated exact-pinned Mesa NIR extracted prefix; default workspace cache")
option_end()

for _, name in ipairs({"egp_remote_output_root", "egp_remote_addon_clearance"}) do
    option(name)
        set_showmenu(true)
        set_description("Explicit isolated remote output root / coordinator addon source-clearance receipt")
    option_end()
end
for name, value in pairs({egp_remote_profile = "engine", egp_remote_target = "egp-engine", egp_remote_python = "python"}) do
    option(name)
        set_showmenu(true)
        set_default(value)
    option_end()
end

option("egp_engine_target")
    set_default("editor")
    set_showmenu(true)
    set_values("editor","template_debug","template_release")
    set_description("Native Mono profile; templates use isolated tools-disabled generated/object/bin roots")
option_end()
