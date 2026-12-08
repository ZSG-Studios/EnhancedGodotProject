-- Production argument builder only; runner Python fixture records parsed Namespace.
function main(adapter_source, output)
    import("core.base.json")
    local adapter = import(path.basename(adapter_source), {
        rootdir=path.directory(adapter_source), anonymous=true, nocache=true})
    local rows = {}
    for _, platform in ipairs({"linux", "windows"}) do
        for _, item in ipairs({
            {id="clean", opt={}},
            {id="cflag", opt={cflags="-fPIC"}},
            {id="cxxflag", opt={cxxflags="-fno-rtti"}},
            {id="both", opt={cflags="-fPIC", cxxflags="-fno-rtti"}},
            {id="quoted_space", opt={cflags='-DNAME="value with spaces"', cxxflags='-I"directory with spaces" -fno-rtti'}},
            {id="empty", opt={cflags="", cxxflags=""}},
            {id="slash_flags", opt={cflags="/O2", cxxflags="/GR- /DNAME=value"}},
            {id="option_like_values", opt={cflags="--jobs", cxxflags="--plan"}},
            {id="invalid_precision", opt={precision="invalid"}, reject=true},
            {id="invalid_jobs", opt={jobs=0}, reject=true}
        }) do
            local opt = {root="/parser-fixture", plat=platform,
                arch=platform=="windows" and "x64" or "x86_64", mode="debug",
                precision="single", jobs=32, xmake="/pinned/xmake"}
            for key, value in pairs(item.opt) do opt[key]=value end
            local argv = adapter.arguments("box2d", opt)
            table.insert(argv, "--plan")
            table.insert(rows, {id=item.id, platform=platform, options=item.opt,
                reject=item.reject or false, argv=argv})
        end
    end
    json.savefile(output, rows)
end
