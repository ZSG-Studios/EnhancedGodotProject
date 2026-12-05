-- Native xmake build of the pinned upstream amalgam; EGP host seams are excluded.
set_project("EGP-GPUI-vendor")
add_rules("mode.debug", "mode.release")
for _, name in ipairs({"egp_vendor_source", "egp_vendor_prefix"}) do
    option(name)
        set_showmenu(true)
    option_end()
end
local source = get_config("egp_vendor_source") or "missing-pinned-gpui-source"
local prefix = get_config("egp_vendor_prefix") or "missing-isolated-gpui-prefix"
target("egp-quickjs")
    set_kind("static")
    set_languages("c11")
    set_targetdir(path.join(prefix,"lib"))
    set_objectdir(path.join(prefix,"../objects/quickjs"))
    add_files(path.join(source,"quickjs/quickjs.c"))
    add_includedirs(source,path.join(source,"quickjs"))
    set_runtimes("MT")
    if is_plat("windows") then
        add_defines("_CRT_SECURE_NO_WARNINGS","_CRT_NONSTDC_NO_DEPRECATE","WIN32_LEAN_AND_MEAN","_WIN32_WINNT=0x0601")
        add_cflags("/utf-8", "/experimental:c11atomics", {force=true})
    else
        add_defines("_GNU_SOURCE")
        add_cflags("-std=gnu11","-funsigned-char","-fPIC",{force=true})
    end
target_end()
target("egp-gpui")
    set_kind("static")
    set_languages("cxx20")
    set_targetdir(path.join(prefix,"lib"))
    set_objectdir(path.join(prefix,"../objects/gpui"))
    set_runtimes("MT")
    add_deps("egp-quickjs")
    add_files(path.join(source,"gpui.cpp"))
    add_includedirs(source,{public=true})
    add_defines("GPUI_NO_MAIN=1")
    if is_plat("windows") then
        add_cxxflags("/EHs-c-","/GR-","/utf-8","/bigobj",{force=true})
        add_defines("_HAS_EXCEPTIONS=0","UNICODE","_UNICODE")
    else
        add_cxxflags("-fno-exceptions","-fno-rtti","-fPIC",{force=true})
        on_load(function (target)
            -- This graph is configured only when explicitly building GPUI.
            -- Root default configure never probes optional host dependencies.
            local flags = os.iorunv("pkg-config",{"--cflags","x11","cairo","pangocairo","gdk-pixbuf-2.0","gio-2.0"})
            for flag in flags:gmatch("%S+") do target:add("cxxflags",flag,{force=true}) end
        end)
    end
target_end()
