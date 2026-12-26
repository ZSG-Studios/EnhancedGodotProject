import("core.project.config")
import("core.base.option")
local lane = os.scriptdir()
local workspace = path.directory(path.directory(path.directory(lane)))
local helper = path.join(lane, "metadata.py")

local function context(target)
    assert(target:plat() == "windows" or target:plat() == "linux",
           "Managed targets support Windows and Linux only")
    import("lib.detect.find_tool")
    local python = find_tool(config.get("egp_python") or (os.host() == "windows" and "python" or "python3"))
    local dotnet = find_tool("dotnet")
    assert(python and dotnet, "Managed targets require Python and .NET SDK 11; no tool installation is automatic")
    -- Admit the selected stable .NET 11 SDK/runtime before lease or producer work.
    os.iorunv(python.program, {path.join(lane, "dotnet_contract.py"), "--dotnet", dotnet.program, "--cwd", workspace})
    local prefix = config.get("egp_install_prefix")
    local layout = import("layout", {rootdir=path.join(workspace, "egp-tools/xmake")})
    local generated = layout.generated_root(workspace, config.get("egp_generated_root"))
    local lease = import("lease", {rootdir=lane})
    lease.acquire(workspace, generated, python.program)
    local out = path.join(generated, "build/xmake", target:plat(), target:arch(), config.get("mode"), "managed")
    -- Install-prefix contract is a scratch project root, with addons beneath it.
    return {python=python.program, dotnet=dotnet.program, out=out, generated=generated,
            jobs=tonumber(option.get("jobs")) or os.cpuinfo("ncpu"),
            engine=config.get("egp_engine_source") or path.join(workspace, "egp-engine"),
            prefix=path.join(layout.install_prefix(workspace, target:plat(), target:arch(), config.get("mode"), prefix, config.get("egp_generated_root")), "addons"),
            platform=target:plat() == "windows" and "windows" or "linuxbsd"}
end

-- Explicit supplied-native proof is admitted by metadata; never relabel it as baseline.
local function native_receipt_args(args, baseline)
    local receipt = config.get("egp_native_receipt")
    local digest = config.get("egp_native_receipt_sha256")
    if receipt or digest then
        assert(type(receipt) == "string" and #receipt > 0 and
               type(digest) == "string" and #digest == 64 and not digest:find("[^0-9a-f]"),
               "Supply egp_native_receipt and its exact lowercase SHA256 together")
        local absolute = path.absolute(receipt, workspace)
        assert(os.isfile(absolute), "Supplied native receipt is missing: " .. absolute)
        table.join2(args, {"--native-receipt", absolute, "--native-receipt-sha256", digest})
    elseif baseline and config.get("egp_editor") then
        table.insert(args, "--baseline")
    end
    return args
end

local function metadata(c, action, args, capture)
    local argv = {helper, action, "--root", workspace, "--data-root", c.generated, "--out", c.out}
    -- Place helper options before run's -- delimiter so they never reach the compiler.
    native_receipt_args(argv, action == "capture-editor" or action == "collect-sdk")
    table.join2(argv, args or {})
    if capture then return os.iorunv(c.python, argv) end
    os.execv(c.python, argv)
end

-- The package-cache arguments every restore-related metadata step takes: with egp_managed_offline the
-- hash-locked cache in egp_managed_package_source is the only third-party package source.
local function package_args()
    local args = {}
    local source = config.get("egp_managed_package_source")
    if source then
        for _, directory in ipairs(path.splitenv(source)) do
            table.join2(args, {"--package-source", path.absolute(directory, workspace)})
        end
    end
    if config.get("egp_managed_offline") then table.insert(args, "--offline") end
    return args
end

local function execute(c, phase, program, args, cwd)
    local stamp = os.date("%Y%m%dT%H%M%S") .. "-" .. tostring(math.random(100000, 999999))
    local log = path.join(c.out, "logs", stamp .. "-" .. phase .. ".log")
    local argv = {"--cwd", cwd or c.out, "--log", log, "--", program}
    table.join2(argv, args)
    c.last_log = log
    metadata(c, "run", argv)
    return log
end

local function build(c, phase, project, configuration, more)
    local args = {"build", project, "--nologo", "--disable-build-servers", "-m:" .. tostring(c.jobs),
                  "-c", configuration, "-p:UseSharedCompilation=false", "-p:NuGetAudit=false",
                  "-p:RestoreConfigFile=" .. path.join(c.out, "NuGet.Config")}
    if config.get("egp_no_restore") then table.insert(args, "--no-restore") end
    if config.get("egp_rebuild") or phase == "litenet-transport" then table.insert(args, "--no-incremental") end
    table.join2(args, more or {})
    if config.get("egp_managed_friflo_input") == "qualified-export" and
       (phase == "friflo-adapter" or phase == "friflo-upstream-rebuild" or phase == "assembly-inspector") then
        table.insert(args, "-p:RestoreSources=" .. path.join(c.out, "feed"))
    end
    execute(c, phase, c.dotnet, args)
end

local function editor(target, c)
    local supplied = config.get("egp_editor")
    if supplied then return path.absolute(supplied, workspace) end
    local native = target:dep("egp-engine")
    assert(native and native:targetfile(), "egp-engine must expose its native editor targetfile(), or pass --egp_editor")
    return native:targetfile()
end


function glue(target)
        import("core.base.json")
        local c = context(target)
        c.editor = editor(target, c)
        if not config.get("egp_editor") then
            c.engine = target:dep("egp-engine"):data("egp.engine.source") or c.engine
        end
        assert(os.isfile(c.editor), "Matching native editor is missing: " .. c.editor)
        local capture_args = {"--editor", c.editor}
        local captured = json.decode(metadata(c, "capture-editor", capture_args, true))
        c.editor = captured.editor
        local data = json.decode(metadata(c, "prepare-sdk", {"--engine", c.engine, "--editor", c.editor}, true))
        metadata(c, "nuget", package_args())
        if data.glue_required then
            metadata(c, "reset-glue")
            execute(c, "mono-glue", c.editor, {"--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy", "--generate-mono-glue",
                path.join(c.out, "source/modules/mono/glue")})
            metadata(c, "mark-glue", {"--editor", c.editor})
        end
        target:data_set("egp.managed.editor", c.editor)
        target:data_set("egp.managed.out", c.out)
end

function sdk(target)
        local c = context(target)
        c.editor = target:dep("egp-engine-glue"):data("egp.managed.editor")
        local mono = path.join(c.out, "source/modules/mono")
        local sdkroot = path.join(c.out, "sdk/GodotSharp")
        local common = {"-p:GodotFloat64=" .. (config.get("egp_precision") == "double" and "true" or "false")}
        for _, config in ipairs({"Debug", "Release"}) do
            local args = table.join(common, {"-p:PackageOutputPath=" .. path.join(c.out, "packages", config) .. path.sep()})
            build(c, "api-" .. config, path.join(mono, "glue/GodotSharp/GodotSharpEditor/GodotSharpEditor.csproj"), config, args)
            build(c, "plugins-" .. config, path.join(mono, "glue/GodotSharp/GodotPlugins/GodotPlugins.csproj"), config, args)
            metadata(c, "collect-api", {"--configuration", config})
        end
        local args = table.join(common, {"-p:PackageOutputPath=" .. path.join(c.out, "packages/Release") .. path.sep(),
            "-p:GodotOutputDataDir=" .. sdkroot, "-p:GodotApiAssembliesDir=" .. path.join(sdkroot, "Api/Debug"),
            "-p:SolutionDir=" .. path.join(mono, "editor/GodotTools") .. path.sep(), "-p:GodotPlatform=" .. c.platform})
        build(c, "GodotTools", path.join(mono, "editor/GodotTools/GodotTools/GodotTools.csproj"), "Release", args)
        local cli_project = path.join(mono, "editor/GodotTools/GodotTools.IdeMessaging.CLI/GodotTools.IdeMessaging.CLI.csproj")
        if target:plat() == "windows" then
            -- Metadata validates/collects this complete RID-specific publish closure.
            local cli_publish = path.join(c.out, "cli-publish/win-x64")
            local publish = {"publish", cli_project, "--nologo", "--disable-build-servers", "-m:" .. tostring(c.jobs),
                "-c", "Release", "--runtime", "win-x64", "--self-contained", "false", "-p:UseAppHost=true",
                "-p:UseSharedCompilation=false", "-p:NuGetAudit=false",
                "-p:RestoreConfigFile=" .. path.join(c.out, "NuGet.Config"), "--output", cli_publish}
            table.join2(publish, args)
            if config.get("egp_no_restore") then table.insert(publish, "--no-restore") end
            if config.get("egp_rebuild") then table.insert(publish, "-p:NoIncremental=true") end
            execute(c, "GodotTools.IdeMessaging.CLI-publish-win-x64", c.dotnet, publish)
            assert(os.isfile(path.join(cli_publish, "GodotTools.IdeMessaging.CLI.exe")),
                   "Windows IDE CLI publish must produce its genuine apphost")
        else
            build(c, "GodotTools.IdeMessaging.CLI", cli_project, "Release", args)
        end
        if target:plat() == "windows" then
            build(c, "OpenVisualStudio", path.join(mono, "editor/GodotTools/GodotTools.OpenVisualStudio/GodotTools.OpenVisualStudio.csproj"), "Release", args)
        end
        for _, name in ipairs({"Godot.NET.Sdk", "Godot.SourceGenerators"}) do
            build(c, name, path.join(mono, "editor/Godot.NET.Sdk", name, name .. ".csproj"), "Release", args)
        end
        local final = {"--editor", c.editor}
        metadata(c, "collect-sdk", final)
        if config.get("egp_managed_baseline") then
            metadata(c, "compare", {"--baseline-path", path.absolute(config.get("egp_managed_baseline"), workspace)})
        end
        target:data_set("egp.managed.out", c.out)
        target:data_set("egp.managed.feed", path.join(c.out, "feed"))
        target:data_set("egp.managed.editor", c.editor)
end

function project(target)
        import("core.base.json")
        local c = context(target)
        local runtime_editor = config.get("egp_editor")
        assert(runtime_editor or not config.get("egp_managed_bundle_receipt"),
               "Bundle reuse requires the matching explicit egp_editor")
        if runtime_editor then
            runtime_editor = path.absolute(runtime_editor, workspace)
        else
            local bundle = target:dep("egp-editor"):data("egp.editor.bundle")
            assert(bundle and bundle.editor, "egp-editor must publish the matching editor bundle receipt")
            runtime_editor = bundle.editor
        end
        assert(os.isfile(runtime_editor), "Matching bundled runtime editor is missing: " .. runtime_editor)
        local args = {}
        if config.get("egp_project") then
            args = {"--project", path.absolute(config.get("egp_project"), workspace), "--prefix", c.prefix}
        end
        local sdk_receipt = config.get("egp_managed_bundle_receipt")
        if sdk_receipt then
            local bundled = json.decode(metadata(c, "prepare-bundled-sdk",
                table.join({"--bundle-receipt", path.absolute(sdk_receipt, workspace), "--editor", runtime_editor}, package_args()), true))
            c.out = bundled.out
        end
        target:data_set("egp.managed.consumer_out", c.out)
        local prepared = json.decode(metadata(c, "prepare-consumer", args, true))
        build(c, "consumer", prepared.project_file, "Debug")
        table.join2(args, {"--consumer", prepared.scratch_project})
        table.join2(args, {"--editor", runtime_editor})
        metadata(c, "check-consumer", args)
        target:data_set("egp.managed.editor", runtime_editor)
        target:data_set("egp.managed.consumer_receipt", prepared.receipt)
        print("Consumer receipt: " .. prepared.receipt)
end

function project_import(target)
        local policy = import("import_policy", {rootdir=lane})
        policy.check(target:plat(), os.host(), config.get("egp_managed_import_scheduled_runner"))
        import("core.base.json")
        local c = context(target)
        local native = target:dep("egp-project"):data("egp.managed.editor")
        c.out = target:dep("egp-project"):data("egp.managed.consumer_out")
        local receipt_path = target:dep("egp-project"):data("egp.managed.consumer_receipt")
        local receipt = json.loadfile(receipt_path)
        metadata(c, "prepare-import", {"--consumer", receipt.scratch_project})
        local log = execute(c, "project-import", native, {"--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy", "--path", receipt.runtime_project, "--import"})
        metadata(c, "mark-project-import", {"--editor", native, "--import-log", log, "--consumer", receipt.scratch_project})
        print("Imported consumer receipt: " .. receipt_path)
end

function csgen(target)
        local c = context(target)
        metadata(c, "prepare-tool")
        metadata(c, "nuget", package_args())
        build(c, "csgen", path.join(c.out, "tools/gde-csgen/gde-csgen.csproj"), "Release",
              {"--artifacts-path", path.join(c.out, "csgen-intermediates"), "-o", path.join(c.out, "csgen")})
        target:data_set("egp.managed.csgen", path.join(c.out, "csgen/gde-csgen.dll"))
        print("C# generator: " .. path.join(c.out, "csgen/gde-csgen.dll"))
end

function source_generator_tests(target)
        assert((os.host() == "linux" and target:plat() == "linux") or
               (os.host() == "windows" and target:plat() == "windows"),
               "SDK source-generator tests require a matching native host/target")
        import("lib.detect.find_tool")
        local python = find_tool(config.get("egp_python") or (os.host() == "windows" and "python" or "python3"))
        assert(python, "SDK test runner eligibility requires Python")
        local eligibility = {path.join(lane, "runner_eligibility.py"), "--platform", target:plat()}
        local expected = os.getenv("EGP_SDK_TEST_EXPECTED_HOST")
        if expected then table.join2(eligibility, {"--expected-host", expected}) end
        -- Check the actual OS server role before preparing or starting testhost.
        os.execv(python.program, eligibility)
        local c = context(target)
        local configuration = config.get("mode") == "release" and "Release" or "Debug"
        local tests = path.join(c.out, "source-generator-tests", configuration)
        local project = path.join(c.out, "source/modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators.Tests/Godot.SourceGenerators.Tests.csproj")
        metadata(c, "prepare-tests", {"--configuration", configuration})
        build(c, "source-generator-tests-build", project, configuration,
              {"--artifacts-path", path.join(tests, "artifacts"),
               "-p:PackageOutputPath=" .. path.join(tests, "packages") .. path.sep()})
        metadata(c, "qualify-test-packages", {"--configuration", configuration})
        local failure
        try { function() execute(c, "source-generator-tests", c.dotnet,
            {"test", project, "-c", configuration, "--no-build", "--no-restore", "--nologo", "-m:" .. tostring(c.jobs),
             "--artifacts-path", path.join(tests, "artifacts"),
             "--results-directory", path.join(tests, "results"),
             "--logger", "trx;LogFileName=source-generators.trx"}) end,
             catch { function(errors) failure = errors end } }
        metadata(c, "collect-tests", {"--configuration", configuration, "--log", c.last_log})
        assert(not failure, failure)
end

function addon(target, module)
            local c = context(target)
            local configuration = config.get("mode") == "release" and "Release" or "Debug"
            local input = config.get("egp_managed_friflo_input") or "checkout"
            local friflo_args = {"--friflo-input", input}
            if input == "qualified-export" then
                for _, field in ipairs({{"egp_managed_friflo_export", "--friflo-export"},
                    {"egp_managed_friflo_receipt_sha256", "--friflo-receipt-sha256"},
                    {"egp_managed_friflo_archive_sha256", "--friflo-archive-sha256"}}) do
                    local value = config.get(field[1])
                    assert(value, "qualified-export requires " .. field[1])
                    table.join2(friflo_args, {field[2], value})
                end
            end
            metadata(c, "prepare-addon", table.join({"--module", module}, friflo_args))
            if input == "qualified-export" then
                -- Offline restore reads only <managed>/feed: stage the hash-pinned third-party inputs first.
                metadata(c, "seed-packages", package_args())
            end
            local src = path.join(c.out, "addon-source", module)
            local dest = path.join(c.out, "addon-build", module)
            local args = {"--artifacts-path", path.join(c.out, "addon-intermediates", module), "-o", dest}
            if module == "litenet" then
                -- One deterministic transport for both prefixes. The published package predates the socket fix.
                local transport = path.join(c.out, "addon-source", "litenet-transport")
                local runtime = path.join(c.out, "addon-build", "litenet-transport")
                build(c, "litenet-transport", path.join(transport, "LiteNetLib", "LiteNetLib.csproj"),
                    "Release", {"-p:TargetFrameworks=net11.0", "-p:GeneratePackageOnBuild=false",
                        "-p:DebugType=none", "-p:Deterministic=true", "-p:PathMap=" .. transport .. "=/litenetlib",
                        "-p:EnableSourceControlManagerQueries=false",
                        "--artifacts-path", path.join(c.out, "addon-intermediates", "litenet-transport"), "-o", runtime})
                table.insert(args, "-p:LiteNetLibAssembly=" .. path.join(runtime, "LiteNetLib.dll"))
                build(c, module, path.join(src, "GodotLiteNet.csproj"), configuration, args)
                -- install-addon takes LiteEntitySystem.dll from this build of the patched pinned sources,
                -- not the package's. It is always the release build, as the package's is, and carries no
                -- paths: the one addon zip needs the same bytes from the debug and the release prefix.
                local vendor = path.join(c.out, "addon-source", "litenet-entity-system")
                build(c, "litenet-entity-system",
                    path.join(vendor, "LiteEntitySystem", "LiteEntitySystem.csproj"),
                    "Release", {"-p:TargetFrameworks=net11.0", "-p:GeneratePackageOnBuild=false", "-p:DebugType=none",
                        "-p:PathMap=" .. vendor .. "=/litenet", "-p:EnableSourceControlManagerQueries=false",
                        "--artifacts-path", path.join(c.out, "addon-intermediates", "litenet-entity-system"),
                        "-o", path.join(c.out, "addon-build", "litenet-entity-system")})
            elseif module == "friflo-ecs" then
                local publish = {"publish", path.join(src, "upstream-patched/src/ECS/Friflo.Engine.ECS.csproj"), "-m:" .. tostring(c.jobs), "-c", configuration,
                    "-f", "net11.0", "-p:TargetFrameworks=net11.0", "-p:ContinuousIntegrationBuild=true",
                    "--artifacts-path", path.join(c.out, "addon-intermediates", module, "upstream"),
                    "-p:BaseIntermediateOutputPath=" .. path.join(c.out, "addon-intermediates", module, "upstream/obj") .. path.sep(),
                    "-o", path.join(dest, "upstream"), "--disable-build-servers", "-p:UseSharedCompilation=false",
                    "-p:RestoreConfigFile=" .. path.join(c.out, "NuGet.Config")}
                if config.get("egp_no_restore") then table.insert(publish, "--no-restore") end
                if config.get("egp_rebuild") then
                    build(c, "friflo-upstream-rebuild", path.join(src, "upstream-patched/src/ECS/Friflo.Engine.ECS.csproj"), configuration,
                        {"-f", "net11.0", "-p:TargetFrameworks=net11.0", "--artifacts-path",
                         path.join(c.out, "addon-intermediates", module, "upstream"),
                         "-p:BaseIntermediateOutputPath=" .. path.join(c.out, "addon-intermediates", module, "upstream/obj") .. path.sep(),
                         "-o", path.join(dest, "upstream")})
                end
                if input == "qualified-export" then
                    table.join2(publish, {"-p:RestoreSources=" .. path.join(c.out, "feed"), "-p:NuGetAudit=false"})
                end
                execute(c, "friflo-upstream", c.dotnet, publish)
                if input ~= "checkout" then metadata(c, "verify-friflo", friflo_args) end
                build(c, "friflo-adapter", path.join(src, "adapter/GodotFrifloEcs.csproj"), configuration,
                    {"--artifacts-path", path.join(c.out, "addon-intermediates", module, "adapter"),
                     "-o", path.join(dest, "adapter"), "-p:FrifloEcsAssemblyPath=" .. path.join(dest, "upstream/Friflo.Engine.ECS.dll")})
                metadata(c, "prepare-inspector")
                build(c, "assembly-inspector", path.join(c.out, "tools/inspector/inspector.csproj"), "Release",
                    {"-o", path.join(c.out, "tools/inspector/bin")})
                local identity = {path.join(c.out, "tools/inspector/bin/inspector.dll"), path.join(dest, "identities.json")}
                for _, name in ipairs({"Friflo.Engine.ECS", "Friflo.Json.Burst", "Friflo.Json.Fliox", "Friflo.Json.Fliox.Annotation"}) do
                    table.insert(identity, path.join(dest, "upstream", name .. ".dll"))
                end
                table.insert(identity, path.join(dest, "adapter/GodotFrifloEcs.dll"))
                execute(c, "assembly-identities", c.dotnet, identity)
                if input ~= "checkout" then metadata(c, "verify-friflo", friflo_args) end
            else
                table.join2(args, {"-p:InstallFrifloAddon=false", "-p:FrifloEcsAddonPath=" .. path.join(c.prefix, "gde_friflo_ecs"),
                    "-p:LiteNetAddonPath=" .. path.join(c.prefix, "gde_litenet")})
                build(c, module, path.join(src, "FrifloLiteNet.csproj"), configuration, args)
            end
            metadata(c, "install-addon", table.join({"--module", module, "--prefix", c.prefix, "--configuration", configuration}, friflo_args))
            target:data_set("egp.managed.addons", c.prefix)
end
