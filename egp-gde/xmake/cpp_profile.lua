import("core.project.config")

function arguments(workspace, name, action)
    local layout=import("layout", {rootdir=path.join(workspace,"egp-tools/xmake")})
    local profile=name=="tutorial" and path.join(workspace,"egp-gde/xmake/profiles/tutorial.json") or
        path.join(workspace,"egp-gde/godot-cpp/test/build_profile.json")
    local args={path.join(workspace,"egp-gde/xmake/cpp_profile.py"),action,"--root",workspace,
        "--data-root",layout.generated_root(workspace,config.get("egp_generated_root")),
        "--name",name,"--profile",profile,"--plat",config.get("plat") or os.host(),
        "--arch",config.get("arch") or os.arch(),"--mode",config.get("mode") or "debug",
        "--precision",config.get("egp_precision") or "single"}
    if config.get("egp_api") then table.join2(args,{"--api",config.get("egp_api")})
    elseif config.get("egp_editor") then table.join2(args,{"--editor",config.get("egp_editor")}) end
    return args
end

function plan(workspace,name)
    import("core.base.json")
    return json.decode(os.iorunv(config.get("egp_python") or (os.host()=="windows" and "python" or "python3"),arguments(workspace,name,"plan")))
end

function generate(workspace,name)
    os.execv(config.get("egp_python") or (os.host()=="windows" and "python" or "python3"),arguments(workspace,name,"generate"))
end

function receipt(target,workspace,name)
    import("core.base.json")
    local args=arguments(workspace,name,"receipt")
    table.join2(args,{"--archive",target:targetfile()})
    local result=json.decode(os.iorunv(config.get("egp_python") or (os.host()=="windows" and "python" or "python3"),args))
    target:data_set("egp.cpp.profile",result)
    return result
end
