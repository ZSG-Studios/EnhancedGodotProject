-- Complete group/source gate exercised independently of compiler execution.
function main(workspace, plat, receipt)
    local json=import("core.base.json")
    local vendor=import("vendor",{rootdir=path.join(workspace,"egp-engine/xmake")})
    local p={workspace=workspace,original=path.join(workspace,"egp-engine"),source=path.join(workspace,".egp-data/tests/xmake-migration/worker-1/required-groups",plat,"source")}
    local groups=vendor.groups(p,plat,"x86_64","debug")
    local names={}
    local sources=0
    for name,group in pairs(groups) do
        names[name]=#group.files
        sources=sources+#group.files
    end
    json.savefile(receipt,{platform=plat,architecture="x86_64",mode="debug",groups=names,total_source_instances=sources,status="required platform source validation pending"})
    vendor.validate(p,plat,"x86_64","debug")
    json.savefile(receipt,{platform=plat,architecture="x86_64",mode="debug",groups=names,total_source_instances=sources,status="passed"})
end
