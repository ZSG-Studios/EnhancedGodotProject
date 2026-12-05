-- Explicit scenario/QC controllers; no engine, SDK or addon build dependencies.
set_project("egp-canonical-scenario-controller")
option("egp_matrix_request")
 set_showmenu(true)
 set_description("Absolute receipt-bound scenario/QC request under workspace .egp-data")
option_end()
local root=path.absolute(path.join(os.scriptdir(),"../../.."))
for _, action in ipairs({"run","qc"}) do
 local selected=action
 target(selected=="run" and "egp-scenario-matrix" or "egp-scenario-matrix-qc")
  set_kind("phony")
  set_default(false)
  on_build(function()
   local config=import("core.project.config")
   local request=config.get("egp_matrix_request")
   assert(request,"Set explicit --egp_matrix_request")
   os.execv("python3",{path.join(root,"egp-tools/xmake/validation/matrix.py"),selected,"--root",root,"--request",request})
  end)
 target_end()
end
