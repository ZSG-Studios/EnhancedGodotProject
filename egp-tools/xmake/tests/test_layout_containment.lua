-- Run with the supported xmake: xmake lua egp-tools/xmake/tests/test_layout_containment.lua
function main()
    local layout = import("layout", {rootdir=path.join(os.scriptdir(), "..")})
    local count = 0
    local function check(candidate, root, expected)
        local ok = true
        try { function() layout.contained_path(candidate, root) end, catch { function() ok = false end } }
        assert(ok == expected, "Unexpected containment disposition: " .. candidate .. " under " .. root)
        count = count + 1
    end
    if os.host() == "windows" then
        local root = "C:/DevBuild/egp/owned/.egp-data"
        check(root .. "/build/install", root, true)
        check("C:/DevBuild/EGP/owned/.egp-data/build/install", root, true)
        check("C:\\DEVBUILD\\EGP\\owned\\.egp-data", root, true)
        check(root .. "/build/../install", root, true)
        check(root .. "/../outside", root, false)
        check("C:/DevBuild/EGP/owned/.egp-data-other/install", root, false)
        check("C:/DevBuild/EGP/other/.egp-data/install", root, false)
        check("D:/DevBuild/EGP/owned/.egp-data/install", root, false)
        check("relative/install", root, false)
    else
        local root = "/srv/egp/owned/.egp-data"
        check(root .. "/build/install", root, true)
        check("/srv/EGP/owned/.egp-data/build/install", root, false)
        check(root .. "/../outside", root, false)
        check(root .. "-other/install", root, false)
        check("relative/install", root, false)
    end
    print("LAYOUT_CONTAINMENT_RESULT tests=" .. count .. " failures=0")
end
