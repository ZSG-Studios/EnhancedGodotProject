"""Independent, content-tracked engine generator graph for xmake.

No SCons imports, SCsub evaluation, command replay, or prior generated artifacts.
Algorithms are the existing Godot MIT Python implementation helpers; their common
formatting/compression utility has been separated into generators/support.py.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "generators"))
import support
sys.modules["methods"] = support


class NoSCons:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "SCons" or fullname.startswith("SCons."):
            raise RuntimeError("SCons runtime import is forbidden in xmake generators")


sys.meta_path.insert(0, NoSCons())


class Input(str):
    @property
    def abspath(self):
        return os.path.abspath(self)

    @property
    def name(self):
        return Path(self).name

    @property
    def path(self):
        return str(self)


class Value:
    def __init__(self, value):
        self.value = value

    def read(self):
        return self.value


class Options(dict):
    @property
    def dev_build(self):
        return False


def load(path):
    spec = importlib.util.spec_from_file_location("egp_gen_" + hashlib.sha256(str(path).encode()).hexdigest()[:16], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shader_dependencies(path, seen=None, root=None):
    seen = seen if seen is not None else set()
    if path in seen:
        return seen
    seen.add(path)
    for include in re.findall(r'^\s*#include\s+"([^"]+)"', path.read_text(encoding="utf-8"), re.M):
        candidate = ((root / include) if include.startswith("thirdparty/") else (path.parent / include)).resolve()
        if candidate.is_file():
            shader_dependencies(candidate, seen, root)
    return seen


def shader_identity(shader, source):
    """Select the original GLSL builder and stable relative generated identity."""
    # Keep dispatch/job/output identities independent of the host's separator.
    # Native paths still reach the existing GLSL algorithms unchanged, matching
    # their SCons str(node) and os.path.basename/include-resolution contracts.
    relative = shader.relative_to(source).as_posix()
    raw = shader.name.endswith('_inc.glsl') or relative.startswith('modules/')
    return relative, 'build_raw_header' if raw else 'build_rd_header'


def git_commit(source):
    """The commit of the engine source. A build that cannot name its commit fails: the commit is the version."""
    def git(*args):
        # The path is marked safe for this one call: in a build container the files belong to another user.
        command = [os.getenv("EGP_GIT") or "git", "-c", "safe.directory=" + Path(source).resolve().as_posix(),
                   "-C", str(source), *args]
        try:
            result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        except OSError as error:
            raise ValueError(f"Cannot run Git to read the engine commit: {error}") from error
        if result.returncode != 0:
            raise ValueError(f"Cannot read the engine commit in {source}: {result.stderr.strip()}")
        return result.stdout.strip()

    commit, _, timestamp = git("log", "-1", "--format=%H %ct", "HEAD").partition(" ")
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit) or not timestamp.isdigit():
        raise ValueError(f"Git returned no usable engine commit in {source}: {commit!r} {timestamp!r}")
    changed = git("status", "--porcelain", "--untracked-files=normal")
    if changed:
        print(f"Engine source has uncommitted changes: {len(changed.splitlines())} paths differ from commit {commit[:9]}")
    return {"git_hash": commit, "git_timestamp": int(timestamp)}


def graph(source, output, platform, modules, tests=False, target="editor", commit_source=None):
    if platform not in ("linuxbsd", "windows"):
        raise ValueError("Unsupported engine generator platform: " + platform)
    profiles=json.loads((HERE/"target_profiles.json").read_text())
    if target not in profiles:raise ValueError("Unsupported engine target: "+target)
    profile=profiles[target]
    if tests and not profile['tools']:raise ValueError("Tests require editor profile")
    modules=[m for m in modules if m not in profile['excluded_modules']]
    # Registration order must respect the same module/class inheritance edges
    # as the source graph (e.g. FBXDocument derives from GLTFDocument).
    dependencies = {'basis_universal': ['tinyexr'], 'ktx': ['basis_universal'],
                    'msdfgen': ['freetype'], 'vorbis': ['ogg'],
                    'theora': ['ogg', 'vorbis'], 'fbx': ['gltf'],
                    'svg': ['jpg', 'webp'], 'gltf': ['csg', 'gridmap'],
                    'text_server_adv': ['freetype', 'msdfgen', 'svg']}
    frontier, ordered = sorted(modules), []
    stalled = 0
    while frontier:
        current = frontier.pop()
        required = [name for name in dependencies.get(current, []) if name in modules]
        if any(name not in ordered for name in required):
            frontier.insert(0, current)
            stalled += 1
            if stalled > len(frontier):
                raise ValueError('Cyclic engine module registration dependencies')
        else:
            ordered.append(current)
            stalled = 0
    modules = ordered
    jobs = []
    opts = Options(production=False, profiler="none", profiler_sample_callstack=False,
                   profiler_track_memory=False, profiler_record_on_demand=False)
    def paths(pattern):
        return sorted(source.glob(pattern))
    def add(name, helper, function, targets, inputs=(), values=None, extra=()):
        targets = [targets] if isinstance(targets, str) else targets
        jobs.append(dict(name=name, helper=helper, function=function,
                         outputs=[str(output / t) for t in targets],
                         inputs=[str(p) for p in inputs], values=values, extra=[str(p) for p in extra]))
    for name, helper in [("gdvirtual", "core/object/make_virtuals.py"), ("ext_wrappers", "core/extension/make_wrappers.py")]:
        folder = "core/object" if name == "gdvirtual" else "core/extension"
        add(name, helper, "run", f"{folder}/{name}.gen.h", [source / helper])
    for kind, helper in [("gdextension_interface", "make_interface_header"), ("gdextension_interface_dump", "make_interface_dumper")]:
        add(kind, f"core/extension/{helper}.py", "run", f"core/extension/{kind}.gen.h", [source / "core/extension/gdextension_interface.json"])
    support.base_folder = source
    sys.path.insert(0, str(source))
    version = support.get_version_info(".mono", silent=True)
    add("version", "core/core_builders.py", "version_info_builder", "core/version_generated.gen.h", values=[version], extra=[source / "version.py"])
    # The build mirror has no Git data, so the commit is read from the authored source it was copied from.
    commit = git_commit(commit_source or source)
    add("version_hash", "core/core_builders.py", "version_hash_builder", "core/version_hash.gen.cpp", values=[commit])
    add("version_commit", "core/core_builders.py", "version_commit_builder", "core/version_commit.gen.h", values=[commit])
    add("disabled_classes", "core/core_builders.py", "disabled_class_builder", "core/disabled_classes.gen.h", values=[[]])
    add("encryption", "core/core_builders.py", "encryption_key_builder", "core/script_encryption_key.gen.cpp", values=[os.getenv("SCRIPT_AES256_ENCRYPTION_KEY") or os.getenv("GODOT_SCRIPT_ENCRYPTION_KEY")])
    add("certificates", "core/core_builders.py", "make_certs_header", "core/io/certs_compressed.gen.h", [source / "thirdparty/certs/ca-bundle.crt"], values=[True, ""])
    for name, infile in [("authors", "AUTHORS.md"), ("donors", "DONORS.md")]:
        add(name, "core/core_builders.py", f"make_{name}_header", f"core/{name}.gen.h", [source / infile])
    add("license", "core/core_builders.py", "make_license_header", "core/license.gen.h", [source / "COPYRIGHT.txt", source / "LICENSE.txt"])
    add("profiling", "core/profiling/profiling_builders.py", "profiler_gen_builder", "core/profiling/profiling.gen.h")
    add("controller_mappings", "core/input/input_builders.py", "make_default_controller_mappings", "core/input/default_controller_mappings.gen.cpp", [source / "core/input/gamecontrollerdb.txt", source / "core/input/godotcontrollerdb.txt"])
    modpaths = {name: "modules/" + name for name in modules}
    add("modules_enabled", "modules/modules_builders.py", "modules_enabled_builder", "modules/modules_enabled.gen.h", values=[modpaths])
    add("modules_registration", "modules/modules_builders.py", "register_module_types_builder", "modules/register_module_types.gen.cpp", values=[modpaths])
    if tests:
        test_graph=load(HERE/"internal_tests.py").discover(source)
        dependencies=[HERE/"internal_tests.py",HERE/"internal-tests.json"]
        add("tests_force_link","tests/test_builders.py","force_link_builder","tests/force_link.gen.h",values=[test_graph['force_link']],extra=dependencies+[source/"tests"/p for p in test_graph['force_link']])
        add("modules_tests","modules/modules_builders.py","modules_tests_builder","modules/modules_tests.gen.h",[source/p for p in test_graph['module_headers']],extra=dependencies)

    docs = {}
    iconpaths = paths("editor/icons/*.svg")
    for name in modules:
        config = source / "modules" / name / "config.py"
        m = load(config)
        if hasattr(m, "get_doc_path"):
            for cls in m.get_doc_classes():
                docs[cls] = f"modules/{name}/{m.get_doc_path()}"
        if hasattr(m, "get_icons_path"):
            iconpaths += paths(f"modules/{name}/{m.get_icons_path()}/*.svg")
    exporters = sorted(p.parent.parent.name for p in paths("platform/*/export/export.cpp"))
    for plat in ("linuxbsd", "windows"):
        docs[{"linuxbsd":"EditorExportPlatformLinuxBSD", "windows":"EditorExportPlatformWindows"}[plat]] = "platform/" + plat + "/doc_classes"
    add("doc_class_paths", "editor/editor_builders.py", "doc_data_class_path_builder", "editor/doc/doc_data_class_path.gen.h", values=[docs], extra=paths("modules/*/config.py"))
    add("exporters", "editor/editor_builders.py", "register_exporters_builder", "editor/export/register_exporters.gen.cpp", values=[exporters])
    docfiles = paths("doc/classes/*.xml")
    for d in sorted(set(docs.values())):
        docfiles += paths(d + "/*.xml")
    add("documentation", "editor/editor_builders.py", "make_doc_header", "editor/doc/doc_data_compressed.gen.h", sorted(docfiles))
    for category, pattern in [("editor","editor/translations/editor/*"), ("property","editor/translations/properties/*"), ("doc","doc/translations/*"), ("extractable","editor/translations/extractable/*")]:
        add(category + "_translations", "editor/editor_builders.py", "make_translations", [f"editor/translations/{category}_translations.gen.h",f"editor/translations/{category}_translations.gen.cpp"], paths(pattern))
    for name, image in [("splash","splash.png"), ("app_icon","app_icon.png")]:
        add(name,"main/main_builders.py","make_"+name,"main/"+name+".gen.h",[source/"main"/image])
    add("editor_icons","editor/icons/editor_icons_builders.py","make_editor_icons_action","editor/themes/editor_icons.gen.h",iconpaths)
    add("editor_fonts","editor/themes/editor_theme_builders.py","make_fonts_header","editor/themes/builtin_fonts.gen.h",sorted([*paths("thirdparty/fonts/*.ttf"),*paths("thirdparty/fonts/*.otf"),*paths("thirdparty/fonts/*.woff"),*paths("thirdparty/fonts/*.woff2")]))
    add("theme_fonts","scene/theme/default_theme_builders.py","make_fonts_header","scene/theme/default_font.gen.h",[source/"thirdparty/fonts/OpenSans_SemiBold.woff2"])
    add("theme_icons","scene/theme/icons/default_theme_icons_builders.py","make_default_theme_icons_action","scene/theme/default_theme_icons.gen.h",paths("scene/theme/icons/*.svg")+paths("scene/theme/icons/debug_icons/*.svg"))
    add("mono_templates","editor/template_builders.py","make_templates","modules/mono/editor/script_templates/templates.gen.h",paths("modules/mono/editor/script_templates/*/*.cs"))
    apis=sorted(p.parent.parent.name for p in paths("platform/*/api/api.cpp"))
    add("platform_apis","platform/platform_builders.py","register_platform_apis_builder","platform/register_platform_apis.gen.cpp",values=[apis])
    for plat in exporters:
        for svg in paths(f"platform/{plat}/export/*.svg"):
            add("export_icon_"+plat+"_"+svg.stem,"platform/platform_builders.py","export_icon_builder",str(svg.relative_to(source)).replace('.svg','_svg.gen.h'),[svg])
    if "windows" in exporters:
        add("windows_icons","platform/platform_builders.py","windows_default_icons_builder","platform/windows/export/default_icons.gen.h",[source/"platform/windows/godot.ico",source/"platform/windows/godot_console.ico"])
    if "text_server_adv" in modules:
        add("icu_data","modules/text_server_adv/text_server_adv_builders.py","make_icu_data","thirdparty/icu4c/icudata.gen.h",[source/"thirdparty/icu4c/icudt_godot.dat"])
    add("ltc_lut","servers/rendering/storage/make_ltc_lut.py","run","servers/rendering/storage/ltc_lut.gen.h",[source/"servers/rendering/storage/make_ltc_lut.py",source/"servers/rendering/storage/ltc/ltc_lut1.dds",source/"servers/rendering/storage/ltc/ltc_lut2.dds"])
    for kind,png in [("area","AreaTex.png"),("search","SearchTex.png")]:
        add("smaa_"+kind,"xmake/generators/smaa.py",kind,"servers/rendering/renderer_rd/effects/smaa_"+kind+"_tex.gen.h",[source/"thirdparty/smaa"/png])
    shaders=paths("servers/rendering/renderer_rd/shaders/**/*.glsl")
    for name in ("betsy","lightmapper_rd"):
        if name in modules:
            shaders+=paths("modules/"+name+"/*.glsl")
    for shader in shaders:
        rel, builder = shader_identity(shader, source)
        add("shader_"+rel,"glsl_builders.py",builder,rel+".gen.h",[shader],extra=sorted(shader_dependencies(shader, root=source)))
    if not profile['tools']:
        editor_jobs={'doc_class_paths','exporters','documentation','editor_translations','property_translations',
                     'doc_translations','extractable_translations','editor_icons','editor_fonts','mono_templates','windows_icons'}
        jobs=[j for j in jobs if j['name'] not in editor_jobs and not j['name'].startswith('export_icon_')]
        opts['target_profile']=target
    return jobs, opts


def generator_dependency_identity(path):
    # Immutable graph bundles move without changing their helper bytes. Their
    # checkout address is not an input to generation; retain each helper's
    # relative identity and content instead. Authored input/output paths remain
    # in the job/digest because algorithms can legitimately use those paths.
    try:
        return "@generator/" + path.relative_to(HERE).as_posix()
    except ValueError:
        return str(path)


def linked_path(path):
    """Symlinks and Windows directory junctions/reparse points are not owned output."""
    if path.is_symlink():
        return True
    try:
        attributes = getattr(path.lstat(), 'st_file_attributes', 0)
    except FileNotFoundError:
        return False
    return bool(attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def validate_output_root(output):
    # Keep the caller's lexical identity until links have been checked. In
    # particular, resolve() would erase a root alias before execute sees it.
    root = Path(output).absolute()
    if '..' in root.parts:
        raise ValueError(f"Unsafe generated output ownership path: {output}")
    for p in (root, *root.parents):
        if linked_path(p):
            raise ValueError(f"Unsafe generated output ownership path: {output} "
                             f"({p} is a symlink or junction; pass the physical path of the output root instead)")
    return root


def validate_output_path(filename, output):
    """Reject escaped or linked ownership paths before any generator mutation."""
    root = validate_output_root(output)
    candidate = Path(filename).absolute()
    if ".." in candidate.parts or candidate == root or not candidate.is_relative_to(root):
        raise ValueError(f"Unsafe generated output ownership path: {filename}")
    current = candidate
    while True:
        if linked_path(current):
            raise ValueError(f"Unsafe generated output ownership path: {filename}")
        if current == root:
            break
        current = current.parent
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Unsafe generated output ownership path: {filename}")


def execute(source, output, jobs, opts):
    receipt_path=output/".egp-generator-state.json"
    validate_output_path(receipt_path, output)
    previous=json.loads(receipt_path.read_text()) if receipt_path.is_file() else {}
    # Validate the complete current/prior ownership set before pruning obsolete
    # outputs or running even the first builder. Active job names do not make
    # their previous outputs safe, and parent symlinks are ownership escapes too.
    for job in jobs:
        for filename in job['outputs']:
            validate_output_path(filename, output)
    for entry in previous.values():
        if isinstance(entry, dict):
            for filename in entry.get('outputs', {}):
                validate_output_path(filename, output)
    state={}; rebuilt=[]
    active_names = {job['name'] for job in jobs}
    removed = []
    for name, entry in previous.items():
        if name in active_names or not isinstance(entry, dict):
            continue
        for filename in entry.get('outputs', {}):
            obsolete = Path(filename)
            if obsolete.is_file():
                obsolete.unlink()
                removed.append(filename)
    for job in jobs:
        helper=source/job['helper']
        if job['helper'].startswith('xmake/generators/'):
            helper=HERE/'generators'/Path(job['helper']).name
        inputs=[Path(p) for p in job['inputs']]
        h=hashlib.sha256(json.dumps({'job':job,'options':opts},sort_keys=True).encode())
        for dep in sorted(set([helper,HERE/'generate.py',HERE/'target_profiles.json',HERE/'generators/support.py',*inputs,*map(Path,job['extra'])]), key=generator_dependency_identity):
            h.update(generator_dependency_identity(dep).encode());h.update(dep.read_bytes())
        digest=h.hexdigest();outputs=[Path(p) for p in job['outputs']]
        prior = previous.get(job['name'])
        output_hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs if p.is_file()}
        if isinstance(prior, dict) and prior.get('input') == digest and prior.get('outputs') == output_hashes and len(output_hashes) == len(outputs):
            state[job['name']] = prior
            continue
        for p in outputs:p.parent.mkdir(parents=True,exist_ok=True)
        module=load(helper);fn=getattr(module,job['function'])
        if job['helper']=='glsl_builders.py':
            fn(str(outputs[0]),str(inputs[0]))
        else:
            args=[Input(str(p)) for p in inputs]
            if job['values'] is not None:args += [Value(v) for v in job['values']]
            fn([str(p) for p in outputs],args,opts)
        rebuilt.append(job['name'])
        state[job['name']] = {'input': digest, 'outputs': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs}}
    receipt_path.write_text(json.dumps(state,indent=2)+'\n')
    print(json.dumps({'jobs':len(jobs),'regenerated':rebuilt,'removed':removed,'output':str(output)},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--platform',choices=['linuxbsd','windows'],default='linuxbsd')
    p.add_argument('--modules',default='')
    p.add_argument('--describe',action='store_true')
    p.add_argument('--commit-source',type=Path,help='authored engine checkout that names the commit (default: --source)')
    p.add_argument('--tests',action='store_true')
    p.add_argument('--target',choices=['editor','template_debug','template_release'],default='editor')
    a=p.parse_args();source=a.source.resolve();output=validate_output_root(a.output).resolve()
    modules=a.modules.split(',') if a.modules else sorted(p.name for p in (source/'modules').iterdir() if (p/'register_types.h').is_file() and (p/'config.py').is_file())
    os.chdir(source)
    commit={'commit_source':a.commit_source.resolve()} if a.commit_source else {}
    jobs,opts=graph(source,output,a.platform,modules,a.tests,a.target,**commit)
    if a.describe:
        descriptions=[{k:v for k,v in j.items() if k != 'values'} for j in jobs]
        print(json.dumps({'jobs':descriptions,'modules':modules,'generated_sources':[s for j in jobs for s in j['outputs'] if s.endswith('.cpp')]},indent=2))
    else:
        execute(source,output,jobs,opts)
