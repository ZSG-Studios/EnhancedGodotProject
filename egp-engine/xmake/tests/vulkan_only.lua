-- Focused no-build source/configuration contract; no native/GPU qualification.
function main(workspace, receipt)
    local root=path.join(path.absolute(workspace),"egp-engine")
    local graph=import("graph",{rootdir=path.join(root,"xmake")})
    local config=import("core.project.config")
    local json=import("core.base.json")
    local result={status="passed",checks=0,platforms={}}
    local original=config.get("egp_graphics")
    for _,value in ipairs({"auto","vulkan"}) do
        config.set("egp_graphics",value)
        assert(graph.graphics()=="vulkan")
        result.checks=result.checks+1
    end
    for _,value in ipairs({"d3d12","metal","opengl"}) do
        config.set("egp_graphics",value)
        local rejected=false
        try { function() graph.graphics() end, catch { function() rejected=true end } }
        assert(rejected,"Retired graphics selector accepted: "..value)
        result.checks=result.checks+1
    end
    config.set("egp_graphics",original)
    for _,plat in ipairs({"linux","windows"}) do
        local sources=graph.firstparty(root,plat)
        local vulkan,dummy=false,false
        for _,source in ipairs(sources) do
            assert(not source:find("^drivers/d3d12/") and not source:find("^drivers/metal/"),"Retired driver selected: "..source)
            assert(not source:find("openxr_d3d12_extension") and not source:find("openxr_metal_extension"),"Retired XR graphics selected")
            assert(not source:find("shader_baker_export_plugin_platform_d3d12") and not source:find("shader_baker_export_plugin_platform_metal"),"Retired shader baker selected")
            assert(not source:find("^modules/gdscript/"),"Removed GDScript restored")
            assert(not source:find("^drivers/apple/") and not source:find("^drivers/coreaudio/") and not source:find("^drivers/coremidi/") and not source:find("camera_apple"), "Removed Apple source selected: " .. source)
            if source:find("^drivers/vulkan/") then vulkan=true end
            if source:find("^servers/rendering/dummy/") then dummy=true end
        end
        assert(vulkan and dummy,"Missing Vulkan or headless dummy source graph: "..plat)
        local defs=graph.file_options("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp",root,plat).defines
        assert(table.contains(defs,"XR_USE_GRAPHICS_API_VULKAN"))
        assert(not table.contains(defs,"XR_USE_GRAPHICS_API_D3D12") and not table.contains(defs,"XR_USE_GRAPHICS_API_METAL"))
        result.platforms[plat]={source_count=#sources,vulkan=true,dummy=true,openxr_defines=defs,qualification="source-only; compile/GPU not run"}
        result.checks=result.checks+4
    end
    local vendor=import("vendor",{rootdir=path.join(root,"xmake")})
    for _,plat in ipairs({"macosx","macos","darwin"}) do
        local actions={
            function() graph.platform(plat) end,
            function() graph.firstparty(root,plat) end,
            function() graph.definitions(plat) end,
            function() graph.file_options("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp",root,plat) end,
            function() vendor.groups({},plat,"arm64","debug") end
        }
        for _,action in ipairs(actions) do
            local rejected=false
            try { action, catch { function() rejected=true end } }
            assert(rejected,"Retired platform accepted: "..plat)
            result.checks=result.checks+1
        end
    end
    local vendors=io.readfile(path.join(root,"xmake/vendors.lua"))
    assert(not vendors:find("d3d12ma",1,true) and not vendors:find("egp_mesa_root",1,true))
    local top=io.readfile(path.join(root,"xmake.lua"))
    assert(not top:find("spec.d3d12",1,true) and not top:find("egp_mesa_root",1,true))
    result.checks=result.checks+2
    result.scope="Real source enumeration/config rejection only; shared dependency/platform recipes remain separately owned"
    json.savefile(receipt,result)
end
