function main(workspace, receipt)
    local graph=import("graph",{rootdir=path.join(workspace,"egp-engine/xmake")})
    local json=import("core.base.json")
    local rows={}
    for _,plat in ipairs({"linux","windows"}) do
        local defs=graph.file_options("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp",path.join(workspace,"egp-engine"),plat).defines
        rows[plat]=defs
    end
    assert(table.contains(rows.linux,"XR_USE_GRAPHICS_API_VULKAN"))
    assert(not table.contains(rows.linux,"XR_USE_GRAPHICS_API_D3D12"))
    assert(table.contains(rows.linux,"XR_USE_PLATFORM_XLIB"))
    assert(table.contains(rows.windows,"XR_USE_GRAPHICS_API_VULKAN"))
    assert(not table.contains(rows.windows,"XR_USE_GRAPHICS_API_D3D12"))
    assert(table.contains(rows.windows,"XR_USE_PLATFORM_WIN32"))
    json.savefile(receipt,{status="passed",checks=6,platforms=rows,limitation="Evaluated per-file configuration; actual Windows native compile remains separate"})
end
