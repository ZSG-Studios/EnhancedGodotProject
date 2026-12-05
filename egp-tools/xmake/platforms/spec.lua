-- import("spec", {rootdir = <workspace>/egp-tools/xmake/platforms})
-- engine_root supplies compile paths; opts.input_root supplies authored generator inputs.
local module_dir = os.scriptdir()
function describe(plat, arch, engine, generated, opts)
    opts = opts or {}
    -- xmake/MSVC uses x64; vendor/source contracts use x86_64.
    if plat == "windows" and arch == "x64" then arch = "x86_64" end
    local input_root = opts.input_root or engine
    local tools = opts.workspace and path.join(opts.workspace, "egp-tools/xmake/platforms") or module_dir
    local expected = ({linux = "vulkan", windows = "d3d12", macosx = "metal"})[plat]
    assert(expected, "Unsupported EGP desktop platform: " .. tostring(plat))
    assert(arch == "x86_64" or (plat == "macosx" and arch == "arm64"), "Unsupported EGP architecture")
    assert(plat ~= "macosx" or arch == "arm64", "EGP macOS requires Apple Silicon")
    assert(not opts.graphics or opts.graphics == "auto" or opts.graphics == expected, "Unsupported graphics driver for " .. plat)
    local s = {arch = arch, input_root = input_root, compile_root = engine, graphics = expected, defines = {}, includedirs = {generated, engine}, links = {}, sources = {}, generated_sources = {}, generator_inputs = {}, verified = false}
    local function files(prefix, names)
        for _, n in ipairs(names) do table.insert(s.sources, path.join(engine, prefix, n)) end
    end
    if plat == "linux" then
        s.defines = {"LINUXBSD_ENABLED", "UNIX_ENABLED", "_FILE_OFFSET_BITS=64", "SOWRAP_ENABLED", "VULKAN_ENABLED", "XKB_ENABLED", "CRASH_HANDLER_ENABLED"}
        s.links = {"pthread", "dl", "rt", "m"}
        table.insert(s.includedirs, path.join(engine, "platform/linuxbsd"))
        table.insert(s.includedirs, path.join(engine, "thirdparty/linuxbsd_headers"))
        files("platform/linuxbsd", {"crash_handler_linuxbsd.cpp", "os_linuxbsd.cpp", "freedesktop_portal_desktop.cpp", "freedesktop_screensaver.cpp", "freedesktop_at_spi_monitor.cpp", "godot_linuxbsd.cpp", "xkbcommon-so_wrap.c"})
        if opts.x11 ~= false then
            table.insert(s.defines, "X11_ENABLED")
            files("platform/linuxbsd/x11", {"display_server_x11.cpp", "key_mapping_x11.cpp", "rendering_context_driver_vulkan_x11.cpp", "dynwrappers/xlib-so_wrap.c", "dynwrappers/xcursor-so_wrap.c", "dynwrappers/xinerama-so_wrap.c", "dynwrappers/xinput2-so_wrap.c", "dynwrappers/xrandr-so_wrap.c", "dynwrappers/xrender-so_wrap.c", "dynwrappers/xext-so_wrap.c"})
        end
        if opts.wayland ~= false then
            table.insert(s.defines, "WAYLAND_ENABLED")
            table.insert(s.includedirs, path.join(engine, "thirdparty/linuxbsd_headers/wayland"))
            table.insert(s.includedirs, path.join(generated, "platform/linuxbsd/wayland"))
            table.insert(s.includedirs, path.join(generated, "platform/linuxbsd/wayland/protocol"))
            files("platform/linuxbsd/wayland", {"display_server_wayland.cpp", "key_mapping_xkb.cpp", "wayland_thread.cpp", "wayland_embedder.cpp", "rendering_context_driver_vulkan_wayland.cpp", "dynwrappers/wayland-cursor-so_wrap.c", "dynwrappers/wayland-client-core-so_wrap.c"})
            if opts.libdecor ~= false then
                table.insert(s.defines, "LIBDECOR_ENABLED")
                table.insert(s.includedirs, path.join(engine, "thirdparty/linuxbsd_headers/libdecor-0"))
                files("platform/linuxbsd/wayland", {"dynwrappers/libdecor-so_wrap.c"})
            end
            s.wayland_generator = path.join(tools, "wayland.py")
            s.wayland_manifest = path.join(tools, "wayland-protocols.json")
            table.insert(s.generator_inputs, s.wayland_generator)
            table.insert(s.generator_inputs, s.wayland_manifest)
            local json = import("core.base.json")
            for _, pair in ipairs(json.decode(io.readfile(path.join(tools, "wayland-protocols.json")))) do
                table.insert(s.generated_sources, path.join(generated, "platform/linuxbsd/wayland/protocol", pair[1] .. ".gen.c"))
                table.insert(s.generator_inputs, pair[2]:sub(1, 1) == "#" and path.join(input_root, pair[2]:sub(2)) or path.join(input_root, "platform/linuxbsd/wayland", pair[2]))
            end
        end
    elseif plat == "windows" then
        -- Match the existing Windows D3D12 contract: DirectComposition's SDK
        -- header supplies the DXGI declarations consumed by the context header.
        s.defines = {"WINDOWS_ENABLED", "WASAPI_ENABLED", "WINMIDI_ENABLED", "TYPED_METHOD_BIND", "WIN32", "_WIN64", "WINVER=0x0A00", "_WIN32_WINNT=0x0A00", "NOMINMAX", "D3D12_ENABLED", "DCOMP_ENABLED"}
        s.links = {"winmm", "dsound", "kernel32", "ole32", "oleaut32", "sapi", "user32", "gdi32", "IPHLPAPI", "Shlwapi", "Shcore", "wsock32", "Ws2_32", "shell32", "advapi32", "dinput8", "dxguid", "imm32", "bcrypt", "Crypt32", "Avrt", "dwmapi", "dwrite", "wbemuuid", "ntdll", "hid", "mincore", "dxgi", "version", "psapi", "dbghelp"}
        table.insert(s.includedirs, path.join(engine, "platform/windows"))
        files("platform/windows", {"os_windows.cpp", "display_server_windows.cpp", "key_mapping_windows.cpp", "windows_terminal_logger.cpp", "windows_utils.cpp", "native_menu_windows.cpp", "drop_target_windows.cpp", "winrt_utils.cpp", "tts_windows.cpp", "tts_driver_sapi.cpp", "tts_driver_onecore.cpp", "godot_windows.cpp", "crash_handler_windows_seh.cpp"})
        s.cxflags = {"/utf-8", "/bigobj"}
        local json = import("core.base.json")
        local metadata_file = path.join(tools, "../dependencies/mesa-nir.json")
        local metadata = json.decode(io.readfile(metadata_file))
        local workspace = opts.workspace or path.absolute(path.join(tools, "../../.."))
        local mesa = opts.mesa_root or path.join(workspace, metadata.local_cache, metadata.extract_subdir)
        s.d3d12 = {mesa_release = metadata.version, mesa_source_version = metadata.source_version,
            pix = metadata.pix.version, agility = metadata.agility.version, pix_enabled = false, agility_enabled = false,
            metadata_input = metadata_file, mesa_root = mesa, library = path.join(mesa, metadata.library),
            includedirs = {}, defines = metadata.defines, linkdirs = {}, links = metadata.links, syslinks = metadata.syslinks,
            scope = "Apply private includes/defines only to drivers/d3d12 sources; attach link metadata to engine target"}
        for _, dir in ipairs(metadata.private_includedirs) do table.insert(s.d3d12.includedirs, path.join(mesa, dir)) end
        for _, dir in ipairs(metadata.engine_vendor_includedirs) do table.insert(s.d3d12.includedirs, path.join(engine, dir)) end
        for _, dir in ipairs(metadata.libdirs) do table.insert(s.d3d12.linkdirs, path.join(mesa, dir)) end
        s.d3d12.prerequisite = "Exact Worker5 Mesa receipt/hash/version must verify at build time, never host bulk install"

    else
        s.defines = {"MACOS_ENABLED", "UNIX_ENABLED", "METAL_ENABLED"}
        s.frameworks = {"Cocoa", "Metal", "QuartzCore", "IOKit", "CoreAudio", "CoreMIDI"}
        s.unverified_reason = "Apple Silicon definition only; source graph/compiler/GPU acceptance TODO"
    end
    return s
end

-- Called by the engine-owned generation phase; no source tree mutations.
function generate_wayland(python, input_root, generated, opts)
    opts = opts or {}
    local tools = opts.workspace and path.join(opts.workspace, "egp-tools/xmake/platforms") or module_dir
    os.vrunv(python, {path.join(tools, "wayland.py"), "--engine", input_root, "--generated", generated})
end
