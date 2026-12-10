local root = path.directory(path.directory(os.scriptdir()))
local data_root = get_config("egp_generated_root") or path.join(root, ".egp-data")
local gde = path.join(root, "egp-gde")
local generated = path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/generated")

-- Runtime validation uses coordinator layout; parsing itself performs no IO.
rule("egp.gde.generated-root")
    on_load(function(target)
        local layout=import("layout", {rootdir=path.join(root, "egp-tools/xmake")})
        target:data_set("egp.gde.data_root", layout.generated_root(root, get_config("egp_generated_root")))
        local platform = target:plat()
        if platform ~= "linux" and platform ~= "windows" then
            raise("macOS and non-Linux/Windows addon profiles are retired")
        end
        local arch = target:arch()
        assert(arch == "x64" or arch == "x86_64" or arch == "arm64", "EGP native addon/CPP profiles require desktop x86_64 or arm64; legacy 32-bit profiles are retired")
        -- godot-cpp, the addons and the C++ consumers compile with the engine's warnings.
        local kind = target:kind()
        if kind == "static" or kind == "shared" or kind == "binary" or kind == "object" then
            import("warnings", {rootdir = path.join(root, "egp-engine/xmake")}).apply(target)
        end
    end)
rule_end()
add_rules("egp.gde.generated-root")

-- Shared options egp_editor, egp_api, egp_python and egp_install_prefix
-- are declared by the platform lane, not duplicated here.
-- One producer owns shared authored C# sources for every addon in this graph.
target("egp-gde-shared")
    set_kind("phony")
    set_default(false)
    set_policy("build.fence", true)
    on_build(function (target)
        local layout = import("layout", {rootdir = path.join(root, "egp-tools/xmake")})
        local prefix = layout.install_prefix(root, target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_install_prefix"), get_config("egp_generated_root"))
        target:data_set("egp.gde.prefix", prefix)
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),
            {path.join(root, "egp-gde/xmake/install.py"), "--root", root, "--data-root", data_root, "--module", "shared",
             "--platform", target:plat(), "--arch", target:arch(), "--mode", get_config("mode") or "debug",
             "--precision", get_config("egp_precision") or "single", "--prefix", prefix})
    end)
target_end()

target("egp-cpp-generate")
    set_kind("phony")
    set_default(false)
    set_policy("build.fence", true)
    -- An explicit existing editor/API is an engineering build input. With no
    -- override, the graph consumes the matching packaged editor and SDK.
    if not get_config("egp_editor") and not get_config("egp_api") then add_deps("egp-editor") end
    on_build(function (target)
        local argv = {path.join(gde, "xmake/generate.py"), "bindings", "--root", root, "--data-root", data_root,
                      "--output", path.join(data_root, "build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", "gde/generated"),
                      "--precision", get_config("egp_precision") or "single"}
        local api = get_config("egp_api")
        local editor = get_config("egp_editor")
        if api then table.insert(argv, "--api"); table.insert(argv, api)
        else
            if not editor then
                local bundle = target:dep("egp-editor"):data("egp.editor.bundle")
                assert(bundle and bundle.editor and os.isfile(bundle.editor), "Matching egp-editor bundle must finish before API generation")
                editor = bundle.editor
            end
            table.insert(argv, "--editor"); table.insert(argv, editor)
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
target_end()

target("egp-cpp")
    set_kind("static")
    set_default(false)
    set_languages("cxx17")
    add_deps("egp-cpp-generate")
    set_targetdir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/lib"))
    set_objectdir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/.objs/$(target)"))
    set_dependir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/.deps/$(target)"))
    add_files(path.join(gde, "godot-cpp/src/**.cpp"))
    for i = 0, 127 do add_files(path.join(generated, "shards", string.format("bindings_%03d.cpp", i)), {always_added = true}) end
    add_includedirs(path.join(gde, "godot-cpp/include"), path.join(generated, "gen/include"), {public = true})
    add_defines("GDEXTENSION", "THREADS_ENABLED", "HOT_RELOAD_ENABLED", {public = true})
    if is_mode("debug") then add_defines("DEBUG_ENABLED", {public = true}) end
    if get_config("egp_precision") == "double" then add_defines("REAL_T_IS_DOUBLE", {public = true}) end
    set_policy("build.fence", true)
    set_policy("build.ccache", false)
    before_build(function (target)
        local argv = {path.join(gde, "xmake/generate.py"), "bindings", "--root", root, "--data-root", data_root,
            "--output", path.join(data_root, "build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", "gde/generated"),
            "--precision", get_config("egp_precision") or "single"}
        local api = get_config("egp_api")
        if api then table.insert(argv, "--api"); table.insert(argv, api)
        else
            local editor = get_config("egp_editor")
            if not editor then
                local bundle = target:dep("egp-cpp-generate"):dep("egp-editor"):data("egp.editor.bundle")
                assert(bundle and bundle.editor and os.isfile(bundle.editor), "Matching egp-editor bundle must finish before binding compilation")
                editor = bundle.editor
            end
            table.insert(argv, "--editor"); table.insert(argv, editor)
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
    if is_plat("windows") then
        set_runtimes("MT")
        -- Upstream MSVC contract: retain the real class's member-pointer type.
        -- Public visibility keeps every addon on the same binding/ODR contract.
        add_defines("WINDOWS_ENABLED", "TYPED_METHOD_BIND", {public = true})
        add_cxxflags("/utf-8", "/Zc:__cplusplus", {tools = "cl"})
    else
        add_cxxflags("-fPIC", "-fno-exceptions", "-fno-gnu-unique", {tools = {"gcc", "clang"}})
        if is_plat("linux") then add_defines("LINUX_ENABLED", "UNIX_ENABLED", {public = true}) end
    end
target_end()

-- These functions are used only while evaluating module xmake.lua files.
function egp_gde_addon(module, vendor, language)
    local folder = path.join(root, "egp-gde/gde-" .. module)
    local generated = path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/generated")
    local addon = module:gsub("-", "_")
    -- BoxLN's installed historical name contains a hyphen; retain its contract.
    if module == "boxln-compat" then addon = module end
    target("egp-addon-" .. module)
        set_kind("shared")
        set_default(false)
        set_group("addons")
        set_languages(language or "cxx17")
        add_deps("egp-cpp", "egp-gde-shared")
        if vendor then
            add_deps("egp-vendor-" .. vendor)
            on_load(function (target)
                target:data_set("egp.workspace.root", root)
                local adapter = import("adapter", {rootdir = path.join(root, "egp-tools/xmake/dependencies")})
                -- Missing optional vendor inputs fail when explicitly built, not
                -- while loading the default workspace help target.
                if vendor ~= "fastnoise2" then
                    local options = adapter.options(target)
                    options.data_root = data_root
                    local layout = adapter.attach(target, vendor, options)
                    if vendor == "opus" then target:add("includedirs", path.join(layout.prefix, "include/opus")) end
                end
            end)
        end
        if module ~= "limboai" then
            add_files(path.join(folder, "src/**.cpp"))
        end
        add_includedirs(path.join(folder, "src"))
        set_targetdir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/lib"))
        set_objectdir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/.objs/$(target)"))
        set_dependir(path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/.deps/$(target)"))
        local platform = get_config("plat") or os.host()
        if platform ~= "linux" and platform ~= "windows" then
            raise("macOS and non-Linux/Windows addon profiles are retired")
        end
        local arch = get_config("arch") or os.arch()
        if arch == "x64" then arch = "x86_64" end
        local config = is_mode("release") and "template_release" or "template_debug"
        local double = get_config("egp_precision") == "double" and ".double" or ""
        set_basename("gde-" .. module .. "." .. platform .. "." .. config .. double .. "." .. arch)
        if is_plat("windows") then
            set_runtimes("MT")
            add_cxxflags("/utf-8", "/Zc:__cplusplus", {tools = "cl"})
        else
            add_cxxflags("-fPIC", "-fvisibility=hidden", {tools = {"gcc", "clang"}})
            -- GNU unique bindings pin DSOs until after Godot StringName teardown.
            add_cxxflags("-fno-gnu-unique", {tools = "gcc"})
        end
        -- Documentation generator is a real build prerequisite, not a configure
        -- action. before_build hashes/copies source content without changing mtimes.
        local docsource = module == "limboai" and path.join(folder, "limboai/doc_classes") or path.join(folder, "doc_classes")
        local docs = os.files(path.join(docsource, "**.xml"))
        if #docs > 0 and not is_mode("release") then
            add_files(path.join(generated, "docs", module .. ".cpp"), {always_added = true})
        end
        before_build(function (target)
            local py = get_config("egp_python") or (is_host("windows") and "python" or "python3")
            local out = path.join(data_root, "build/xmake", target:plat(), target:arch(), (get_config("mode") or "debug"), "gde/generated")
            if #docs > 0 and (get_config("mode") or "debug") ~= "release" then
                os.execv(py, {path.join(root, "egp-gde/xmake/generate.py"), "docs", "--root", root, "--data-root", data_root, "--source", docsource, "--output", path.join(out, "docs", module .. ".cpp")})
            end
            if module == "limboai" then
                os.execv(py, {path.join(root, "egp-gde/xmake/version.py"), "--root", root, "--data-root", data_root, "--source", path.join(folder, "limboai"), "--output", path.join(out, "limboai")})
            end
            if vendor == "fastnoise2" then
                target:data_set("egp.workspace.root", root)
                local adapter = import("adapter", {rootdir = path.join(root, "egp-tools/xmake/dependencies")})
                local options = adapter.options(target)
                options.data_root = data_root
                local planned = adapter.plan(vendor, options)
                -- Windows paths name the same directory in any letter case, so
                -- compare case-insensitively there (C:/DevBuild/egp == C:\DevBuild\EGP).
                local prefix, base = planned.prefix, data_root
                if os.host() == "windows" then
                    prefix, base = prefix:lower(), base:lower()
                end
                local relative = path.relative(prefix, base):gsub("\\", "/")
                assert(relative ~= ".." and relative:sub(1,3) ~= "../" and not path.is_absolute(relative),
                    "Optional vendor adapter must honor selected generated root before building")
                adapter.build(vendor, options)
                local layout = adapter.attach(target, vendor, options)
                target:data_set("egp.gde.vendor.prefix", layout.prefix)

            end
        end)
        after_build(function (target)
            local layout = import("layout", {rootdir = path.join(root, "egp-tools/xmake")})
            local argv = {path.join(root, "egp-gde/xmake/install.py"), "--root", root, "--data-root", data_root, "--module", module,
                 "--library", target:targetfile(), "--platform", target:plat(), "--arch", target:arch(),
                 "--mode", (get_config("mode") or "debug"), "--precision", get_config("egp_precision") or "single",
                 "--prefix", layout.install_prefix(root, target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_install_prefix"), get_config("egp_generated_root"))}
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
        end)
    target_end()
end
