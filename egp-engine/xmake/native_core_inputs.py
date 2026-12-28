"""Plan native non-module jobs and explicitly generate the self-contained subset."""

import ast
import hashlib
import json
import re
from pathlib import Path

import native_generate


def _editor_metadata(config):
    # Read the selected modules' literal asset declarations without running config.py.
    result = {}
    for node in ast.parse(config.read_text(encoding="utf-8"), filename=str(config)).body:
        if isinstance(node, ast.FunctionDef) and node.name in {"get_doc_path", "get_doc_classes", "get_icons_path"}:
            if len(node.body) != 1 or not isinstance(node.body[0], ast.Return):
                raise ValueError(f"expected literal asset metadata: {config}:{node.name}")
            result[node.name] = ast.literal_eval(node.body[0].value)
    return result


def plan(source: Path, output: Path, selection: dict, commit: dict, inventory: Path):
    """Return generate.execute-compatible jobs, options and a disabled input receipt.

    The caller supplies the matched authored engine revision and integration
    inventory. Never infer either from a generated mirror or the working directory.
    """
    if not selection.get("service_profile"):
        raise ValueError("native platform selection required")
    native_generate._validate(source, selection)
    revision, timestamp = commit.get("git_hash"), commit.get("git_timestamp")
    if not re.fullmatch("[0-9a-f]{40}", revision or "") or type(timestamp) is not int or timestamp < 0:
        raise ValueError("expected engine commit and Unix timestamp")

    # Use only trusted helper APIs. graph() would select legacy defaults and
    # git_commit() would probe the mirror instead of using the supplied identity.
    import generate as gen

    name = selection["name"]
    tools = name == "native_editor"
    services = selection["service_profile"]
    if services.get("tools") is not tools or services.get("debug_features") is not (name != "native_template_release"):
        raise ValueError("service feature mismatch")
    if services.get("mode") != (None if tools else selection["mode"]):
        raise ValueError("service mode mismatch")
    modules = selection["modules"]
    version = gen.load(source / "version.py")
    info = {key: getattr(version, key) for key in (
        "short_name", "name", "major", "minor", "patch", "status", "module_config", "website"
    )}
    if "mono" in info["module_config"].lower():
        raise ValueError("expected the unbranded source version")
    info.update(build="custom_build", docs_branch=version.docs)
    identity = {"git_hash": revision, "git_timestamp": timestamp}
    opts = gen.Options(production=False, profiler="none", profiler_sample_callstack=False,
                       profiler_track_memory=False, profiler_record_on_demand=False,
                       target_profile=name, native_mode=selection["mode"], native_platform=selection["platform"])
    jobs = []

    def paths(pattern):
        return sorted(p for p in source.glob(pattern) if p.is_file())

    def add(key, helper, function, targets, inputs=(), values=None, extra=()):
        outputs = [targets] if isinstance(targets, str) else targets
        for required in (source / helper, *inputs, *extra):
            if not required.is_file():
                raise ValueError(f"missing {key} input: {required}")
        jobs.append(dict(name=key, helper=helper, function=function,
                         outputs=[str(output / item) for item in outputs],
                         inputs=list(map(str, inputs)), values=values, extra=list(map(str, extra))))

    core = "core/core_builders.py"
    add("version", core, "version_info_builder", "core/version_generated.gen.h",
        values=[info], extra=[source / "version.py"])
    add("version_hash", core, "version_hash_builder", "core/version_hash.gen.cpp", values=[identity])
    add("version_commit", core, "version_commit_builder", "core/version_commit.gen.h", values=[identity])
    add("disabled_classes", core, "disabled_class_builder", "core/disabled_classes.gen.h", values=[[]])
    for key in ("authors", "donors"):
        add(key, core, f"make_{key}_header", f"core/{key}.gen.h", [source / (key.upper() + ".md")])
    notices = [source / "COPYRIGHT.txt", source / "LICENSE.txt"]
    add("license", core, "make_license_header", "core/license.gen.h", notices)
    add("profiling", "core/profiling/profiling_builders.py", "profiler_gen_builder", "core/profiling/profiling.gen.h")
    add("controller_mappings", "core/input/input_builders.py", "make_default_controller_mappings",
        "core/input/default_controller_mappings.gen.cpp",
        [source / "core/input" / file for file in ("gamecontrollerdb.txt", "godotcontrollerdb.txt")])
    for key, folder, helper in (("gdvirtual", "core/object", "make_virtuals"),
                                ("ext_wrappers", "core/extension", "make_wrappers")):
        script = f"{folder}/{helper}.py"
        add(key, script, "run", f"{folder}/{key}.gen.h", [source / script])
    for key, helper in (("gdextension_interface", "make_interface_header"),
                        ("gdextension_interface_dump", "make_interface_dumper")):
        add(key, f"core/extension/{helper}.py", "run", f"core/extension/{key}.gen.h",
            [source / "core/extension/gdextension_interface.json"])

    platform = "platform/platform_builders.py"
    desktops = ("linuxbsd", "windows")
    apis = [p for p in desktops if (source / "platform" / p / "api/api.cpp").is_file()]
    add("platform_apis", platform, "register_platform_apis_builder", "platform/register_platform_apis.gen.cpp",
        values=[apis])
    for key in ("splash", "app_icon"):
        add(key, "main/main_builders.py", "make_" + key, f"main/{key}.gen.h", [source / f"main/{key}.png"])
    add("theme_fonts", "scene/theme/default_theme_builders.py", "make_fonts_header",
        "scene/theme/default_font.gen.h", [source / "thirdparty/fonts/OpenSans_SemiBold.woff2"])
    add("theme_icons", "scene/theme/icons/default_theme_icons_builders.py", "make_default_theme_icons_action",
        "scene/theme/default_theme_icons.gen.h", paths("scene/theme/icons/*.svg") + paths("scene/theme/icons/debug_icons/*.svg"))

    if tools:
        editor = "editor/editor_builders.py"
        docs = {"EditorExportPlatformLinuxBSD": "platform/linuxbsd/doc_classes",
                "EditorExportPlatformWindows": "platform/windows/doc_classes"}
        icons = paths("editor/icons/*.svg")
        configs = [source / "modules" / module / "config.py" for module in modules]
        for module, config in zip(modules, configs):
            data = _editor_metadata(config)
            if "get_doc_path" in data:
                for cls in data["get_doc_classes"]:
                    docs[cls] = f"modules/{module}/{data['get_doc_path']}"
            if "get_icons_path" in data:
                icons += paths(f"modules/{module}/{data['get_icons_path']}/*.svg")
        add("doc_class_paths", editor, "doc_data_class_path_builder", "editor/doc/doc_data_class_path.gen.h",
            values=[docs], extra=configs)
        xml = paths("doc/classes/*.xml")
        for directory in sorted(set(docs.values())):
            xml += paths(directory + "/*.xml")
        add("documentation", editor, "make_doc_header", "editor/doc/doc_data_compressed.gen.h", sorted(xml))
        for key, folder in (("editor", "editor/translations/editor"), ("property", "editor/translations/properties"),
                            ("doc", "doc/translations"), ("extractable", "editor/translations/extractable")):
            add(key + "_translations", editor, "make_translations",
                [f"editor/translations/{key}_translations.gen.{ext}" for ext in ("h", "cpp")], paths(folder + "/*"))
        add("editor_icons", "editor/icons/editor_icons_builders.py", "make_editor_icons_action",
            "editor/themes/editor_icons.gen.h", icons, extra=configs)
        fonts = sorted(p for ext in ("ttf", "otf", "woff", "woff2") for p in paths(f"thirdparty/fonts/*.{ext}"))
        add("editor_fonts", "editor/themes/editor_theme_builders.py", "make_fonts_header",
            "editor/themes/builtin_fonts.gen.h", fonts)
        add("exporters", editor, "register_exporters_builder", "editor/export/register_exporters.gen.cpp",
            values=[list(desktops)], extra=[source / f"platform/{p}/export/export.cpp" for p in desktops])
        for desktop in desktops:
            for svg in paths(f"platform/{desktop}/export/*.svg"):
                add(f"export_icon_{desktop}_{svg.stem}", platform, "export_icon_builder",
                    svg.relative_to(source).as_posix().removesuffix(".svg") + "_svg.gen.h", [svg])
        add("windows_icons", platform, "windows_default_icons_builder", "platform/windows/export/default_icons.gen.h",
            [source / "platform/windows" / file for file in ("godot.ico", "godot_console.ico")])

    if "text_server_adv" in modules:
        add("icu_data", "modules/text_server_adv/text_server_adv_builders.py", "make_icu_data",
            "thirdparty/icu4c/icudata.gen.h", [source / "thirdparty/icu4c/icudt_godot.dat"])
    storage = "servers/rendering/storage"
    add("ltc_lut", storage + "/make_ltc_lut.py", "run", storage + "/ltc_lut.gen.h",
        [source / storage / f for f in ("make_ltc_lut.py", "ltc/ltc_lut1.dds", "ltc/ltc_lut2.dds")])
    for kind, png in (("area", "AreaTex.png"), ("search", "SearchTex.png")):
        add("smaa_" + kind, "xmake/generators/smaa.py", kind,
            f"servers/rendering/renderer_rd/effects/smaa_{kind}_tex.gen.h", [source / "thirdparty/smaa" / png])
    shaders = paths("servers/rendering/renderer_rd/shaders/**/*.glsl")
    for module in ("betsy", "lightmapper_rd"):
        if module in modules:
            shaders += paths(f"modules/{module}/*.glsl")
    for shader in shaders:
        relative, builder = gen.shader_identity(shader, source)
        add("shader_" + relative, "glsl_builders.py", builder, relative + ".gen.h", [shader],
            extra=sorted(gen.shader_dependencies(shader, root=source)))

    outputs = [Path(item).relative_to(output).as_posix() for job in jobs for item in job["outputs"]]
    if len(outputs) != len(set(outputs)):
        raise ValueError("duplicate native core output")
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (*notices, source / "thirdparty/README.md", inventory)}
    opts["native_input_sha256"] = hashes
    opts["native_planner_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    receipt = dict(name=name, mode=selection["mode"], platform=selection["platform"], product_enabled=False,
                   version=info, commit=identity, input_sha256=hashes, modules=list(modules),
                   outputs=outputs, generated_sources=[p for p in outputs if p.endswith(".cpp")])
    return jobs, opts, receipt


def _compose(kind, source, output, selection, commit, inventory, jobs, receipt):
    """Accept only an exact, verified subset of the original plan."""
    import shutil

    compression = kind == "compression"
    deferred = receipt["deferred_jobs"]
    subset = [job for job in jobs if job["name"] in deferred
              and job["name"].startswith("shader_") == (kind == "shader")]
    if not subset:
        return
    expected = [Path(path).relative_to(output).as_posix() for job in subset for path in job["outputs"]]
    stage = output / "compression" if compression else output
    try:
        if compression:
            import native_compression_inputs as helper
        else:
            import native_shader_inputs as helper
    except ModuleNotFoundError as exc:
        if exc.name != f"native_{kind}_inputs":
            raise
        for job in subset:
            deferred[job["name"]] = f"missing {kind} helper"
        return

    if compression:
        try:
            result = helper.generate(source, stage, selection, commit, inventory)
        except RuntimeError as exc:
            # The helper wraps a missing fallback provider before creating its leaf.
            if stage.exists() or not isinstance(exc.__cause__, ImportError) or exc.__cause__.name != "zstandard":
                raise
            return
        if (result["configuration_id"] != receipt["configuration_id"]
                or result["compression_status"] != "complete" or result["missing_outputs"]):
            raise ValueError("inconsistent native compression receipt")
        receipt["compression_provider"] = result["provider"]
    else:
        result = helper.generate(source, output, jobs)
        if result["generation_status"] != "complete":
            raise ValueError("inconsistent native shader receipt")

    if (result["product_enabled"] is not False or result["produced_outputs"] != expected
            or set(result["output_sha256"]) != set(expected)):
        raise ValueError(f"unexpected native {kind} outputs")
    for name in expected:
        target = output / name
        if compression:
            # Translation C++ includes its staged header by absolute path.
            # Keep the helper tree intact and materialize the manifest paths.
            target.parent.mkdir(parents=True, exist_ok=True)
            with (stage / name).open("rb") as src, target.open("xb") as dest:
                shutil.copyfileobj(src, dest)
        with target.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if not target.stat().st_size or digest != result["output_sha256"][name]:
            raise ValueError(f"invalid native {kind} output: {name}")

    receipt["output_sha256"].update(result["output_sha256"])
    # The manifest consumes both partitions in original plan order.
    for job in subset:
        del deferred[job["name"]]
    receipt["produced_outputs"] = [p for p in receipt["outputs"] if p in receipt["output_sha256"]]
    receipt["missing_outputs"] = [p for p in receipt["outputs"] if p not in receipt["output_sha256"]]


def generate(source: Path, output: Path, selection: dict, commit: dict, inventory: Path, *, full: bool = False):
    """Generate into a fresh native output leaf or its module-only staging tree.

    No comparison cache is loaded or pruned. The plan remains the full list,
    while produced_outputs names only verified files written by this call.
    Set full=True only in a dedicated single-threaded generator process.
    """
    import generate as gen

    if not output.is_absolute() or ".egp-data" not in output.parent.parts:
        raise ValueError("expected an absolute native output below .egp-data")
    output = gen.validate_output_root(output)
    source = source.resolve()
    jobs, opts, receipt = plan(source, output, selection, commit, inventory)
    record = output / "core-generation.json"
    for path in [record, *(output / name for name in receipt["outputs"])]:
        gen.validate_output_path(path, output)
        if path.exists():
            raise FileExistsError(f"native output already exists: {path}")

    # The shader builders resolve some includes relative to the process cwd.
    # Compression jobs need a separately qualified Python Zstandard provider.
    deferred = {}
    builders = {}
    runnable = []
    for job in jobs:
        name = job["name"]
        if name.startswith("shader_"):
            deferred[name] = "requires engine-relative shader execution"
            continue
        if name in {"gdextension_interface_dump", "documentation"} or name.endswith("_translations"):
            deferred[name] = "requires Zstandard provider"
            continue
        helper = job["helper"]
        if helper not in builders:
            builders[helper] = gen.load(source / helper)
        builder = getattr(builders[helper], job["function"], None)
        if not callable(builder):
            raise ValueError(f"missing native generator: {helper}:{job['function']}")
        runnable.append((job, builder))

    identity = json.dumps({"plan": receipt, "options": opts, "selection": selection},
                          sort_keys=True, separators=(",", ":")).encode()
    receipt.update(configuration_id=hashlib.sha256(identity).hexdigest(),
                   generation_status="incomplete", produced_outputs=[], missing_outputs=list(receipt["outputs"]),
                   output_sha256={}, deferred_jobs=deferred)
    output.mkdir(parents=True, exist_ok=True)
    with record.open("x", encoding="utf-8") as file:
        json.dump(receipt, file, sort_keys=True)

    try:
        for job, builder in runnable:
            for filename in job["outputs"]:
                Path(filename).parent.mkdir(parents=True, exist_ok=True)
            args = [gen.Input(path) for path in job["inputs"]]
            args.extend(gen.Value(value) for value in job["values"] or ())
            builder(job["outputs"], args, opts)
            for filename in job["outputs"]:
                path = Path(filename)
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(f"missing native generator output: {path}")
                relative = path.relative_to(output).as_posix()
                with path.open("rb") as file:
                    receipt["output_sha256"][relative] = hashlib.file_digest(file, "sha256").hexdigest()
                receipt["produced_outputs"].append(relative)
                receipt["missing_outputs"].remove(relative)
    except (Exception, SystemExit) as error:
        receipt.update(generation_status="failed", failed_job=job["name"])
        record.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        raise RuntimeError(f"native generation failed: {job['name']}") from error

    if full is True:
        for kind in ("compression", "shader"):
            try:
                _compose(kind, source, output, selection, commit, inventory, jobs, receipt)
            except (Exception, SystemExit) as error:
                receipt.update(generation_status="failed", failed_job=kind)
                record.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
                raise RuntimeError(f"native generation failed: {kind}") from error

    receipt["generation_status"] = "partial" if receipt["missing_outputs"] else "complete"
    record.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
    return receipt
