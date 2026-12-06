-- Vendor-owned native build systems are intentionally retained behind this lane.
local vendor_root = os.scriptdir()
local workspace_root = path.absolute(path.join(vendor_root, "../../.."))
for _, name in ipairs({"box2d", "box3d", "opus", "glaze", "fastnoise2", "gpui", "duckdb"}) do
    target("egp-vendor-" .. name)
        set_kind("phony")
        set_default(false)
        -- Installed headers/libraries must exist before dependent source jobs.
        set_policy("build.fence", true)
        set_values("egp.vendor.id", name)
        on_load(function (target)
            -- Consumers may call adapter.plan/build with explicit options instead.
            -- Avoid inspecting source/tools at root configure time: resolve paths only
            -- when a consumer requests them or this target actually builds.
            target:data_set("egp.vendor.root", vendor_root)
            target:data_set("egp.workspace.root", workspace_root)
        end)
        on_build(function (target)
            local adapter = import("adapter", {rootdir = vendor_root})
            local opt = adapter.options(target)
            local prefix = adapter.build(name, opt)
            target:data_set("egp.vendor.prefix", prefix)
        end)
    target_end()
end
