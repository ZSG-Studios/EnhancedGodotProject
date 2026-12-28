-- Run with `xmake lua <this-file> <workspace> [receipt.json]`.
function main(workspace, receipt)
    workspace=path.absolute(workspace)
    local json=import("core.base.json")
    local root=path.join(workspace,"egp-engine/xmake")
    local graph=import("graph",{rootdir=root})
    local vendor=import("vendor",{rootdir=root})
    local p={workspace=workspace,original=path.join(workspace,"egp-engine"),source=path.join(workspace,".egp-data/build/xmake/linux/x86_64/debug/engine/source")}
    local groups=vendor.groups(p,"linux","x86_64","debug")
    local includes=0
    for name,group in pairs(groups) do
        for _,dir in ipairs(group.exports and group.exports.includedirs or {}) do
            local relative=path.relative(dir,p.source):gsub("\\","/")
            assert(relative:sub(1,2)~="..","Export outside mirror: "..dir)
            assert(not relative:find("%.egp%-data/"),"Double-remapped export: "..dir)
            assert(os.isdir(path.join(p.original,relative)),"Missing authored export: "..dir)
            includes=includes+1
        end
    end
    local sources=graph.firstparty(p.original,"linux")
    local compatibility=false
    for _,source in ipairs(sources) do
        if source=="modules/mbedtls/mbedtls_cpp_compat.c" then compatibility=true end
        assert(source~="modules/text_server_adv/icu_data/icudata_stub.cpp","Static ICU graph contains dynamic stub")
        assert(not source:find("shader_baker_export_plugin_platform_d3d12.cpp"),"Linux graph contains Windows-only shader baker")
        assert(not source:find("shader_baker_export_plugin_platform_metal.cpp"),"Linux graph contains Metal-only shader baker")
    end
    assert(compatibility,"Missing MbedTLS firstparty compatibility C unit")
    assert(graph.architecture({arch=function() return "x64" end})=="x86_64","MSVC architecture alias is not normalized")
    local sdl_files={}
    for _,file in ipairs(groups.sdl.files) do sdl_files[path.relative(file,path.join(p.source,"thirdparty/sdl")):gsub("\\","/")]=true end
    local linux_platform={"core/linux/SDL_dbus.c","core/linux/SDL_evdev.c","core/linux/SDL_evdev_capabilities.c","core/linux/SDL_evdev_kbd.c","core/linux/SDL_threadprio.c","core/linux/SDL_udev.c","core/unix/SDL_appid.c","core/unix/SDL_poll.c","haptic/linux/SDL_syshaptic.c","joystick/linux/SDL_sysjoystick.c","loadso/dlopen/SDL_sysloadso.c","thread/pthread/SDL_syscond.c","thread/pthread/SDL_sysmutex.c","thread/pthread/SDL_sysrwlock.c","thread/pthread/SDL_syssem.c","thread/pthread/SDL_systhread.c","thread/pthread/SDL_systls.c","timer/unix/SDL_systimer.c"}
    for _,file in ipairs(linux_platform) do assert(sdl_files[file],"SDL native platform source omitted: "..file) end
    local result={status="passed",source_count=#sources,validated_exports=includes,groups=table.keys(groups),compatibility_c=true,icu_stub=false,msvc_alias=true,sdl_linux_platform_sources=#linux_platform}
    result.required_groups_complete=false
    result.status="source/export checks passed; required group audit pending"
    if receipt then json.savefile(receipt,result) end
    vendor.validate(p,"linux","x86_64","debug")
    result.status="passed"
    result.required_groups_complete=true
    if receipt then json.savefile(receipt,result) end
    print(json.encode(result))
end
