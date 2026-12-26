-- Explicit -F graph for the two engine-header CPU metadata callers only.
set_project("egp-shadow-metadata-cpu")
set_xmakever("3.0.0")
set_allowedplats("linux", "windows")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local fixtures = path.join(root, "egp-validation/tests/rendering")
local engine = path.join(root, "egp-engine")
local headers = path.join(engine, "servers/rendering/renderer_rd/forward_clustered")
set_config("builddir", path.join(root, ".egp-data/build/forward-shadow-metadata"))
set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")
set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")
set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")

local function metadata_caller()
    set_kind("binary")
    set_default(false)
    set_languages("cxx20")
    set_exceptions("cxx")
    add_defines("TESTS_ENABLED", "EGP_VALIDATE_FORWARD_SHADOW_LABELS")
    add_includedirs(engine)
    add_headerfiles(path.join(fixtures, "forward_shadow_material_cases.h"),
                    path.join(headers, "egp_shadow_validation.h"),
                    path.join(headers, "egp_shadow_material_inventory.h"))
    if is_plat("windows") then
        add_includedirs(path.join(engine, "platform/windows"))
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/Zc:__cplusplus", "/permissive-", "/utf-8", {tools = "cl"})
    elseif is_plat("linux") then
        add_includedirs(path.join(engine, "platform/linuxbsd"))
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "linux" and arch == "x86_64")
            or (plat == "windows" and arch == "x64")),
            "Shadow metadata fixtures require native Linux x86_64 or Windows x64")
    end)
end

target("egp-forward-shadow-context")
    metadata_caller()
    add_files(path.join(fixtures, "forward_shadow_context_caller.cpp"))
    add_headerfiles(path.join(fixtures, "forward_shadow_context_cases.h"))
target_end()

target("egp-forward-shadow-owner-metadata")
    metadata_caller()
    add_defines("TOOLS_ENABLED")
    add_files(path.join(fixtures, "forward_shadow_owner_metadata.cpp"))
    add_headerfiles(path.join(headers, "egp_shadow_private_proof.h"))
target_end()
