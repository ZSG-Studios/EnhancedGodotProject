-- Additional desktop/editor vendor groups. Data are authored lists, not legacy
-- orchestration execution; every native source is compiled by the engine xmake graph.
function append(result, root, plat, arch, mode, data, opt)
    local function files(name) return table.copy(data.groups[name].files) end
    local function add(name, list, base, inc, defs)
        local g={name=name,files={},includedirs={},defines=defs or {},cxflags={},cflags={},cxxflags={},exports={}}
        for _, f in ipairs(list) do table.insert(g.files,path.join(root,"thirdparty",base,f)) end
        for _, d in ipairs(inc or {base}) do table.insert(g.includedirs,path.join(root,"thirdparty",d)) end
        g.exports={includedirs=g.includedirs,defines={}}
        table.insert(result,g)
        return g
    end
    local crypto_inc={"mbedtls/godot","mbedtls/include","mbedtls/tf-psa-crypto/include",
        "mbedtls/tf-psa-crypto/drivers/builtin/include","mbedtls/tf-psa-crypto/drivers/builtin/src",
        "mbedtls/tf-psa-crypto/platform","mbedtls/tf-psa-crypto/utilities","mbedtls/tf-psa-crypto/extras",
        "mbedtls/tf-psa-crypto/dispatch","mbedtls/tf-psa-crypto/core","mbedtls/library"}
    local crypto_defs={'TF_PSA_CRYPTO_CONFIG_FILE="godot_psa_config.h"','MBEDTLS_CONFIG_FILE="godot_mbedtls_config.h"'}
    add("psa-crypto",files("psa"),"mbedtls/tf-psa-crypto",crypto_inc,crypto_defs)
    add("mbedtls",files("mbedtls"),"mbedtls",crypto_inc,crypto_defs)
    -- These are retained core/codec groups, outside Worker3's module carve-out.
    add("rvo2-2d",files("rvo2-2d"),"rvo2/rvo2_2d")
    add("rvo2-3d",files("rvo2-3d"),"rvo2/rvo2_3d")
    add("tinyexr",files("tinyexr"),"tinyexr",{"tinyexr","zlib"},
        {"TINYEXR_USE_THREAD","TINYEXR_USE_MINIZ=0"})
    local theora=files("theora-base")
    table.join2(theora,files("theora-encoder"))
    if plat=="linux" then
        table.join2(theora,files("theora-x86"));table.join2(theora,files("theora-x86-encoder"))
    end -- MSVC x64 deliberately uses portable C; VC assembly only supports x86_32.
    add("libtheora",theora,"libtheora",{"libtheora","libogg","libvorbis"},plat=="linux" and {"OC_X86_ASM"} or {})
    add("qoa",{"qoa.c"},"misc")
    add("fsr2",{"ffx_assert.cpp","ffx_fsr2.cpp"},"amd-fsr2",{"amd-fsr2"},{"FFX_GCC"})
    add("spirv-reflect",{"spirv_reflect.c"},"spirv-reflect")
    add("mbedtls-platform",{"godot_mbedtls_platform.cpp"},"mbedtls/godot",crypto_inc,crypto_defs)
    local xr_files={"src/external/jsoncpp/src/lib_json/json_reader.cpp","src/external/jsoncpp/src/lib_json/json_value.cpp",
        "src/external/jsoncpp/src/lib_json/json_writer.cpp","src/xr_generated_dispatch_table_core.c",
        "src/common/filesystem_utils.cpp","src/common/object_info.cpp","src/loader/api_layer_interface.cpp",
        "src/loader/loader_core.cpp","src/loader/loader_init_data.cpp","src/loader/loader_instance.cpp",
        "src/loader/loader_logger_recorders.cpp","src/loader/loader_logger.cpp","src/loader/loader_properties.cpp",
        "src/loader/manifest_file.cpp","src/loader/runtime_interface.cpp"}
    local xr_defs={"DISABLE_STD_FILESYSTEM","XRLOADER_DISABLE_EXCEPTION_HANDLING","JSON_USE_EXCEPTION=0"}
    table.join2(xr_defs,plat=="linux" and {"XR_OS_LINUX","XR_USE_PLATFORM_XLIB","HAVE_SECURE_GETENV"} or {"XR_OS_WINDOWS","NOMINMAX","XR_USE_PLATFORM_WIN32"})
    add("openxr",xr_files,"openxr",{"openxr","openxr/include","openxr/src","openxr/src/common",
        "openxr/src/external/jsoncpp/include","openxr/src/loader"},xr_defs)
    if plat=="linux" then
        local vk_defs={"USE_VOLK","VMA_EXTERNAL_MEMORY_WIN32=0","VK_USE_PLATFORM_XLIB_KHR","VK_USE_PLATFORM_WAYLAND_KHR"}
        add("volk",{"volk.c"},"volk",{"volk","vulkan/include"},vk_defs)
        add("vulkan-allocator",{"vk_mem_alloc.cpp"},"vulkan",{"vulkan","vulkan/include","volk"},table.join(vk_defs,{"VMA_STATIC_VULKAN_FUNCTIONS=1"}))
        add("re-spirv",{"re-spirv.cpp"},"re-spirv",{"spirv-headers/include"})
    else
        add("d3d12ma",{"D3D12MemAlloc.cpp"},"d3d12ma",{"directx_headers/include/directx","directx_headers/include/dxguids","d3d12ma"})
    end
end
