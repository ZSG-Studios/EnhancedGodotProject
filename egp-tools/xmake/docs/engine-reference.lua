-- Existing XML generator and external Doxygen; no authored Make invocation.
local workspace=path.absolute(path.join(os.scriptdir(),"../../.."))
for _, key in ipairs({"egp_engine_doc_data_root","egp_engine_doc_output","egp_engine_doc_language","egp_engine_doc_options","egp_engine_doc_inputs","egp_engine_doxygen_inputs","egp_engine_doxygen"}) do
    option(key)
        set_showmenu(true)
        set_description("Engine reference adapter input: "..key)
    option_end()
end
for _, action in ipairs({"rst","xml-check","doxygen","rstjs"}) do
    target("egp-engine-doc-"..action)
        set_kind("phony")
        set_default(false)
        set_group("ecosystem")
        on_build(function (target)
            local data=get_config("egp_engine_doc_data_root") or get_config("egp_generated_root") or path.join(workspace,".egp-data")
            local argv={path.join(workspace,"egp-tools/xmake/docs/engine-reference.py"),action,"--workspace",workspace,"--data-root",data,"--platform",target:plat(),"--arch",target:arch(),"--mode",get_config("mode") or "debug"}
            for _, item in ipairs({{"egp_engine_doc_output","--output"},{"egp_engine_doc_language","--language"},{"egp_engine_doc_options","--options"},{"egp_engine_doc_inputs","--inputs-json"},{"egp_engine_doxygen_inputs","--doxygen-inputs-json"},{"egp_engine_doxygen","--doxygen"}}) do
                local value=get_config(item[1])
                if value then table.insert(argv,item[2].."="..value) end
            end
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),argv)
        end)
    target_end()
end
