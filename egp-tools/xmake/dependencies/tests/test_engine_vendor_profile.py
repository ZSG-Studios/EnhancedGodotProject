#!/usr/bin/env python3
"""Exercise actual Lua vendor/profile recipes without invoking any compiler.

Run on the build host. --vendor-file accepts the frozen predecessor for a negative
control; all other inputs come from the named frozen --workspace.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HARNESS = r'''
function main(workspace, helper_root, fixture_root, receipt)
    local json = import("core.base.json")
    local config = import("core.project.config")
    local vendor = import("vendor", {rootdir=helper_root})
    local p = {workspace=workspace,original=fixture_root,source=fixture_root}
    -- Source-content-independent graph check. Placeholders satisfy only file
    -- existence contracts; they do not represent qualified authored inputs.
    local lists=json.loadfile(path.join(workspace,"egp-tools/xmake/dependencies/engine-lists.json"))
    for _,name in ipairs({"harfbuzz","icu4c"}) do
        for _,file in ipairs(lists.groups[name].windows_link_sources) do
            local target=path.join(fixture_root,"thirdparty",name,file)
            os.mkdir(path.directory(target)); io.writefile(target,"")
        end
    end
    local rows = {}
    -- Repeat editor after template to catch cache contamination in both directions.
    for _,plat in ipairs({"linux","windows"}) do
        for _,entry in ipairs({{"editor","debug"},{"template_debug","debug"},{"editor","debug"},
                               {"editor","release"},{"template_release","release"},{"editor","release"}}) do
            local profile, mode = entry[1], entry[2]
            config.set("egp_engine_target",profile)
            config.set("egp_graphics","vulkan")
            local groups = vendor.groups(p,plat,"x86_64",mode)
            local editor = profile=="editor"
            local encoders = 0
            for _,file in ipairs(groups["basis-universal"].files) do
                if file:gsub("\\","/"):find("/encoder/",1,true) then encoders=encoders+1 end
            end
            assert(encoders==(editor and 21 or 0),plat.."/"..profile..": unexpected Basis encoder count "..encoders)
            assert(#groups["basis-universal"].files==(editor and 22 or 1),"Basis transcoder missing or extra template sources")
            assert(table.contains(groups.astcenc.defines,"ASTCENC_DECOMPRESS_ONLY")==not editor,"ASTC profile mode mismatch")
            assert(table.contains(groups.libktx.defines,"MINIZ_HEADER_FILE_ONLY")==editor,"libktx editor option mismatch")
            assert(not table.contains(groups.libktx.defines,"LIBKTX"),"Vulkan profile fell back to non-Vulkan libktx options")
            -- Validate selected membership/SDL completeness against placeholders.
            for _,group in pairs(groups) do
                for _,file in ipairs(group.files) do
                    os.mkdir(path.directory(file)); io.writefile(file,"")
                end
            end
            vendor.validate(p,plat,"x86_64",mode)
            table.insert(rows,{platform=plat,profile=profile,mode=mode,basis_encoders=encoders,basis_sources=#groups["basis-universal"].files,fixture_source_existence_validated=true})
        end
    end
    json.savefile(receipt,{status="passed",rows=rows,scope="actual recipe selection, synthetic placeholder existence and SDL metadata membership; no authored-byte/compile/link/runtime claim"})
end
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--vendor-file", type=Path)
    parser.add_argument("--xmake", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    vendor = (args.vendor_file or workspace / "egp-engine/xmake/vendor.lua").resolve()
    helpers = workspace / "egp-engine/xmake"
    with tempfile.TemporaryDirectory(prefix="egp-vendor-profile-") as temp:
        root = Path(temp)
        for name in ("graph.lua", "paths.lua", "target_profiles.json", "required-sources.json"):
            shutil.copy2(helpers / name, root / name)
        shutil.copy2(vendor, root / "vendor.lua")
        harness = root / "profile_check.lua"
        harness.write_text(HARNESS, encoding="utf-8")
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([args.xmake, "lua", str(harness), str(workspace), str(root), str(root / "fixture-inputs"), str(args.receipt.resolve())], check=True, cwd=workspace)
    data = json.loads(args.receipt.read_text(encoding="utf-8"))
    assert len(data["rows"]) == 12
    data["vendor_source"] = str(vendor)
    data["vendor_sha256"] = hashlib.sha256(vendor.read_bytes()).hexdigest()
    data["test_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.receipt.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("PASS: 12 actual Lua profile selections, fixture validation, and cache controls")


if __name__ == "__main__":
    main()
