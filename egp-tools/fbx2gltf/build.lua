import("core.project.config")

function arguments(tool, action)
    local workspace=path.absolute(path.join(tool,"../.."))
    local layout=import("layout",{rootdir=path.join(workspace,"egp-tools/xmake")})
    local args={path.join(tool,"build.py"),action,"--workspace",workspace,
        "--data-root",layout.generated_root(workspace,config.get("egp_generated_root")),
        "--plat",config.get("plat") or os.host(),"--arch",config.get("arch") or os.arch(),
        "--mode",config.get("mode") or "release"}
    for _,field in ipairs({{"egp_engine_source","--engine"},{"egp_fbx_dependency_cache","--cache"},{"egp_fbx_install_prefix","--prefix"}}) do
        if config.get(field[1]) then table.join2(args,{field[2],config.get(field[1])}) end
    end
    return args
end

function plan(tool)
    local json=import("core.base.json")
    return json.decode(os.iorunv(config.get("egp_python") or (os.host()=="windows" and "python" or "python3"),arguments(tool,"plan")))
end

function execute(tool,action,extra)
    local args=arguments(tool,action)
    table.join2(args,extra or {})
    os.execv(config.get("egp_python") or (os.host()=="windows" and "python" or "python3"),args)
end

function location(target,p)
    target:set("targetdir",path.join(p.base,"bin"))
    -- xmake appends the target itself. Platform/arch/mode are already in p.base.
    target:set("objectdir",path.join(p.base,"o"))
    target:set("dependir",path.join(p.base,"d"))
    target:set("autogendir",path.join(p.base,"g"))
    target:data_set("egp.fbx.plan",p)
end

function compact_objects(target)
    local p=target:data("egp.fbx.plan")
    assert(p,"FBX location must be resolved before source batches")
    local identities={}
    -- Keep actual sourcefiles untouched. Like xmake's own unity rule, update
    -- its parallel object/dependency arrays before the native build graph runs.
    for _,batch in pairs(target:sourcebatches()) do
        if batch.objectfiles and batch.dependfiles then
            for i,source in ipairs(batch.sourcefiles) do
                local identity=path.relative(path.absolute(source),p.workspace):gsub("\\","/")
                local key=hash.strhash128(identity)
                assert(not identities[key] or identities[key]==identity,"FBX object-key collision: "..identity)
                identities[key]=identity
                local object=target:objectfile(path.join("s",key..path.extension(source)))
                batch.objectfiles[i]=object
                batch.dependfiles[i]=target:dependfile(object)
            end
        end
    end
    target:data_set("egp.fbx.object_sources",identities)
end
