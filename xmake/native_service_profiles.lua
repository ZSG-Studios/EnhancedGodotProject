-- Reviewed membership data, not a build graph or an admission decision.
-- Reserved-service delta only: vendor lists below are NOT the full product closure.
-- No filesystem discovery, options, target creation, service startup or imports.
local function graphical_modules(tools, debug_features)
    local names = {
        "astcenc", "basis_universal", "bcdec", "bmp", "camera", "csg", "dds", "etcpak",
        "fbx", "freetype", "glslang", "gltf", "gridmap", "hdr", "interactive_music",
        "jolt_physics", "jpg", "ktx", "mbedtls", "meshoptimizer", "mp3", "msdfgen",
        "navigation_2d", "navigation_3d", "noise", "ogg", "openxr", "raycast", "svg",
        "text_server_adv", "texture_streaming", "tga", "theora", "tilemap", "tinyexr",
        "vhacd", "visual_shader", "vorbis", "webp", "zip"
    }
    if tools then
        for _, name in ipairs({"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}) do
            table.insert(names, name)
        end
    end
    if debug_features then table.insert(names, "objectdb_profiler") end
    table.sort(names)
    return names
end

local function candidate(name, tools, debug_features, mode, graphical)
    return {
        name = name,
        tools = tools,
        debug_features = debug_features,
        mode = mode,
        mono = false,
        gde = false,
        engine_tests = false,
        modules = graphical and graphical_modules(tools, debug_features) or {},
        reserved_modules = graphical and {"camera", "mbedtls", "openxr", "tilemap", "zip"} or {},
        -- Existing vendors.lua group names; callers add the target prefix themselves.
        required_vendor_groups = graphical and {
            "mbedtls", "mbedtls-platform", "minizip", "openxr", "psa-crypto", "zlib"
        } or {},
        services = graphical and {
            {id = "camera", level = "scene", provider = "existing-platform-camera", unchanged = true},
            {id = "crypto_tls", level = "core", provider = "existing-mbedtls", unchanged = true},
            {id = "xr", level = "multi-level", provider = "existing-openxr", unchanged = true},
            {id = "tiles", level = "scene", provider = "existing-tilemap", unchanged = true},
            {id = "zip_wrappers", level = "scene", provider = "existing-zip", unchanged = true}
        } or {},
        -- Fixed constraints; do not interpret these as runtime configuration writes.
        constraints = {
            require_2d_enabled = graphical,
            require_xr_enabled = graphical,
            minizip_required = graphical,
            xr_registration_does_not_request_activation = true,
            camera_registration_does_not_grant_capture = true,
            retain_deprecated_tilemap_when_enabled = graphical,
            dedicated_scene_wrappers_excluded = not graphical
        },
        camera_sources = graphical and {
            windows = {"register_types.cpp", "camera_win.cpp"},
            linux = {"register_types.cpp", "camera_linux.cpp", "camera_feed_linux.cpp", "buffer_decoder.cpp"}
        } or {},
        -- Empty dedicated lists are not evidence of an empty service closure.
        unavailable = graphical and {
            "reserved module registration policies not integrated",
            "platform source and link closure not qualified",
            "full product vendor closure not defined by this reserved slice",
            "native startup and reverse unwind not qualified"
        } or {
            "dedicated private crypto/TLS caller closure unresolved",
            "dedicated archive and minizip caller closure unresolved",
            "dedicated service/platform/vendor manifest unavailable",
            "dedicated native entry and World lifecycle not qualified"
        },
        full_vendor_closure_known = false,
        platform_link_closure_verified = false,
        startup_verified = false,
        enabled = false,
        product_enabled = false
    }
end

-- xmake import("native_service_profiles", {rootdir = helper_root}).profiles()
-- Each call creates independent arrays/tables. Unknown keys have no fallback.
function profiles()
    return {
        native_editor = candidate("native_editor", true, true, nil, true),
        native_template_debug = candidate("native_template_debug", false, true, "debug", true),
        native_template_release = candidate("native_template_release", false, false, "release", true),
        native_dedicated = candidate("native_dedicated", false, false, "release", false)
    }
end
