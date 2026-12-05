#!/usr/bin/env bash
# Select the shared xmake ecosystem graph; no package installs or server fallback.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P)"
mode=${1:-build}
case "$mode" in build|watch|serve) ;; *) echo 'Expected build, watch or serve.' >&2; exit 2;; esac
xmake_tool=${EGP_XMAKE_EXECUTABLE:-}
if [[ -z $xmake_tool ]] && command -v xmake >/dev/null 2>&1; then xmake_tool=$(command -v xmake); fi
if [[ -z $xmake_tool && -f "$root/.egp-data/cache/xmake/tool/receipt.json" ]]; then
  xmake_tool=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["executable"])' "$root/.egp-data/cache/xmake/tool/receipt.json")
fi
[[ -x $xmake_tool ]] || { echo 'Set EGP_XMAKE_EXECUTABLE to the isolated host xmake client.' >&2; exit 2; }
export XMAKE_CONFIGDIR="$root/.egp-data/cache/xmake/website-entrypoint"
export XMAKE_GLOBALDIR="$root/.egp-data/cache/xmake/website-entrypoint-global"
"$xmake_tool" f -P "$root" -F "$root/egp-tools/xmake/docs/ecosystem.lua" -m debug -y --egp_website_development=y
if [[ $mode == build ]]; then
  exec "$xmake_tool" build -P "$root" -F "$root/egp-tools/xmake/docs/ecosystem.lua" -j1 egp-website
fi
exec "$xmake_tool" run -P "$root" -F "$root/egp-tools/xmake/docs/ecosystem.lua" "egp-website-$mode"
