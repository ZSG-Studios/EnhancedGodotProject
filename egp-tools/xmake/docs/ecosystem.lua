-- External documentation/site compilers; first-party orchestration belongs here.
local workspace = path.normalize(path.absolute(path.join(os.scriptdir(), "../../..")))
for _, item in ipairs({
    {"egp_docs_source", "Sphinx source root (defaults to egp-docs)"},
    {"egp_website_source", "Jekyll source root (defaults to egp-website)"},
    {"egp_sphinx", "Explicit sphinx-build executable"},
    {"egp_bundle", "Explicit Bundler executable"},
    {"egp_minify", "Explicit production minify/gominify executable"}
}) do
    option(item[1])
        set_showmenu(true)
        set_description(item[2])
    option_end()
end
option("egp_docs_builder")
    set_showmenu(true)
    set_default("html")
    set_description("Sphinx builder; no Make orchestration")
option_end()
option("egp_docs_werror")
    set_showmenu(true)
    set_default(false)
    set_description("Treat Sphinx warnings as errors")
option_end()

for _, key in ipairs({"egp_docs_output", "egp_docs_options", "egp_docs_files", "egp_docs_paper"}) do
    option(key)
        set_showmenu(true)
        set_description("Sphinx Make-mode equivalent: " .. key)
    option_end()
end

target("egp-docs")
    set_kind("phony")
    set_default(false)
    set_group("ecosystem")
    on_build(function (target)
        import("lib.detect.find_tool")
        local layout = import("layout", {rootdir=path.join(workspace, "egp-tools/xmake")})
        local generated = layout.generated_root(workspace, get_config("egp_generated_root"))
        local source = get_config("egp_docs_source")
        if source then source = path.absolute(source, workspace)
        elseif os.getenv("SPHINXSOURCEDIR") then source = path.absolute(os.getenv("SPHINXSOURCEDIR"), path.join(workspace, "egp-docs"))
        else source = path.join(workspace, "egp-docs") end
        assert(os.isfile(path.join(source, "conf.py")), "Sphinx source requires conf.py: " .. source)
        assert(os.isfile(path.join(source, "requirements.txt")), "Preserve the Sphinx requirements manifest: " .. source)
        local compiler = get_config("egp_sphinx")
        local prefix = {}
        if not compiler then
            prefix = os.argv(os.getenv("SPHINXBUILD") or "sphinx-build")
            compiler = table.remove(prefix, 1)
        end
        local tool = find_tool(compiler, {program = compiler})
        assert(tool, "Sphinx is unavailable; provision existing requirements in an isolated environment and set --egp_sphinx")
        local builder = get_config("egp_docs_builder") or "html"
        assert(builder:match("^[%w_-]+$"), "Invalid Sphinx builder")
        local output = get_config("egp_docs_output") or os.getenv("SPHINXBUILDDIR") or
            path.join(generated, "build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", "docs")
        output = path.normalize(path.absolute(output, workspace))
        local relative = path.relative(output, generated):gsub("\\", "/")
        assert(relative ~= ".." and relative:sub(1,3) ~= "../" and not path.is_absolute(relative), "Sphinx output must remain under selected generated .egp-data")
        local cache = path.join(generated, "cache/xmake/docs", target:plat(), target:arch(), get_config("mode") or "debug")
        os.mkdir(output, cache)
        -- Sphinx owns its Make-mode builders, including generated LaTeX tools;
        -- no authored Makefile or batch orchestration is invoked.
        local argv = table.join(prefix, {"-M", builder, source, output, "-j", "1", "-d", path.join(cache, "doctrees", builder)})
        if get_config("egp_docs_werror") then table.insert(argv, "-W") end
        local paper = get_config("egp_docs_paper") or os.getenv("SPHINXPAPER")
        if paper and #paper > 0 then
            assert(paper == "a4" or paper == "letter", "Sphinx paper must be a4 or letter")
            table.join2(argv, {"-D", "latex_elements.papersize=" .. paper .. "paper"})
        end
        if builder == "gettext" then table.join2(argv, {"-t", "i18n"}) end
        for _, options in ipairs({get_config("egp_docs_options") or os.getenv("SPHINXOPTS") or "", os.getenv("O") or "", get_config("egp_docs_files") or os.getenv("FILELIST") or ""}) do
            table.join2(argv, os.argv(options) or {})
        end
        for index, arg in ipairs(argv) do
            if arg == "-d" or arg == "--doctree-dir" or arg == "-w" or arg == "--warning-file" then
                local destination = path.normalize(path.absolute(assert(argv[index+1], "Sphinx output option requires a path"), source))
                local rel = path.relative(destination, generated):gsub("\\", "/")
                assert(rel ~= ".." and rel:sub(1,3) ~= "../" and not path.is_absolute(rel), "Sphinx cache/warnings must stay under .egp-data")
            end
        end
        os.execv(tool.program, argv, {curdir = source, envs = {XDG_CACHE_HOME = cache, PYTHONDONTWRITEBYTECODE = "1"}})
    end)
target_end()

option("egp_website_development")
    set_showmenu(true)
    set_default(false)
    set_description("Include existing development configuration in a static build")
option_end()

target("egp-website")
    set_kind("phony")
    set_default(false)
    set_group("ecosystem")
    on_build(function (target)
        import("lib.detect.find_tool")
        local layout = import("layout", {rootdir=path.join(workspace, "egp-tools/xmake")})
        local generated = layout.generated_root(workspace, get_config("egp_generated_root"))
        local source = path.absolute(get_config("egp_website_source") or path.join(workspace, "egp-website"), workspace)
        for _, name in ipairs({"Gemfile", "Gemfile.lock", "_config.yml"}) do
            assert(os.isfile(path.join(source, name)), "Jekyll requires existing pinned input " .. path.join(source, name))
        end
        local tool = find_tool("bundle", {program = get_config("egp_bundle")})
        assert(tool, "Bundler is unavailable; provision the existing Gemfile.lock in an isolated environment, then set --egp_bundle. No automatic install or upgrade is performed.")
        local output = path.join(generated, "build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_website_development") and "website-development" or "website")
        local cache = path.join(generated, "cache/xmake/website", target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_website_development") and "development" or "production")
        os.mkdir(output, cache)
        local argv = {path.join(workspace, "egp-tools/xmake/docs/website.py"),
            "--source", source, "--output", output, "--cache", cache, "--bundle", tool.program}
        if get_config("egp_website_development") then
            table.insert(argv, "--development")
        else
            local minifier = find_tool("minify", {program = get_config("egp_minify")}) or find_tool("gominify")
            assert(minifier, "Production requires documented minify/gominify; no plugin bypass")
            table.join2(argv, {"--minify", minifier.program})
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)

    end)
target_end()

-- Preserve named development entrypoints without introducing a listener/watch job.
for _, mode in ipairs({"watch", "serve"}) do
    target("egp-website-" .. mode)
        set_kind("phony")
        set_default(false)
        on_run(function ()
            raise("Website " .. mode .. " requires a separately assigned runtime lane; current migration permits static builds only")
        end)
    target_end()
end

includes("example.lua")

includes("engine-reference.lua")
