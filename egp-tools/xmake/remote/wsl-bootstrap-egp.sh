#!/usr/bin/env bash
# EGP-owned toolchain bootstrap, not WSL provisioning. Run only on dev-server.
# Normalized authenticated DWP readiness receipt (hash supplied out of band):
# {"state":"READY_EGP_TOOLCHAIN","owner":"DWP-SECONDARY","distro":"DevBuild-Fedora-45",
#  "wsl_version":2,"fedora_release":"45","uid":1000,"user":"devbuild",
#  "provisioning_complete":true,"package_manager_idle":true}
# The caller retains the original provisioner's receipt/normalization provenance.
set -Eeuo pipefail
umask 022
readonly BASE=/srv/devbuild/egp
readonly XMAKE_VERSION=3.1.3 SDK_VERSION=11.0.100 RUNTIME_VERSION=11.0.0
readonly XMAKE_SHA256=7bafe5bfde5cd57bc961c4fd6fe1b8bc20b349ee02cdbc9b45d63f44daa621af
readonly DOTNET_SHA512=1bec9cca2ec689b1e80245b84f2b53c9441d1aa6daccf2ceb27490768bffa95954fa585bd275def31069d874d543d9ba9e6591fe9ade2dbd9f34ec5c0fd0050c
readonly XMAKE_URL=https://github.com/xmake-io/xmake/releases/download/v3.1.3/xmake-bundle-v3.1.3.linux.x86_64
readonly XMAKE_METADATA=https://api.github.com/repos/xmake-io/xmake/releases/tags/v3.1.3
readonly DOTNET_URL=https://builds.dotnet.microsoft.com/dotnet/Sdk/11.0.100/dotnet-sdk-11.0.100-linux-x64.tar.gz
readonly DOTNET_METADATA=https://builds.dotnet.microsoft.com/dotnet/release-metadata/11.0/releases.json
receipt= receipt_sha256= action=plan system_package_stage=0 ignored_memory_cap_bytes= package_snapshot= package_snapshot_sha256=
fail() { printf 'EGP_BOOTSTRAP_BLOCKED: %s\n' "$*" >&2; exit 1; }
usage() {
    printf '%s\n' 'wsl-bootstrap-egp.sh --receipt /absolute/ready.json --receipt-sha256 SHA256 --action plan|apply|verify'
}
while (($#)); do
    case "$1" in
        --receipt|--provisioning-receipt|--receipt-sha256|--provisioning-sha256|--action|--memory-cap-bytes|--package-snapshot|--package-snapshot-sha256)
            (($# >= 2)) || fail "Missing argument for $1"
            case "$1" in --receipt|--provisioning-receipt) receipt=$2;; --receipt-sha256|--provisioning-sha256) receipt_sha256=$2;; --action) action=$2;; --memory-cap-bytes) ignored_memory_cap_bytes=$2;; --package-snapshot) package_snapshot=$2;; --package-snapshot-sha256) package_snapshot_sha256=$2;; esac
            shift 2;;
        --system-package-stage) system_package_stage=1; shift;;
        --help) usage; exit 0;;
        *) usage >&2; fail "Unknown argument: $1";;
    esac
done
[[ $action == plan || $action == apply || $action == verify ]] || fail 'Invalid action'
[[ $receipt == /* && $receipt_sha256 =~ ^[0-9a-f]{64}$ ]] || fail 'Explicit absolute readiness receipt and SHA256 required'
for tool in python3 findmnt uname id getconf systemctl rpm flock; do
    command -v "$tool" >/dev/null || fail "Provisioner base prerequisite missing: $tool"
done

# COMPLETE READINESS GATE: before any mkdir, download, sudo or dnf mutation.
python3 - "$receipt" "$receipt_sha256" "$BASE" "$system_package_stage" <<'PY_PREFLIGHT'
import hashlib,json,os,pathlib,subprocess,sys
receipt,digest,base,root_stage=sys.argv[1:]
p=pathlib.Path(receipt)
if not p.is_file() or p.is_symlink(): raise SystemExit('Readiness receipt must be a regular file')
raw=p.read_bytes()
if hashlib.sha256(raw).hexdigest()!=digest: raise SystemExit('Readiness receipt hash mismatch')
d=json.loads(raw)
# Parent adapter normalized schema OR the exact released raw DWP handoff.
if d.get('state')=='READY_INFRASTRUCTURE_EGP_PRIMARY_PACKAGE_HANDOFF':
    roots=d.get('linux_roots',{})
    if d.get('distro')!='DevBuild-Fedora-45' or d.get('wsl_mode')!=2 or d.get('fedora_release')!='45 (WSL), stable':
        raise SystemExit('Raw provisioner distro/WSL/Fedora facts mismatch')
    if roots.get('egp')!=base or roots.get('dwp')!='/srv/devbuild/dwp' or roots.get('filesystem')!='ext4' or d.get('init')!='systemd' or d.get('logical_cpus')!=32:
        raise SystemExit('Raw provisioner ext4/systemd/core facts mismatch')
    if d.get('dnf_package_mutation') is not False or d.get('toolchain_mutation') is not False:
        raise SystemExit('Raw initial package ownership release not clean')
    user=d.get('linux_user')
else:
    expected={'state':'READY_EGP_TOOLCHAIN','owner':'DWP-SECONDARY','distro':'DevBuild-Fedora-45',
              'wsl_version':2,'fedora_release':'45','provisioning_complete':True,'package_manager_idle':True}
    for key,value in expected.items():
        if d.get(key)!=value: raise SystemExit(f'Provisioning handoff missing/mismatched {key}: expected {value!r}')
    user=d.get('user')
if type(d.get('uid')) is not int or not isinstance(user,str) or subprocess.check_output(['id','-u',user],text=True).strip()!=str(d['uid']):
    raise SystemExit('Provisioner UID/user mapping mismatch')
if os.geteuid()!=d['uid'] and not (os.geteuid()==0 and root_stage=='1'):
    raise SystemExit('Use provisioned UID, or explicit package-only root stage which drops privileges before tools')
release={}
for line in pathlib.Path('/etc/os-release').read_text().splitlines():
    if '=' in line:
        k,v=line.split('=',1);release[k]=v.strip('"')
if release.get('ID')!='fedora' or release.get('VERSION_ID')!='45': raise SystemExit('Fedora45 only; no other distribution fallback')
if os.environ.get('WSL_DISTRO_NAME')!='DevBuild-Fedora-45': raise SystemExit('Wrong WSL distribution identity')
kernel=subprocess.check_output(['uname','-r'],text=True).strip()
if 'microsoft-standard' not in kernel.lower(): raise SystemExit('WSL2 Linux kernel required')
if pathlib.Path('/proc/1/comm').read_text().strip()!='systemd': raise SystemExit('Provisioner systemd handoff incomplete')
if subprocess.check_output(['uname','-m'],text=True).strip()!='x86_64': raise SystemExit('Linux x64 toolchain required')
root=pathlib.Path(base)
if not root.is_dir() or str(root.resolve())!=base or not os.access(root,os.W_OK):
    raise SystemExit('Provisioner must supply the writable exact ext4 EGP root; bootstrap will not create/chown it')
fs=subprocess.check_output(['findmnt','-n','-o','FSTYPE','-T',base],text=True).strip()
if fs!='ext4': raise SystemExit('Build/tool/cache root must be ext4, never a Windows mount')
cores=int(subprocess.check_output(['getconf','_NPROCESSORS_ONLN'],text=True))
if cores!=32: raise SystemExit(f'Expected all32 logical CPUs exposed; observed {cores}; no global WSL configuration changes allowed')
if len(os.sched_getaffinity(0))!=32: raise SystemExit('Bootstrap dispatch must expose all32 CPUs; caller resource admission controls compiler concurrency')
if not pathlib.Path('/sys/fs/cgroup/cgroup.controllers').is_file(): raise SystemExit('cgroup-v2 resource adapter prerequisite missing')
PY_PREFLIGHT

packages=(dbus-broker dbus-tools systemd-pam gcc gcc-c++ binutils make ninja-build cmake pkgconf-pkg-config python3 git curl tar gzip xz unzip patch which findutils util-linux systemd libstdc++-devel glibc-devel libX11-devel libXcursor-devel libXinerama-devel libXrandr-devel libXi-devel libXext-devel libXfixes-devel libXrender-devel libxkbcommon-devel wayland-devel wayland-protocols-devel alsa-lib-devel pulseaudio-libs-devel systemd-devel vulkan-headers vulkan-loader-devel openssl-libs libicu zlib-ng-compat libunwind krb5-libs libseccomp-devel)
missing=()
if [[ -n $package_snapshot ]]; then
    python3 - "$package_snapshot" "$package_snapshot_sha256" "${packages[@]}" <<'PY_PACKAGE_SNAPSHOT'
import hashlib,json,pathlib,sys
path,digest,*packages=sys.argv[1:];p=pathlib.Path(path);raw=p.read_bytes()
if p.is_symlink() or p.stat().st_uid!=0 or hashlib.sha256(raw).hexdigest()!=digest: raise SystemExit('Root package snapshot owner/hash mismatch')
d=json.loads(raw)
if d.get('state')!='QUALIFIED_FEDORA45_PACKAGES' or set(d.get('packages',{}))!=set(packages): raise SystemExit('Root-qualified package inventory mismatch')
PY_PACKAGE_SNAPSHOT
else
    for package in "${packages[@]}"; do rpm -q "$package" >/dev/null 2>&1 || missing+=("$package"); done
fi
if [[ $action == plan ]]; then
    printf 'Validated provisioner handoff; read-only plan. Missing official Fedora RPMs:'
    printf ' %q' "${missing[@]}"; printf '\n'
    printf 'Root=%s CPUs=32 tracking-only xmake=%s SDK=%s runtime=%s\n' "$BASE" "$XMAKE_VERSION" "$SDK_VERSION" "$RUNTIME_VERSION"
    printf 'xmake URL=%s SHA256=%s\n.NET URL=%s SHA512=%s\n' "$XMAKE_URL" "$XMAKE_SHA256" "$DOTNET_URL" "$DOTNET_SHA512"
    exit 0
fi

# New EGP directories belong to the handed-off user; never recursively chown an existing writer.
read -r provision_uid provision_user < <(python3 - "$receipt" <<'PY_USER'
import json,sys
d=json.load(open(sys.argv[1]));print(d['uid'],d.get('linux_user',d.get('user')))
PY_USER
)
python3 - "$BASE" "$provision_uid" "$provision_user" <<'PY_DIRS'
import os,pathlib,pwd,sys
base,uid,user=sys.argv[1:];uid=int(uid);gid=pwd.getpwnam(user).pw_gid
for relative in ['locks','logs/bootstrap','cache/downloads','cache/xmake/global','cache/xmake/bootstrap','cache/dotnet','cache/nuget/packages','tmp/bootstrap','toolchains/xmake/3.1.3','toolchains/dotnet','env']:
    p=pathlib.Path(base)
    for part in relative.split('/'):
        p=p/part
        if p.is_symlink(): raise SystemExit('Symlink in EGP mutable tool layout: '+str(p))
        if not p.exists():
            p.mkdir()
            if os.geteuid()==0: os.chown(p,uid,gid)
        if not p.is_dir() or p.stat().st_uid!=uid: raise SystemExit('Existing tool directory has another owner: '+str(p))
PY_DIRS
[[ ! -L $BASE/locks/bootstrap.lock ]] || fail 'Bootstrap lock is a symlink'
exec 9>"$BASE/locks/bootstrap.lock"
flock -n 9 || fail 'An existing EGP toolchain bootstrap owns this lock; do not replace it'
if ((EUID == 0)); then chown "$provision_uid:$(id -g "$provision_user")" "$BASE/locks/bootstrap.lock"; fi
run_dir="$BASE/logs/bootstrap/$(date -u +%Y%m%dT%H%M%SZ)-u$EUID-$$"
mkdir "$run_dir"
cp -- "$receipt" "$run_dir/provisioning-ready.json"
printf 'BOOTSTRAP_START pid=%s uid=%s action=%s log=%s\n' "$$" "$EUID" "$action" "$run_dir"
trap 'code=$?; printf "Bootstrap failed exit=%s; retained log root=%s\n" "$code" "$run_dir" >&2; exit "$code"' ERR
if ((${#missing[@]})); then
    [[ $action == apply ]] || fail 'Missing RPM dependencies; verify never installs packages'
    # Narrow single package-manager ownership; no distro/WSL/system-wide upgrade.
    [[ ! -L $BASE/locks/package-manager.lock ]] || fail 'Package-manager lock is a symlink'
    exec 8>"$BASE/locks/package-manager.lock"
    flock -n 8 || fail 'Another package-manager owner is active'
    if ((EUID == 0)); then chown "$provision_uid:$(id -g "$provision_user")" "$BASE/locks/package-manager.lock"; fi
    python3 - <<'PY_PACKAGE_GATE'
from pathlib import Path
for p in Path('/proc').iterdir():
    if not p.name.isdigit(): continue
    try: name=(p/'comm').read_text().strip()
    except OSError: continue
    if name in {'dnf','dnf5','rpm','rpmdb','yum'}: raise SystemExit(f'Existing package manager {name} PID{p.name}; preserve its owner')
PY_PACKAGE_GATE
    elevate=()
    if ((EUID != 0)); then
        command -v sudo >/dev/null || fail 'Provisioner must provide existing noninteractive sudo for the authorized RPM writer'
        elevate=(sudo -n)
    fi
    "${elevate[@]}" dnf --assumeyes --disablerepo='*' --enablerepo=fedora --enablerepo=updates \
        --setopt=gpgcheck=True --setopt=install_weak_deps=False install -- "${missing[@]}" >"$run_dir/dnf.log" 2>&1
    flock -u 8
else
    printf 'All requested Fedora RPMs already installed; no new dnf mutation\n' >"$run_dir/dnf.log"
fi
if ((EUID == 0 && system_package_stage)); then
    package_snapshot="$run_dir/root-package-snapshot.json"
    python3 - "$package_snapshot" "${packages[@]}" <<'PY_ROOT_PACKAGES'
import json,pathlib,subprocess,sys
path,*packages=sys.argv[1:];rows={}
for name in packages:
    rows[name]=subprocess.check_output(['rpm','-q','--qf','%{NAME} %{VERSION}-%{RELEASE}.%{ARCH}',name],text=True).strip()
p=pathlib.Path(path);p.write_text(json.dumps({'state':'QUALIFIED_FEDORA45_PACKAGES','packages':rows},indent=2)+'\n');p.chmod(0o444)
PY_ROOT_PACKAGES
    package_snapshot_sha256=$(sha256sum "$package_snapshot"); package_snapshot_sha256=${package_snapshot_sha256%% *}
    # Only the new handed-off user's runtime. No WSL/global/restart operation.
    loginctl enable-linger "$provision_user"
    systemctl start "user-runtime-dir@$provision_uid.service"
    if ! systemctl is-active --quiet "user@$provision_uid.service"; then
        if [[ $(systemctl show "user@$provision_uid.service" -p ActiveState --value) == failed && $(systemctl show "user@$provision_uid.service" -p Result --value) == resources ]]; then
            printf 'Known user-manager resources failure retained; use tracking-only root setup route\n' >"$run_dir/user-manager-fallback.log"
        elif ! systemctl start "user@$provision_uid.service" >"$run_dir/user-manager-start.log" 2>&1; then
            printf 'User-manager start failed; preserve logs and retain tracking-only root setup route\n' >"$run_dir/user-manager-fallback.log"
        fi
    fi
    printf 'PACKAGE_STAGE_DONE: PID=%s user=%s log=%s; retain cgroup and drop privileges before tools\n' "$$" "$provision_user" "$run_dir/dnf.log"
    flock -u 9
    continuation=(--receipt "$receipt" --receipt-sha256 "$receipt_sha256" --action "$action" --package-snapshot "$package_snapshot" --package-snapshot-sha256 "$package_snapshot_sha256")
    # setpriv avoids PAM moving the install outside its owned tracking scope.
    export USER="$provision_user" LOGNAME="$provision_user"
    exec setpriv --reuid "$provision_uid" --regid "$(id -g "$provision_user")" --init-groups /bin/bash "$0" "${continuation[@]}"
fi
export XDG_RUNTIME_DIR="/run/user/$provision_uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$provision_uid/bus"
# Ownership-only scope: no resource-limit probe or application caps.
for tool in curl sha256sum sha512sum tar; do command -v "$tool" >/dev/null || fail "Required bootstrap tool absent after RPM phase: $tool"; done
export TMPDIR="$BASE/tmp/bootstrap" XMAKE_GLOBALDIR="$BASE/cache/xmake/global" XMAKE_CONFIGDIR="$BASE/cache/xmake/bootstrap"
export DOTNET_CLI_HOME="$BASE/cache/dotnet" NUGET_PACKAGES="$BASE/cache/nuget/packages"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 DOTNET_NOLOGO=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_EnableDiagnostics=0
export DOTNET_MULTILEVEL_LOOKUP=0 DOTNET_ROLL_FORWARD=LatestPatch DOTNET_ROLL_FORWARD_TO_PRERELEASE=0
unset DOTNET_PROCESSOR_COUNT EGP_LINKJOBS
export EGP_BUILD_JOBS=32 CMAKE_BUILD_PARALLEL_LEVEL=32 MAKEFLAGS=-j32 CARGO_BUILD_JOBS=32
xmake="$BASE/toolchains/xmake/3.1.3/xmake"
dotnet_root="$BASE/toolchains/dotnet/11.0.100"
dotnet_archive="$BASE/cache/downloads/dotnet-sdk-11.0.100-linux-x64.$DOTNET_SHA512.tar.gz"
fetch() {
    local url=$1 destination=$2
    [[ ! -e $destination && ! -L $destination ]] || fail "Refuse overwriting an existing download: $destination"
    curl --fail --location --proto '=https' --tlsv1.2 --retry 2 --connect-timeout 30 --max-time 900 \
        --output "$destination" "$url"
}
if [[ $action == apply ]]; then
    fetch "$XMAKE_METADATA" "$run_dir/xmake-release.json"
    fetch "$DOTNET_METADATA" "$run_dir/dotnet-releases.json"
    python3 - "$run_dir" "$XMAKE_URL" "$XMAKE_SHA256" "$DOTNET_URL" "$DOTNET_SHA512" <<'PY_OFFICIAL'
import json,pathlib,sys
folder,xurl,xhash,durl,dhash=sys.argv[1:];folder=pathlib.Path(folder)
x=json.loads((folder/'xmake-release.json').read_text())
if x.get('tag_name')!='v3.1.3': raise SystemExit('Official xmake tag mismatch')
assets=[a for a in x.get('assets',[]) if a.get('name')=='xmake-bundle-v3.1.3.linux.x86_64']
if len(assets)!=1 or assets[0].get('digest')!='sha256:'+xhash or assets[0].get('browser_download_url')!=xurl:
    raise SystemExit('Official xmake asset URL/digest differs from accepted pin')
d=json.loads((folder/'dotnet-releases.json').read_text());matched=[]
for release in d.get('releases',[]):
    if release.get('release-version')!='11.0.0' or release.get('runtime',{}).get('version')!='11.0.0': continue
    for sdk in [release.get('sdk',{}),*release.get('sdks',[])]:
        if sdk.get('version')=='11.0.100':
            matched += [f for f in sdk.get('files',[]) if f.get('rid')=='linux-x64' and f.get('url')==durl and f.get('hash','').lower()==dhash]
if not matched: raise SystemExit('Official .NET release/SDK/Linux archive SHA512 differs from accepted pin')
PY_OFFICIAL
    if [[ ! -e $xmake ]]; then
        part="$xmake.part.$$"
        fetch "$XMAKE_URL" "$part"
        printf '%s  %s\n' "$XMAKE_SHA256" "$part" | sha256sum --check --status
        chmod 0755 "$part"
        mv -T -- "$part" "$xmake"
    fi
    if [[ ! -e $dotnet_root ]]; then
        if [[ ! -e $dotnet_archive ]]; then
            part="$dotnet_archive.part.$$"
            fetch "$DOTNET_URL" "$part"
            printf '%s  %s\n' "$DOTNET_SHA512" "$part" | sha512sum --check --status
            chmod 0444 "$part"
            mv -T -- "$part" "$dotnet_archive"
        fi
        printf '%s  %s\n' "$DOTNET_SHA512" "$dotnet_archive" | sha512sum --check --status
        staging="$BASE/toolchains/dotnet/.11.0.100.staging.$$"
        mkdir "$staging"
        python3 - "$dotnet_archive" "$staging" "$DOTNET_SHA512" <<'PY_EXTRACT'
import hashlib,json,pathlib,sys,tarfile
archive,folder,digest=sys.argv[1:];root=pathlib.Path(folder)
with tarfile.open(archive,'r:gz') as tf: tf.extractall(root,filter='data')
if (root/'dotnet').read_bytes()[:4]!=b'\x7fELF': raise SystemExit('Linux ELF host required')
critical=['dotnet','host/fxr/11.0.0/libhostfxr.so','shared/Microsoft.NETCore.App/11.0.0/libcoreclr.so',
          'shared/Microsoft.NETCore.App/11.0.0/libhostpolicy.so','sdk/11.0.100/dotnet.dll','sdk/11.0.100/Roslyn/bincore/csc.dll']
rows={}
for name in critical:
    p=root/name
    if not p.is_file() or p.is_symlink(): raise SystemExit('Critical SDK/runtime payload missing: '+name)
    rows[name]=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
(root/'.egp-integrity.json').write_text(json.dumps({'sdk':'11.0.100','runtime':'11.0.0','archive_sha512':digest,'critical_sha256':rows},indent=2)+'\n')
PY_EXTRACT
        mv -T -- "$staging" "$dotnet_root"
    fi
fi
[[ -f $xmake && ! -L $xmake && -x $xmake ]] || fail 'Pinned xmake executable missing/type mismatch'
printf '%s  %s\n' "$XMAKE_SHA256" "$xmake" | sha256sum --check --status
python3 - "$dotnet_root" "$DOTNET_SHA512" <<'PY_INTEGRITY'
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);p=root/'.egp-integrity.json'
if root.is_symlink() or not p.is_file(): raise SystemExit('Existing SDK lacks EGP integrity receipt; never replace it blindly')
d=json.loads(p.read_text())
if d.get('archive_sha512')!=sys.argv[2] or d.get('sdk')!='11.0.100' or d.get('runtime')!='11.0.0': raise SystemExit('Existing SDK receipt pin mismatch')
for name,expected in d['critical_sha256'].items():
    p=root/name
    if p.is_symlink() or not p.is_file() or hashlib.file_digest(p.open('rb'),'sha256').hexdigest()!=expected:
        raise SystemExit('Existing SDK/runtime critical-file corruption: '+name)
PY_INTEGRITY
export DOTNET_ROOT="$dotnet_root" DOTNET_ROOT_X64="$dotnet_root" DOTNET_HOST_PATH="$dotnet_root/dotnet"
"$xmake" --version >"$run_dir/xmake-version.log" 2>&1
(
    cd "$dotnet_root"
    "$dotnet_root/dotnet" --version >"$run_dir/dotnet-version.log"
    "$dotnet_root/dotnet" --list-sdks >"$run_dir/dotnet-sdks.log"
    "$dotnet_root/dotnet" --list-runtimes >"$run_dir/dotnet-runtimes.log"
)
python3 - "$run_dir" "$receipt_sha256" "$action" <<'PY_RECEIPT'
import json,os,pathlib,re,subprocess,sys
folder,digest,action=sys.argv[1:];p=pathlib.Path(folder)
x=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',(p/'xmake-version.log').read_text());sdk=(p/'dotnet-version.log').read_text().strip()
if not re.search(r'\bxmake v3\.1\.3(?:\+|\s|$)',x): raise SystemExit('Actual xmake version mismatch')
if sdk!='11.0.100': raise SystemExit('Actual selected SDK mismatch; no other-major fallback')
sdks=[line.split()[0] for line in (p/'dotnet-sdks.log').read_text().splitlines() if line.strip()]
if sdks!=['11.0.100']: raise SystemExit('Unexpected SDK inventory in isolated toolchain')
runtimes=[tuple(line.split()[:2]) for line in (p/'dotnet-runtimes.log').read_text().splitlines() if line.strip()]
if ('Microsoft.NETCore.App','11.0.0') not in runtimes or any(v!='11.0.0' for _,v in runtimes): raise SystemExit('Actual runtime inventory differs from exact11.0.0 qualification')
d={'state':'READY_EGP_TOOLCHAIN_VERSIONS_AND_INTEGRITY_ONLY','action':action,'provisioning_receipt_sha256':digest,
   'root':'/srv/devbuild/egp','filesystem':'ext4','distro':os.environ['WSL_DISTRO_NAME'],'kernel':subprocess.check_output(['uname','-r'],text=True).strip(),
   'uid':os.geteuid(),'logical_cores':32,'xmake':'3.1.3','sdk':sdk,'runtime':'11.0.0','runtime_inventory':runtimes,
   'scope_policy':'ownership/PID/output tracking only; no application resource caps',
   'scheduler_jobs':32,'product_compile_headless_GPU_acceptance':False}
(p/'receipt.json').write_text(json.dumps(d,indent=2)+'\n')
PY_RECEIPT
# A versioned env file, never a user profile/global PATH/system tool replacement.
{
    printf 'export EGP_XMAKE=%q\n' "$xmake"
    printf 'export DOTNET_ROOT=%q DOTNET_ROOT_X64=%q DOTNET_HOST_PATH=%q\n' "$dotnet_root" "$dotnet_root" "$dotnet_root/dotnet"
    printf 'export PATH=%q:"$PATH"\n' "$dotnet_root"
    printf 'export XMAKE_GLOBALDIR=%q DOTNET_CLI_HOME=%q NUGET_PACKAGES=%q\n' "$XMAKE_GLOBALDIR" "$DOTNET_CLI_HOME" "$NUGET_PACKAGES"
    printf 'export DOTNET_MULTILEVEL_LOOKUP=0 DOTNET_ROLL_FORWARD=LatestPatch DOTNET_ROLL_FORWARD_TO_PRERELEASE=0 DOTNET_EnableDiagnostics=0 DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false\n'
    printf 'unset DOTNET_PROCESSOR_COUNT EGP_LINKJOBS\nexport EGP_BUILD_JOBS=32 CMAKE_BUILD_PARALLEL_LEVEL=32 MAKEFLAGS=-j32 CARGO_BUILD_JOBS=32\n'
} >"$BASE/env/egp-xmake3.1.3-dotnet11.0.100-uncapped.sh"
printf 'EGP bootstrap verified; receipt=%s\n' "$run_dir/receipt.json"
