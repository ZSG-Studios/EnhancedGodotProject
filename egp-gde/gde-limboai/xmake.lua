local workspace = path.absolute(path.join(os.scriptdir(), "../.."))
local data_root = get_config("egp_generated_root") or path.join(workspace, ".egp-data")
-- First-party native compilation; vendor recipes stay isolated.
egp_gde_addon("limboai", nil, "cxx17")

target("egp-addon-limboai")
    add_files("limboai/register_types.cpp")
    for _, folder in ipairs({"blackboard", "bt", "compat", "editor", "gdextension", "hsm", "util"}) do
        if #os.files(path.join(workspace, "egp-gde/gde-limboai/limboai", folder, "**.cpp")) > 0 then add_files("limboai/" .. folder .. "/**.cpp") end
    end
    add_includedirs("limboai", path.join(data_root, "build/xmake/$(plat)/$(arch)/$(mode)/gde/generated/limboai/util"))
    add_defines("LIMBOAI_GDEXTENSION")
    if not is_mode("release") then add_defines("TOOLS_ENABLED") end
target_end()
