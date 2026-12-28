-- Opt-in native graph input only. These are candidate source sets, not
-- runnable products. Keep registration ordering in the generator.
local function graphical_modules(tools, debug_features)
    local names = {
        "astcenc", "basis_universal", "bcdec", "bmp", "csg", "dds", "etcpak",
        "fbx", "freetype", "glslang", "gltf", "gridmap", "hdr", "interactive_music",
        "jolt_physics", "jpg", "ktx", "meshoptimizer", "mp3", "msdfgen",
        "navigation_2d", "navigation_3d", "noise", "ogg", "raycast", "svg",
        "text_server_adv", "texture_streaming", "tga", "theora", "tinyexr",
        "vhacd", "visual_shader", "vorbis", "webp"
    }
    if tools then
        for _, name in ipairs({"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}) do
            table.insert(names, name)
        end
    end
    if debug_features then
        table.insert(names, "objectdb_profiler")
    end
    table.sort(names)
    return names
end

-- Fresh arrays per profile and call. No filesystem discovery or legacy defaults.
function profiles()
    local function candidate(name, tools, debug_features, mode, graphical)
        return {
            name = name,
            directory = name:gsub("_", "-"),
            tools = tools,
            debug_features = debug_features,
            mode = mode,
            graphics = graphical and "vulkan" or "none",
            renderer = graphical and "forward_plus" or "none",
            audio = graphical,
            modules = graphical and graphical_modules(tools, debug_features) or {},
            mono = false,
            gde = false,
            engine_tests = false,
            startup_verified = false
        }
    end

    return {
        native_editor = candidate("native_editor", true, true, nil, true),
        native_template_debug = candidate("native_template_debug", false, true, "debug", true),
        native_template_release = candidate("native_template_release", false, false, "release", true),
        -- Dedicated has its own entry and World service graph, no legacy modules.
        native_dedicated = candidate("native_dedicated", false, false, "release", false)
    }
end

-- The base profile is independently reviewable. Only the explicit platform
-- candidate consumes the service owner's complete membership and constraints.
function service_candidate(base, services)
    if not base or not services or base.name ~= services.name or base.mode ~= services.mode
        or base.tools ~= services.tools or base.debug_features ~= services.debug_features
        or services.mono ~= false or services.gde ~= false or services.engine_tests ~= false
        or services.enabled ~= false or services.product_enabled ~= false
        or services.startup_verified ~= false or services.full_vendor_closure_known ~= false
        or services.platform_link_closure_verified ~= false then
        return nil, "incompatible native service profile"
    end
    local names = {}
    for _, name in ipairs(base.modules) do table.insert(names, name) end
    for _, name in ipairs(services.reserved_modules) do table.insert(names, name) end
    table.sort(names)
    if #names ~= #services.modules then return nil, "service module count mismatch" end
    for i, name in ipairs(names) do
        if services.modules[i] ~= name or names[i - 1] == name then
            return nil, "service module mismatch: " .. name
        end
    end
    return services
end
