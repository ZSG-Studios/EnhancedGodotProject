-- Execute the real target declaration with controlled DSL/validation doubles.
-- No xmake graph, producer callback or subprocess is launched.
local function scenario(prebuilt, explicit_editor, invalid)
    local config = {mode = "release", egp_precision = "single"}
    if explicit_editor then config.egp_editor = "/qualified/editor" end
    if prebuilt then
        config.egp_bindings_prebuilt_inputs = "/qualified/prebuilt.json"
        config.egp_bindings_prebuilt_inputs_sha256 = string.rep("a", 64)
    end
    local dependencies, callbacks, data, commands = {}, {}, {}, {}
    local validation_count = 0
    local env = setmetatable({}, {__index = _G})
    local function noop() end
    for _, name in ipairs({"set_allowedplats", "includes", "set_kind", "set_default", "set_showmenu", "option", "option_end", "target_end"}) do env[name] = noop end
    local selected
    env.target = function(name) selected = name end
    env.add_deps = function(...)
        if selected == "egp-addon-bindings" then for _, name in ipairs({...}) do table.insert(dependencies, name) end end
    end
    env.on_load = function(fn) if selected == "egp-addon-bindings" then callbacks.load = fn end end
    env.on_build = function(fn) if selected == "egp-addon-bindings" then callbacks.build = fn end end
    env.get_config = function(name) return config[name] end
    env.is_host = function() return false end
    env.path = {directory = function(p) return p:match("^(.*)/[^/]+$") end,
        join = function(...) return table.concat({...}, "/") end}
    env.os = {scriptdir = function() return "/source/egp-gde" end,
        isfile = function() return true end, execv = function(program, argv) table.insert(commands, {program, argv}) end}
    env.import = function(name)
        if name == "layout" then return {install_prefix = function() return "/source/.egp-data/install" end} end
        assert(name == "bindings_prebuilt")
        return {validate = function()
            validation_count = validation_count + 1
            assert(not invalid, "controlled invalid pinned manifest")
            return {manifest = {path = config.egp_bindings_prebuilt_inputs, sha256 = config.egp_bindings_prebuilt_inputs_sha256},
                editor = {path = "/qualified/editor"}, generator = "/qualified/gde-csgen.dll"}
        end}
    end
    local target = {plat = function() return "linux" end, arch = function() return "x86_64" end,
        data = function(_, key) return data[key] end, data_set = function(_, key, value) data[key] = value end,
        dep = function(_, name)
            return {data = function(_, key)
                if name == "egp-editor" then assert(key == "egp.editor.bundle"); return {editor = "/qualified/editor"} end
                assert(name == "egp-managed-csgen" and key == "egp.managed.csgen")
                return "/qualified/gde-csgen.dll"
            end}
        end}
    assert(loadfile("xmake.lua", "t", env))()
    local ok = pcall(callbacks.load, target)
    if invalid then
        assert(not ok and #commands == 0 and validation_count == 1)
        return
    end
    assert(ok)
    if prebuilt then
        assert(#dependencies == 0 and validation_count == 1)
    else
        assert(dependencies[1] == "egp-base-native" and dependencies[2] == "egp-managed-csgen")
        assert(#dependencies == (explicit_editor and 2 or 3))
        if not explicit_editor then assert(dependencies[3] == "egp-editor") end
        assert(validation_count == 0)
    end
    callbacks.build(target)
    assert(#commands == 1)
    local argv = commands[1][2]
    assert(argv[1] == "/source/egp-gde/xmake/bindings.py")
    local arguments = {}
    for i = 2, #argv, 2 do arguments[argv[i]] = argv[i+1] end
    assert(arguments["--mode"] == "release" and arguments["--platform"] == "linux")
    if prebuilt then
        assert(arguments["--prebuilt-inputs"] == config.egp_bindings_prebuilt_inputs)
        assert(arguments["--prebuilt-sha256"] == config.egp_bindings_prebuilt_inputs_sha256)
        assert(not arguments["--output"]:find("/install/", 1, true))
    else
        assert(arguments["--prebuilt-inputs"] == nil)
        assert(arguments["--output"] == "/source/.egp-data/install/addons/gde_shared/csharp/GdeGenerated.cs")
    end
end

scenario(false, false, false)
scenario(false, true, false)
scenario(true, false, false)
scenario(true, true, false)
scenario(true, false, true)
print("PASS5 real target-declaration controls; DSL/validation doubles, no producer/subprocess")
