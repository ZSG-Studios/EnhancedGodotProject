-- Evaluate configured target directories; strings passed on a CLI are not evidence.
function main(expected_data, receipt_path)
    import("core.project.config")
    import("core.project.project")
    import("core.base.json")
    config.load()
    local function inside(value)
        local rel = path.relative(path.absolute(value), expected_data):gsub("\\", "/")
        return rel ~= ".." and rel:sub(1, 3) ~= "../" and not path.is_absolute(rel)
    end
    assert(inside(config.builddir()), "Configured builddir escapes chosen output .egp-data: " .. config.builddir())
    local rows = {}
    for name, target in pairs(project.targets()) do
        local row = {name = name, kind = target:kind(), targetdir = path.absolute(target:targetdir()),
                     objectdir = path.absolute(target:objectdir()), dependir = path.absolute(target:dependir())}
        for _, key in ipairs({"targetdir", "objectdir", "dependir"}) do
            assert(inside(row[key]), name .. "." .. key .. " escapes chosen output .egp-data: " .. row[key])
        end
        local source = target:data("egp.engine.source")
        if source then assert(inside(source), "Engine source overlay escapes chosen output root"); row.engine_source = path.absolute(source) end
        table.insert(rows, row)
    end
    os.mkdir(path.directory(receipt_path))
    local env = {}
    for _, name in ipairs({"XMAKE_CONFIGDIR", "XMAKE_GLOBALDIR", "TEMP", "TMP"}) do
        local value = os.getenv(name)
        if value then assert(inside(value), name .. " escapes chosen output root"); env[name] = value end
    end
    io.writefile(receipt_path, json.encode({environment = env, builddir = path.absolute(config.builddir()), build_cache = path.absolute(path.join(config.builddir(), ".build_cache")),
        projectdir = os.projectdir(), targets = rows}))
    print(io.readfile(receipt_path))
end
