function main(workspace, receipt)
    local paths=import("paths",{rootdir=path.join(workspace,"egp-engine/xmake")})
    local json=import("core.base.json")
    local count=0
    for _,relative in ipairs({"D:/mesa/private", "D:\\mesa\\private", "C:drive-relative", "//server/share", "\\\\server\\share", "/external", "../escape", "nested/../escape"}) do
        assert(not paths.contained_relative(relative),"Unsafe relative accepted: "..relative)
        count=count+1
    end
    for _,relative in ipairs({"thirdparty/mesa", "drivers/d3d12", "."}) do
        assert(paths.contained_relative(relative),"Valid relative rejected: "..relative)
        count=count+1
    end
    local source=path.join(workspace,"egp-engine")
    local mirror=path.join(workspace,".egp-data/tests/xmake-migration/worker-1/path-mirror")
    assert(paths.remap(path.join(source,"core"),source,mirror)==path.join(mirror,"core"));count=count+1
    local external=path.join(workspace,".egp-data/cache/mesa")
    assert(paths.remap(external,source,mirror)==external);count=count+1
    local sibling=source.."-sibling/private"
    assert(paths.remap(sibling,source,mirror)==sibling);count=count+1
    local windows_external="D:/EGP/.egp-data/mesa/private"
    assert(paths.remap(windows_external,"C:/EGP/source", "D:/EGP/authored")==windows_external);count=count+1
    json.savefile(receipt,{status="passed",checks=count,scope="relative-result rejection and native mirror/external/sibling/cross-drive preservation"})
end
