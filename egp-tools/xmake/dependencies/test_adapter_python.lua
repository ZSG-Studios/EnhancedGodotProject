-- Execute actual adapter callbacks with command doubles; no subprocess or graph.
function main()
    local sandbox = import("core.sandbox.sandbox", {anonymous=true})
    local source = path.absolute(os.getenv("EGP_ADAPTER_SOURCE") or "egp-tools/xmake/dependencies/adapter.lua")
    local checks = 0
    -- The adapter takes its warning flags from the engine's one source; this is the real module.
    local warnings = import("warnings", {rootdir=path.absolute("egp-engine/xmake"), anonymous=true})
    for _, host in ipairs({"linux", "windows"}) do
        for _, configured in ipairs({false, "/private/python", "/private/python with spaces"}) do
            local values = {mode="release", egp_precision="single"}
            if configured then values.egp_python = configured end
            local commands = {}
            -- Import only declares functions/captures its script directory.
            -- fork is the public sandbox API in the pinned xmake bundle; each
            -- real callback receives controlled builtin interfaces before use.
            local adapter = import(path.basename(source), {
                rootdir=path.directory(source), anonymous=true, nocache=true})
            local callbacks = {"arguments", "options", "plan", "build", "warning_flags"}
            local environments = {}
            for _, name in ipairs(callbacks) do
                local instance = sandbox.fork(adapter[name])
                environments[#environments+1] = instance._PUBLIC
            end
            for _, env in ipairs(environments) do
                env.path = {join=function(...) return table.concat({...}, "/") end,
                    absolute=function(p) return p end, normalize=function(p) return p end}
                env.os = {scriptdir=function() return "/source/egp-tools/xmake/dependencies" end,
                    programfile=function() return "/private/xmake" end, host=function() return host end,
                    arch=function() return "x86_64" end, cpuinfo=function() return 32 end,
                    iorunv=function(program, args) commands[#commands+1]={program,args}; return "plan" end,
                    vrunv=function(program, args) commands[#commands+1]={program,args} end}
                env.is_host=function(name) return name==host end
                env.table={insert=table.insert, join2=function(to, from) for _,v in ipairs(from) do to[#to+1]=v end end}
                env.import=function(name)
                    if name=="core.project.config" then env.config={get=function(k) return values[k] end}
                    elseif name=="core.base.option" then env.option={get=function() return nil end}
                    elseif name=="core.base.json" then env.json={decode=function(raw) assert(raw=="plan"); return {prefix="/isolated/install"} end}
                    elseif name=="warnings" then return warnings
                    elseif name=="layout" then return {generated_root=function(root) return root.."/.egp-data" end}
                    else raise("unexpected import "..name) end
                end
                for _, name in ipairs(callbacks) do env[name]=adapter[name] end
            end
            local target={data=function() return "/source" end,
                plat=function() return host end, arch=function() return "x86_64" end}
            local opt=adapter.options(target)
            assert(opt.python == (configured or nil), "configured interpreter must propagate")
            adapter.plan("box2d",opt)
            assert(adapter.build("box2d",opt)=="/isolated/install")
            local expected=configured or (host=="windows" and "python" or "python3")
            assert(#commands==3)
            for _,command in ipairs(commands) do assert(command[1]==expected, "vendor callback chose wrong interpreter") end
            opt.python="/caller/python"
            adapter.build("box2d",opt)
            assert(commands[4][1]=="/caller/python" and commands[5][1]=="/caller/python")
            local flags = warnings.lists(host)
            for _, command in ipairs(commands) do
                local passed = {}
                for _, argument in ipairs(command[2]) do passed[argument] = true end
                for lang, extra in pairs({c=flags.c, cxx=flags.cxx}) do
                    for _, list in ipairs({flags.c_and_cxx, extra}) do
                        for _, flag in ipairs(list) do
                            assert(passed["--warning-" .. lang .. "=" .. flag], host .. " vendor callback lost warning flag " .. flag)
                        end
                    end
                end
            end
            checks=checks+1
        end
    end
    print("PASS "..checks.." adapter interpreter scenarios; configured/default/explicit, Linux/Windows; no subprocess")
end
