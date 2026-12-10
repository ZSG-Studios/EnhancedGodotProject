-- Production link_plan only: which vendor prefixes give their consumers a link directory and which links.
function main(adapter_source, output)
    import("core.base.json")
    local adapter = import(path.basename(adapter_source), {
        rootdir=path.directory(adapter_source), anonymous=true, nocache=true})
    local rows = {}
    for _, name in ipairs({"box2d", "box3d", "opus", "glaze", "fastnoise2"}) do
        for _, mode in ipairs({"debug", "release"}) do
            local prefix = path.join("/prefix-fixture", name, mode)
            local plan = adapter.link_plan(name, mode, prefix)
            table.insert(rows, {name=name, mode=mode, prefix=prefix,
                linkdirs=plan.linkdirs, links=plan.links, nlinkdirs=#plan.linkdirs, nlinks=#plan.links})
        end
    end
    json.savefile(output, rows)
end
