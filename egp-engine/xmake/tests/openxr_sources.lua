-- Actual graph enumeration, including a cold authored root with no outputs.
function main(workspace, receipt)
    local graph=import("graph",{rootdir=path.join(workspace,"egp-engine/xmake")})
    local json=import("core.base.json")
    local root=path.join(workspace,"egp-engine")
    local prefix="modules/openxr/extensions/platform/openxr_"
    local result={checks=0,platforms={}}
    for _,plat in ipairs({"linux","windows"}) do
        local selected=graph.firstparty(root,plat)
        local present={}
        for _,file in ipairs(selected) do present[file]=true end
        local backend="vulkan"
        local other="d3d12"
        assert(present[prefix..backend.."_extension.cpp"],"Missing selected OpenXR backend: "..plat)
        assert(not present[prefix..other.."_extension.cpp"],"Wrong OpenXR backend selected: "..plat)
        result.checks=result.checks+2
        local common={}
        for _,file in ipairs(os.files(path.join(root,"modules/openxr/**.cpp"))) do
            local relative=path.relative(file,root):gsub("\\","/")
            if not relative:find("/tests/") and not relative:find("/platform/") then
                assert(present[relative],"Common OpenXR source omitted: "..relative)
                table.insert(common,relative)
                result.checks=result.checks+1
            end
        end
        local expected="XR_USE_GRAPHICS_API_VULKAN"
        local forbidden="XR_USE_GRAPHICS_API_D3D12"
        local defs=graph.file_options(prefix..backend.."_extension.cpp",root,plat).defines
        assert(table.contains(defs,expected))
        assert(not table.contains(defs,forbidden))
        result.checks=result.checks+2
        result.platforms[plat]={backend=backend,source_count=#selected,common_openxr_sources=common,defines=defs}
    end
    result.status="passed"
    result.limitation="Real graph selection and ABI defines; Windows MSVC retry remains separate"
    json.savefile(receipt,result)
end
