-- Explicit -F entry point for the CPU-only shadow write record fixture.
set_project("egp-shadow-writes-cpu")
set_xmakever("3.0.0")
set_allowedplats("linux", "windows")
set_allowedmodes("debug", "release")
add_rules("mode.debug", "mode.release")

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local fixtures = path.join(root, "egp-validation/tests/rendering")
set_config("builddir", path.join(root, ".egp-data/build/forward-shadow-writes"))
set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")
set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")
set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")

target("egp-forward-shadow-writes")
    set_kind("binary")
    set_default(false)
    set_languages("cxx20")
    set_exceptions("cxx")
    add_files(path.join(fixtures, "forward_shadow_writes.cpp"))
    add_headerfiles(path.join(fixtures, "forward_shadow_writes_cases.h"),
                    path.join(fixtures, "forward_shadow_writes.h"),
                    path.join(fixtures, "forward_shadow_labels_cases.h"),
                    path.join(fixtures, "forward_shadow_labels.h"),
                    path.join(fixtures, "forward_shadow_transfer_cases.h"),
                    path.join(fixtures, "forward_shadow_transfer.h"),
                    path.join(fixtures, "forward_shadow_frame_cases.h"),
                    path.join(fixtures, "forward_shadow_frame.h"),
                    path.join(fixtures, "forward_shadow_coverage_cases.h"),
                    path.join(fixtures, "forward_shadow_coverage.h"),
                    path.join(fixtures, "forward_shadow_sample_sites_cases.h"),
                    path.join(fixtures, "forward_shadow_sample_sites.h"),
                    path.join(fixtures, "forward_shadow_prepass_cases.h"),
                    path.join(fixtures, "forward_shadow_prepass.h"),
                    path.join(fixtures, "forward_shadow_covered_frame_cases.h"),
                    path.join(fixtures, "forward_shadow_covered_frame.h"))
    if is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "linux" and arch == "x86_64")
            or (plat == "windows" and arch == "x64")),
            "Shadow write fixture requires native Linux x86_64 or Windows x64")
    end)
target_end()
