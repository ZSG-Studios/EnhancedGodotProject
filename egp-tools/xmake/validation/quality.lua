-- Explicit maintained regression selection; never a default or producer dependency.
-- The executor enforces the dev-server boundary before any selected child runs.
local workspace = path.normalize(path.absolute(path.join(os.scriptdir(), "../../..")))
for _, item in ipairs({
    {"egp_quality_output", "Required new absolute evidence directory beneath the selected generated root"},
    {"egp_quality_select", "Required comma-separated registry IDs; no implicit all selection"},
    {"egp_quality_host", "Required absolute path to the native build home's host.json"},
    {"egp_quality_inputs", "Optional absolute JSON path for qualified tools and immutable artifacts"},
    {"egp_quality_registry", "Optional absolute registry override for frozen executor checks"}
}) do
    option(item[1])
        set_showmenu(true)
        set_description(item[2])
    option_end()
end

option("egp_quality_plan")
    set_default(false)
    set_showmenu(true)
    set_description("Prepare selected registry entries without executing them")
option_end()

target("egp-quality-regressions")
    set_kind("phony")
    set_default(false)
    set_group("validation")
    on_build(function ()
        local layout = import("layout", {rootdir = path.join(workspace, "egp-tools/xmake")})
        local generated = layout.generated_root(workspace, get_config("egp_generated_root"))
        local output = get_config("egp_quality_output")
        assert(output and path.is_absolute(output), "Quality checks require --egp_quality_output=<new absolute directory>")
        output = path.normalize(output)
        local relative = path.relative(output, generated):gsub("\\", "/")
        assert(relative ~= "." and relative ~= ".." and relative:sub(1, 3) ~= "../" and not path.is_absolute(relative),
            "Quality evidence must be below the selected generated .egp-data root")
        local selected = get_config("egp_quality_select")
        assert(selected and #selected > 0, "Quality checks require explicit --egp_quality_select=<ID[,ID...]>")
        local host = get_config("egp_quality_host")
        assert(host and path.is_absolute(host), "Quality checks require --egp_quality_host=<absolute host.json path>")
        local registry = get_config("egp_quality_registry") or path.join(workspace, "egp-validation/tests/quality_registry.json")
        assert(path.is_absolute(registry), "Quality registry must be an absolute path")
        local inputs = get_config("egp_quality_inputs")
        assert(not inputs or path.is_absolute(inputs), "Quality inputs must be an absolute JSON path")
        import("lib.detect.find_tool")
        local requested_python = get_config("egp_python") or (is_host("windows") and "python" or "python3")
        local python = find_tool(requested_python, {program = requested_python})
        assert(python, "Quality checks require the configured Python interpreter")
        local argv = {path.join(workspace, "egp-validation/tests/run_quality_registry.py"),
            "--source-root", workspace, "--data-root", generated, "--host", host, "--registry", registry,
            "--output", output, "--select", selected,
            "--tool", "python=" .. python.program, "--tool", "xmake=" .. os.programfile()}
        if inputs then table.join2(argv, {"--inputs", inputs}) end
        if get_config("egp_quality_plan") then table.insert(argv, "--plan") end
        os.execv(python.program, argv)
    end)
target_end()
