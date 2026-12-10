-- Production engine_modules.source_groups through the pinned xmake: records whether the input hash check passes.
function main(module_dir, workspace, engine, editor, output)
    import("core.base.json")
    local modules = import("engine_modules", {rootdir=module_dir, anonymous=true, nocache=true})
    local result = {ok=false}
    try {
        function()
            local groups = modules.source_groups(engine, "linux", "x86_64", "release",
                {workspace=workspace, editor=editor == "editor", validate=true})
            result.ok = true
            result.ngroups = #groups
        end,
        catch {
            function(errors) result.error = tostring(errors) end
        }
    }
    json.savefile(output, result)
end
