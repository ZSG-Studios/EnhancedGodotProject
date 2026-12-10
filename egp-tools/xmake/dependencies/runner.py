#!/usr/bin/env python3
"""Offline vendor build helper called by xmake. Never builds first-party CMake."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import uuid
import re

sys.dont_write_bytecode = True
from provenance import source_receipt, cache_input, verify_dependency, qualify_source
from acquire import materialize
from recipes import audio, optional, physics


def recipes():
    return {**physics.recipes(), **audio.recipes(), **optional.recipes()}


def tool(name):
    found = shutil.which(name)
    if not found:
        raise ValueError(f'missing vendor build tool: {name}; install through platform owner, no automatic download')
    return found


def contained(path, parent):
    path = Path(path).resolve()
    if not path.is_relative_to(Path(parent).resolve()):
        raise ValueError(f'output must remain under {parent}: {path}')
    return path


def recipe_patches(recipe):
    """Recorded vendor patches (paths relative to this folder) with their sha256, in application order."""
    rows = []
    for name in recipe.get('patches', []):
        patch = Path(__file__).parent/name
        if not patch.is_file():
            raise ValueError(f'recorded vendor patch missing: {patch}')
        rows.append({'file':name, 'sha256':hashlib.sha256(patch.read_bytes()).hexdigest()})
    return rows


def apply_patches(snapshot, rows, log, commands):
    """Apply each recorded patch to the isolated copy, never to the pinned vendor tree."""
    for row in rows:
        patch = Path(__file__).parent/row['file']
        if hashlib.sha256(patch.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError(f'recorded vendor patch changed during the build: {patch}')
        env = {**os.environ, 'GIT_CEILING_DIRECTORIES':str(snapshot.parent)}
        argv = ['git','-c','core.autocrlf=false','apply','--whitespace=nowarn','-p1',str(patch)]
        record = {'argv':argv, 'cwd':str(snapshot), 'started':time.time()}
        commands.append(record)
        log.write('$ ' + json.dumps(argv) + '\n')
        log.flush()
        proc = subprocess.run(argv, cwd=snapshot, stdout=log, stderr=subprocess.STDOUT, env=env)
        record.update(exit_status=proc.returncode, elapsed_seconds=time.time()-record['started'])
        if proc.returncode:
            raise ValueError(f'recorded vendor patch did not apply: {row["file"]}; see {log.name}')


def run(argv, log, commands, cwd=None):
    record = {'argv': [str(x) for x in argv], 'cwd': str(cwd or Path.cwd()), 'started': time.time()}
    commands.append(record)
    log.write('$ ' + json.dumps(record['argv']) + '\n')
    log.flush()
    proc = subprocess.run(record['argv'], cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                          env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
    record.update(exit_status=proc.returncode, elapsed_seconds=time.time()-record['started'])
    log.flush()
    if proc.returncode:
        raise ValueError(f'vendor command exited {proc.returncode}: {record["argv"]}; see {log.name}')


def compile_policy(recipe, plat):
    """A generated GNU/Linux C++ policy; source/Windows compilers stay untouched."""
    flags = recipe.get('linux_gnu_cxx_flags')
    if plat != 'linux' or not flags:
        return None
    if flags != ['-fno-gnu-unique']:
        raise ValueError('unsupported vendor GNU/Linux C++ compile policy')
    cmake = ('include_guard(GLOBAL)\n'
             'add_compile_options("$<$<AND:$<PLATFORM_ID:Linux>,'
             '$<COMPILE_LANG_AND_ID:CXX,GNU>>:-fno-gnu-unique>")\n')
    return {'kind':'linux-gnu-cxx-v1', 'flags':list(flags),
            'cmake_sha256':hashlib.sha256(cmake.encode()).hexdigest(), 'cmake':cmake}


def prefix_map_entries(args):
    """Validated ROOT=NAME host roots (most general first) to map out of vendor objects."""
    entries=[]
    for item in getattr(args, 'prefix_map', None) or []:
        root, sep, name = item.rpartition('=')
        if not sep or not root or not name:
            raise ValueError(f'invalid --prefix-map {item}; expected ROOT=NAME')
        if any(ch.isspace() for ch in root+name) or '"' in root+name or ';' in root+name:
            raise ValueError(f'--prefix-map root/name cannot contain whitespace, quotes or semicolons: {item}')
        entries.append((root.rstrip('/\\') or root, name))
    return entries


def prefix_map_flags(args):
    """Linux: GCC/Clang -ffile-prefix-map in the egp.pathmap rule's order (last match wins)."""
    return ' '.join(f'-ffile-prefix-map={root}={name}' for root, name in prefix_map_entries(args))


def windows_pathmap_override(entries, lang, warnings=()):
    """CMAKE_USER_MAKE_RULES_OVERRIDE_<LANG> body. It runs after compiler detection,
    so the flags follow the compiler CMake actually selected (MSVC cl, clang-cl or the
    GNU-style clang driver) and never enter the compiler-identification step. Roots
    carry no trailing backslash (a backslash before a space is an escape to CMake).
    `warnings` are the engine's MSVC warning flags (egp-engine/xmake/warnings.lua); cl
    and clang-cl take them, the GNU-style driver has no MSVC spelling for them."""
    def spellings(root):
        forward = root.replace('\\', '/')
        return forward.replace('/', '\\'), forward
    msvc, clang_cl, gnu = list(warnings), list(warnings), []
    # /d1trimfile strips the first matching prefix without substituting one: longest first.
    for root, name in sorted(entries, key=lambda e: len(e[0]), reverse=True):
        back, forward = spellings(root)
        msvc += [f'/d1trimfile:{forward}/', f'/d1trimfile:{back}']
    # Clang, like GCC, may apply the last matching map: keep the rule's general-first order.
    for root, name in entries:
        back, forward = spellings(root)
        clang_cl += [f'/clang:-ffile-prefix-map={forward}={name}', f'/clang:-ffile-prefix-map={back}={name}']
        gnu += [f'-ffile-prefix-map={forward}={name}', f'-ffile-prefix-map={back}={name}']
    def cmake(flags): return ' '.join(flags).replace('\\', '\\\\')
    if not warnings and not entries:
        return None
    return (f'# Generated by the EGP vendor runner: map host roots out of {lang} objects'
            + (f' and apply the engine warnings ({cmake(warnings)}).\n' if warnings else '.\n') +
            f'if(CMAKE_{lang}_COMPILER_ID STREQUAL "MSVC")\n'
            f'  string(APPEND CMAKE_{lang}_FLAGS_INIT " {cmake(msvc)}")\n'
            f'elseif(CMAKE_{lang}_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")\n'
            f'  string(APPEND CMAKE_{lang}_FLAGS_INIT " {cmake(clang_cl)}")\n'
            f'else()\n'
            f'  string(APPEND CMAKE_{lang}_FLAGS_INIT " {cmake(gnu)}")\n'
            f'endif()\n')


_WINDOWS_ABSOLUTE = re.compile(r'^[A-Za-z]:[\\/]')


def cmake_value(value, plat):
    """Spell Windows absolute paths with forward slashes on the CMake command line.
    Projects may write a cache path verbatim into generated CMake code (FastSIMD's
    try_compile does), where a backslash starts an escape sequence. CMake accepts
    forward slashes for every path on Windows. Build identity keeps the original value."""
    value = str(value)
    if plat == 'windows' and _WINDOWS_ABSOLUTE.match(value):
        return value.replace('\\', '/')
    return value


def owner_alive(holder):
    """True/False when the lock owner runs on this host, None when it cannot be judged."""
    if holder.get('host') != platform.node() or not isinstance(holder.get('pid'), int):
        return None
    pid = holder['pid']
    if os.name == 'nt':
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def acquire_lock(lock_path, owner, timeout=None, poll=0.5, unreadable_grace=10.0):
    """Take the vendor build lock. Parallel graph targets can request the same vendor:
    wait while a live owner on this host builds it, then run (the receipt is rewritten
    by each run). A lock is never stolen: a dead or foreign owner fails with its record.
    The lock appears complete (hard link of a written temp file), never half-written."""
    if timeout is None:
        timeout = float(os.environ.get('EGP_VENDOR_LOCK_WAIT', '3600'))
    deadline = time.monotonic() + timeout
    unreadable_since = None
    staged = lock_path.with_name(f'{lock_path.name}.{owner["token"]}')
    staged.write_text(json.dumps(owner))
    try:
        while True:
            try:
                os.link(staged, lock_path)
                return
            except FileExistsError:
                pass
            try:
                text = lock_path.read_text()
                holder = json.loads(text)
                unreadable_since = None
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                # A lock written by an older runner may still be filling in.
                holder, text = {}, '<unreadable>'
                unreadable_since = unreadable_since or time.monotonic()
                if time.monotonic() - unreadable_since < unreadable_grace:
                    time.sleep(poll)
                    continue
            alive = owner_alive(holder)
            if alive is True and time.monotonic() < deadline:
                time.sleep(poll)
                continue
            state = 'dead owner' if alive is False else ('wait timed out' if alive else 'owner not verifiable')
            raise ValueError(f'vendor build already owned ({state}): {lock_path}; owner={text}; preserve owner run/lock, retry after handoff')
    finally:
        staged.unlink(missing_ok=True)


def execute(args):
    if args.plat not in ('linux', 'windows'):
        raise ValueError('Supported vendor platforms are Linux and Windows')
    root = Path(args.root).resolve()
    if args.data_root:
        requested = Path(args.data_root)
        if not requested.is_absolute(): raise ValueError('--data-root must be absolute')
        data_root=requested.resolve()
        if data_root.name!='.egp-data' or data_root.parent==data_root.parent.parent:
            raise ValueError('--data-root must end in .egp-data under an isolated project directory')
    else:
        data_root=root/'.egp-data'
    if args.result: contained(args.result,data_root)
    catalog = json.loads((Path(__file__).parent/'inventory.json').read_text())
    all_recipes = recipes()
    if args.library not in all_recipes:
        raise ValueError(f'no standalone vendor recipe for {args.library}; available: {", ".join(sorted(all_recipes))}')
    recipe = all_recipes[args.library]
    if args.fetch_dependencies:
        # The only command that may use the network. Builds stay offline.
        for dep in recipe.get('requires', []):
            print(json.dumps(materialize(root,data_root,dep,network=True),sort_keys=True))
        return
    source = root / recipe['source']
    entry = next((e for e in catalog['libraries'] if e['source'] == recipe['source']),
                 {'source_sha256':recipe.get('source_sha256')})
    if not entry['source_sha256']:
        raise ValueError(f'missing source hash inventory for {args.library}')
    # Available exact-pin qualified inputs select the same actual raw identity
    # in plan/configure and execution. Missing-source help retains its placeholder.
    inspect_source = not args.plan or ('source_qualification' in entry and source.is_dir())
    observed = source_receipt(source) if inspect_source else {'sha256':entry['source_sha256']}
    qualification = qualify_source(entry, observed) if 'files' in observed else None
    if 'files' not in observed and observed['sha256'] != entry['source_sha256']:
        raise ValueError(f'pinned source hash mismatch for {args.library}: expected {entry["source_sha256"]}, observed {observed["sha256"]}; coordinator must review source/pin change')
    native_plat = {'Linux':'linux', 'Windows':'windows'}.get(platform.system())
    if native_plat is None:
        raise ValueError('Supported vendor build hosts are Linux and Windows')
    native_arch = {'AMD64':'x86_64', 'amd64':'x86_64', 'aarch64':'arm64'}.get(platform.machine(), platform.machine())
    if not args.plan and recipe['backend'] == 'cmake' and (args.plat != native_plat or args.arch != native_arch):
        raise ValueError(f'vendor adapter requires native toolchain: requested {args.plat}/{args.arch}, host {native_plat}/{native_arch}; use platform remote lane for cross-platform build')
    if recipe.get('windows_compiler') and args.plat == 'windows':
        # Preserve the pinned kernel's known compiler requirement. Never quietly
        # select MSVC cl.exe when clang-cl is absent.
        for field in ('cc','cxx'):
            value = getattr(args,field) or recipe['windows_compiler']
            compiler_name = value.replace('\\','/').rsplit('/',1)[-1].lower().removesuffix('.exe')
            if compiler_name != 'clang-cl':
                raise ValueError('FastNoise2 Windows SIMD kernels require installed clang-cl; MSVC cl.exe fallback is unsupported due to the retained miscompile contract')
            setattr(args,field,value)
            if not args.plan: tool(value)
    options = dict(recipe['options'])
    if args.plat == 'windows' and recipe.get('msvc_static_runtime_option'):
        # Opus otherwise overrides CMAKE_MSVC_RUNTIME_LIBRARY with its DLL default.
        options[recipe['msvc_static_runtime_option']] = 'OFF' if 'DLL' in args.runtime else 'ON'
    if recipe.get('precision_option'):
        options[recipe['precision_option']] = 'ON' if args.precision == 'double' else 'OFF'
    if recipe.get('simd_option'):
        options[recipe['simd_option']] = 'ON' if args.disable_simd else 'OFF'
    for item in args.define:
        key, sep, value = item.partition('=')
        if not sep or key not in recipe.get('allowed_options', []):
            raise ValueError(f'unsupported vendor option {item}; allowed: {recipe.get("allowed_options", [])}')
        if args.mode == 'debug' and key.endswith('_VALIDATE') and value.upper() not in ('ON','TRUE','1'):
            raise ValueError('Debug physics validation must remain enabled; fix the fixture instead of disabling validation')
        options[key] = value
    dependency_inputs={}
    dependency_receipts=[]
    for dep in recipe.get('requires', []):
        dep_source = cache_input(root,data_root,dep['source'])
        if args.plan:
            options[dep['cmake_option']] = str(dep_source)
            continue
        # Offline: extract the pinned archive from the cache when the source is absent.
        acquired=materialize(root,data_root,dep)
        dep_source,qualified=verify_dependency(root,data_root,dep)
        qualified['acquisition']=acquired['action']
        dependency_inputs[dep['name']]=dep_source
        dependency_receipts.append(qualified)
        # Dependencies are also copied; native configure never sees a writable live vendor tree.
        options[dep['cmake_option']] = str(dep_source)
    common = {'BUILD_SHARED_LIBS':'OFF', 'BUILD_TESTING':'OFF', 'CMAKE_POSITION_INDEPENDENT_CODE':'ON',
              'CMAKE_BUILD_TYPE':args.mode.capitalize(), 'CMAKE_INSTALL_LIBDIR':'lib',
              'FETCHCONTENT_FULLY_DISCONNECTED':'ON', 'FETCHCONTENT_UPDATES_DISCONNECTED':'ON',
              'CPM_LOCAL_PACKAGES_ONLY':'ON', 'CMAKE_MSVC_RUNTIME_LIBRARY':args.runtime}
    common.update(options)
    if args.plat == 'windows' and args.library == 'fastnoise2':
        # The upstream 3.10 policy baseline otherwise ignores the CRT abstraction.
        # Set before project()/language enablement through the initial CMake cache.
        common['CMAKE_POLICY_DEFAULT_CMP0091'] = 'NEW'
    for key, value in [('CMAKE_C_COMPILER',args.cc),('CMAKE_CXX_COMPILER',args.cxx),
                       ('CMAKE_C_FLAGS',args.cflags),('CMAKE_CXX_FLAGS',args.cxxflags)]:
        if value: common[key] = value
    # Debug info and __FILE__ must not retain host paths. *_FLAGS_INIT keeps
    # CMake's platform defaults (for example MSVC /EHsc) that CMAKE_*_FLAGS replaces.
    # The engine's warning set (egp-engine/xmake/warnings.lua, passed by the adapter) is
    # added to CMake's initial flags, so each vendor project's own flags still follow it.
    warnings = {'C': list(args.warning_c), 'CXX': list(args.warning_cxx)}
    pathmap_overrides = {}
    if args.plat == 'windows':
        # Applied after compiler detection through per-language rule overrides.
        entries = prefix_map_entries(args)
        for lang in ('C', 'CXX'):
            body = windows_pathmap_override(entries, lang, warnings[lang])
            if body:
                pathmap_overrides[lang] = body
        if warnings['C'] or warnings['CXX']:
            # CMake < 3.15 behaviour puts /W3 into the MSVC defaults, and cl warns (D9025)
            # when /W4 then overrides it. CMP0092 NEW leaves the level to the flags above.
            common['CMAKE_POLICY_DEFAULT_CMP0092'] = 'NEW'
    else:
        path_flags = prefix_map_flags(args)
        for lang in ('C', 'CXX'):
            flags = ' '.join(([path_flags] if path_flags else []) + warnings[lang])
            if flags:
                common[f'CMAKE_{lang}_FLAGS_INIT'] = flags
    identity = {'source_sha256':observed['sha256'], 'plat':args.plat,'arch':args.arch, 'warnings':warnings,
                'mode':args.mode, 'precision':args.precision, 'options':common,
                'backend':recipe['backend'], 'adapter_sha256':adapter_hash()}
    patches = recipe_patches(recipe)
    if patches:
        identity['patches'] = patches
    if pathmap_overrides:
        identity['pathmap_overrides'] = {lang: hashlib.sha256(body.encode()).hexdigest()
                                         for lang, body in pathmap_overrides.items()}
    policy = compile_policy(recipe, args.plat)
    if policy:
        if 'CMAKE_PROJECT_INCLUDE' in common:
            raise ValueError('vendor compile policy cannot replace CMAKE_PROJECT_INCLUDE')
        # Bind policy bytes independently of generated paths and adapter-only edits.
        identity['compile_policy'] = {k:v for k,v in policy.items() if k != 'cmake'}
        identity['options'] = dict(common)
    # Pinned Opus rewrites the runtime variable after project(). Override the
    # actual target at directory completion without modifying vendor source.
    runtime_hook = None
    if args.library == 'opus' and args.plat == 'windows':
        allowed = ('MultiThreaded', 'MultiThreadedDebug', 'MultiThreadedDLL',
                   'MultiThreadedDebugDLL', 'MultiThreaded$<$<CONFIG:Debug>:Debug>',
                   'MultiThreaded$<$<CONFIG:Debug>:Debug>DLL')
        if args.runtime not in allowed:
            raise ValueError('unsupported Windows Opus target runtime: ' + args.runtime)
        runtime_hook = ('# First-party Opus target runtime; immutable vendor bytes.\n'
                        'cmake_language(DEFER CALL set_property TARGET opus PROPERTY '
                        'MSVC_RUNTIME_LIBRARY [[' + args.runtime + ']])\n')
        identity['target_runtime_override'] = {
            'target': 'opus', 'runtime': args.runtime,
            'hook_sha256': hashlib.sha256(runtime_hook.encode()).hexdigest()}
    # Public include/link paths follow source+ABI, not unrelated adapter edits.
    # The adapter hash remains in each receipt and every xmake build reruns it.
    key = hashlib.sha256(json.dumps({k:v for k,v in identity.items() if k != 'adapter_sha256'},sort_keys=True).encode()).hexdigest()[:20]
    base = contained(data_root/'build/xmake'/args.plat/args.arch/args.mode/'vendors'/args.library/key, data_root)
    prefix = base/'install'
    build = base/'build'
    snapshot = base/'source'
    if args.plan:
        physics_name = args.library in ('box2d','box3d')
        print(json.dumps({'prefix':str(prefix),'receipt':str(base/'receipt.json'),'data_root':str(data_root),
            'source_dir':str(snapshot),
            'source_sha256':observed['sha256'], 'source_qualification':qualification,
            'backend':recipe['backend'],
            'compiler_contract':{'c':args.cc,'cxx':args.cxx,'windows_required':recipe.get('windows_compiler')},
            'private_includedirs':[str(source/'src')] if physics_name else [],
            'private_defines':[args.library.upper()+'_VALIDATE'] if physics_name and options.get(args.library.upper()+'_VALIDATE','ON').upper() in ('ON','TRUE','1') else [],
            'private_cflags':['-ffp-contract=off'] if physics_name and args.plat=='linux' else []}))
        return
    base.mkdir(parents=True,exist_ok=True)
    lock_path = base/'build.lock'
    owner = {'pid':os.getpid(),'host':platform.node(),'token':uuid.uuid4().hex,'library':args.library}
    acquire_lock(lock_path, owner)
    receipt = {**identity,'library':args.library,'source':str(source),'prefix':str(prefix),
               'commands':[], 'state':'WORKING', 'host':platform.platform(), 'python':sys.version,
               'workspace':str(root),'data_root':str(data_root),'dependencies':dependency_receipts}
    if qualification is not None:
        receipt['source_qualification'] = qualification
    receipt_path = base/'receipt.json'
    try:
        if policy:
            policy_path = contained(base/'linux-gnu-cxx-policy.cmake', data_root)
            content = policy['cmake'].encode()
            if policy_path.exists():
                if policy_path.read_bytes() != content:
                    raise ValueError('isolated vendor compile policy changed; preserve for inspection')
            else:
                policy_path.write_bytes(content)
            common['CMAKE_PROJECT_INCLUDE'] = str(policy_path)
            receipt['generated_compile_policy'] = {'path':str(policy_path),
                'sha256':policy['cmake_sha256'], 'kind':policy['kind']}
        with (base/'build.log').open('a',encoding='utf-8') as log:
            patched_marker = base/'source-patched.json'
            if not snapshot.exists():
                shutil.copytree(source,snapshot,ignore=shutil.ignore_patterns('.git'),symlinks=True)
                if source_receipt(snapshot)['sha256'] != observed['sha256']:
                    raise ValueError(f'isolated vendor source changed: {snapshot}; preserve for inspection and use a fresh build identity')
                if patches:
                    apply_patches(snapshot, patches, log, receipt['commands'])
                    patched_marker.write_text(json.dumps({'patches':patches,
                        'sha256':source_receipt(snapshot)['sha256']}, sort_keys=True), encoding='utf-8')
            expected_tree = observed['sha256']
            if patches:
                if not patched_marker.is_file():
                    raise ValueError(f'isolated vendor source has no patch record: {snapshot}; use a fresh build identity')
                marker = json.loads(patched_marker.read_text(encoding='utf-8'))
                if marker['patches'] != patches:
                    raise ValueError(f'isolated vendor source was patched differently: {snapshot}')
                expected_tree = marker['sha256']
                receipt['patched_source_sha256'] = expected_tree
            if source_receipt(snapshot)['sha256'] != expected_tree:
                raise ValueError(f'isolated vendor source changed: {snapshot}; preserve for inspection and use a fresh build identity')
            for dep in recipe.get('requires', []):
                dep_snapshot = base/'dependencies'/dep['name']
                if not dep_snapshot.exists():
                    shutil.copytree(dependency_inputs[dep['name']],dep_snapshot,ignore=shutil.ignore_patterns('.git'),symlinks=True)
                qualified=next(r for r in dependency_receipts if r['name']==dep['name'])
                if source_receipt(dep_snapshot)['sha256']!=qualified['source_tree_sha256']:
                    raise ValueError(f'isolated dependency source changed: {dep_snapshot}; preserve for owner inspection')
                common[dep['cmake_option']] = str(dep_snapshot)
            if recipe['backend'] == 'headers':
                shutil.copytree(snapshot/recipe['include_source'],prefix/'include',dirs_exist_ok=True)
            elif recipe['backend'] == 'cmake':
                cmake = tool(args.cmake)
                tool('ninja')
                version = subprocess.check_output([cmake,'--version'],text=True).splitlines()[0]
                receipt['backend_version'] = version
                common['CMAKE_INSTALL_PREFIX'] = str(prefix)
                if recipe.get('requires'): common['CPM_SOURCE_CACHE']=str(data_root/'cache/cpm')
                for lang, body in pathmap_overrides.items():
                    override = base / f'egp-pathmap-{lang}.cmake'
                    if override.exists() and override.read_bytes() != body.encode():
                        raise ValueError('owned path-map override changed; preserve build identity')
                    override.write_bytes(body.encode())
                    common[f'CMAKE_USER_MAKE_RULES_OVERRIDE_{lang}'] = str(override)
                if runtime_hook is not None:
                    hook = base / 'opus-runtime.cmake'
                    if hook.exists() and hook.read_bytes() != runtime_hook.encode():
                        raise ValueError('owned Opus runtime hook changed; preserve build identity')
                    hook.write_bytes(runtime_hook.encode())
                    common['CMAKE_PROJECT_Opus_INCLUDE'] = str(hook)
                    receipt['target_runtime_override']['hook'] = str(hook)
                run([cmake,'-S',str(snapshot),'-B',str(build),'-G','Ninja']+
                    [f'-D{k}={cmake_value(v, args.plat)}' for k,v in sorted(common.items())],log,receipt['commands'])
                run([cmake,'--build',str(build),'--parallel',str(args.jobs)],log,receipt['commands'])
                run([cmake,'--install',str(build),'--prefix',str(prefix)],log,receipt['commands'])
            else:
                raise ValueError(f'unsupported backend {recipe["backend"]}; no first-party fallback permitted')
            artifacts = []
            library_outputs = []
            for expected in recipe['headers']:
                if not list(prefix.glob(expected)):
                    raise ValueError(f'vendor installation missing expected headers: {expected}')
            for library in recipe['libraries']:
                matches = [p for p in prefix.rglob('*') if p.is_file() and p.suffix in ('.a','.lib')
                    and (p.stem[3:] if p.stem.lower().startswith('lib') else p.stem).lower() in (library.lower(),library.lower()+'d')]
                if not matches:
                    # A vendor may export a header-only transitive target. Do
                    # not invent an archive: require its actual installed export.
                    interface = re.compile(r'add_library\((?:[A-Za-z_][A-Za-z_0-9-]*::)?'+re.escape(library)+r'\s+INTERFACE\s+IMPORTED\)')
                    exports = list(prefix.rglob('*.cmake')) if args.library=='fastnoise2' else []
                    if any(interface.search(p.read_text(encoding='utf-8')) for p in exports):
                        library_outputs.append({'logical_name':library,'interface_only':True})
                        continue
                    raise ValueError(f'vendor installation missing library/import library: {library}')
                if len(matches) != 1:
                    raise ValueError(f'ambiguous installed library for {library}: {matches}')
                library_outputs.append({'logical_name':library,'path':str(matches[0].relative_to(prefix))})
            for p in sorted(prefix.rglob('*')):
                if p.is_file(): artifacts.append({'path':str(p.relative_to(prefix)), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
            after = source_receipt(source)
            if after != observed:
                raise ValueError('live vendor input changed during build; acceptance invalid')
            for dep in recipe.get('requires',[]):
                _,after_dep=verify_dependency(root,data_root,dep)
                before_dep={k:v for k,v in next(r for r in dependency_receipts if r['name']==dep['name']).items() if k!='acquisition'}
                if after_dep!=before_dep:
                    raise ValueError('pinned dependency input changed during build')
            if recipe.get('consumer_defines'):
                exports='\n'.join(p.read_text(encoding='utf-8') for p in prefix.rglob('*Targets.cmake'))
                exported=[]
                for block in re.findall(r'INTERFACE_COMPILE_DEFINITIONS\s+"((?:\\.|[^"\\])*)"',exports):
                    exported.extend(block.replace('\\"','"').split(';'))
                if not set(recipe['consumer_defines']).issubset(exported):
                    raise ValueError('vendor exported compile definitions do not match the pinned consumer ABI')
                receipt['consumer_defines']=recipe['consumer_defines']
            receipt.update(state='DONE',exit_status=0,source_unchanged=True,artifacts=artifacts,library_outputs=library_outputs)
    except Exception as exc:
        receipt.update(state='TODO',exit_status=1,error=str(exc))
        raise
    finally:
        try:
            receipt_path.write_text(json.dumps(receipt,indent=2)+'\n')
        finally:
            if lock_path.exists() and json.loads(lock_path.read_text()).get('token') == owner['token']:
                lock_path.unlink()
    if args.result:
        result = contained(args.result,data_root)
        result.parent.mkdir(parents=True,exist_ok=True)
        result.write_text(json.dumps({'prefix':str(prefix),'receipt':str(receipt_path),'library':args.library})+'\n')
    print(prefix)


def adapter_hash():
    here = Path(__file__).parent
    paths = [here/'runner.py',here/'provenance.py',here/'acquire.py',*sorted((here/'recipes').glob('*.py'))]
    digest = hashlib.sha256()
    for p in paths: digest.update(p.read_bytes())
    return digest.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library')
    parser.add_argument('--root',required=True)
    parser.add_argument('--data-root',help='Absolute isolated generated directory ending .egp-data; source root stays read-only')
    parser.add_argument('--plat',default='linux',choices=['linux','windows'])
    parser.add_argument('--arch',default='x86_64',choices=['x86_64','x64','arm64'])
    parser.add_argument('--mode',default='debug',choices=['debug','release'])
    parser.add_argument('--jobs',type=int,default=getattr(os, 'process_cpu_count', os.cpu_count)() or 1)
    parser.add_argument('--precision',default='single',choices=['single','double'])
    parser.add_argument('--disable-simd',action='store_true')
    parser.add_argument('--runtime')
    parser.add_argument('--cc'); parser.add_argument('--cxx')
    parser.add_argument('--cflags'); parser.add_argument('--cxxflags')
    # One flag per option, written --warning-c=FLAG (a flag begins with '-' or '/').
    parser.add_argument('--warning-c',action='append',default=[])
    parser.add_argument('--warning-cxx',action='append',default=[])
    parser.add_argument('--cmake',default='cmake')
    parser.add_argument('--xmake',default='xmake')
    parser.add_argument('--define',action='append',default=[])
    parser.add_argument('--prefix-map',action='append',default=[],metavar='ROOT=NAME',
        help='Host root mapped out of compiled vendor paths (workspace, generated root, build directory)')
    parser.add_argument('--result')
    parser.add_argument('--plan',action='store_true',help='resolve immutable build identity without writing/building')
    parser.add_argument('--fetch-dependencies',action='store_true',
        help='download (when absent), verify and extract the pinned dependency archives of this library, then exit; builds never download')
    args=parser.parse_args()
    if args.arch == 'x64': args.arch = 'x86_64'
    if args.runtime is None:
        args.runtime = 'MultiThreaded' if args.plat == 'windows' else 'MultiThreaded$<$<CONFIG:Debug>:Debug>'
    if args.jobs < 1: parser.error('--jobs must be a positive integer')
    try: execute(args)
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        print(f'EGP vendor error: {exc}',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
