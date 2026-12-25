#!/usr/bin/env python3
"""Export one game from a request written by make_export_request.py. Standard library plus managed/ only.

    export_game.py plan    --request REQUEST.json
    export_game.py execute --request REQUEST.json --work DIR

"plan" changes nothing: it re-hashes every input of the request (make_export_request.py check), checks that
this host may run the export and prints what "execute" would do.

"execute" exports into DIR, which must not exist yet:
  1. re-hashes every input of the request and refuses on any difference;
  2. checks the host at the moment of execution: a Linux request runs only on Linux; a Windows request runs
     only on the Windows server it names (managed/runner_eligibility.py reads the computer name and the NT
     product type through Windows APIs; a desktop, product type 1, is refused);
  3. copies the project, the addons and the offline NuGet feeds (the build's feed and the runtime packs) into
     DIR and checks each copy's sha256; with "no_focus" in the request it sets display/window/size/no_focus=true
     in the scratch project.godot only;
  4. writes NuGet.Config and export_presets.cfg (the request's two templates as custom templates), then runs
     dotnet --version and --list-runtimes (.NET 11 contract), dotnet build -c Export<Mode>, editor --import and
     editor --export-<mode>, headless, each with its own log; any non-zero exit, "ERROR:" line or
     NU/NETSDK/MSB/CS error fails the export;
  5. checks the package: <name>(.x86_64|.exe) byte-equal to the request's template of the mode, <name>.pck
     beside it, the Windows console launcher byte-equal to the request's, the Mono payload (GodotSharp.dll,
     the game assembly and its .NET 11 runtimeconfig), and every native library the addons' .gdextension files
     select for this platform and mode present with its sha256; license and notice files of the project and
     the addons are copied under licenses/;
  6. re-hashes the inputs again, writes package.zip and package-receipt.json once (never overwritten).

The receipt (state EXPORTED_RUNTIME_PENDING) is printed as JSON; the last line is
"EXPORTED GAME <zip> sha256 <hex> receipt <path>". Running the game is the gate's work, not this file's.
On failure the last line is "EXPORT GAME FAILED: <reason>" and the exit status is 1.
"""
import argparse
import configparser
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
# Explicit paths: under "python -I" the script's own folder is not on sys.path.
sys.path[:0] = [str(HERE), str(HERE.parent / "managed")]
import dotnet_contract  # noqa: E402
import make_export_request  # noqa: E402

ERROR_LINE = re.compile(r"^(?:SCRIPT )?ERROR:|error (?:NU|NETSDK|MSB|CS)\d+", re.M)
NOTICE_NAMES = ("LICENSE", "LICENCE", "COPYING", "NOTICE")
TIMEOUT = 1800


class ExportError(Exception):
    pass


def sha(path):
    return make_export_request.sha(path)


def relative(value):
    """A request path inside its root; never absolute, never '..'."""
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or ".." in p.parts or "\\" in value or ":" in value:
        raise ExportError("unsafe path in the request: " + value)
    return Path(*p.parts)


def host_platform():
    return {"linux": "linux", "win32": "windows"}.get(sys.platform)


def eligibility_reader():
    """managed/runner_eligibility.py of this source tree, loaded by path; its sha256 goes into the receipt."""
    path = HERE.parent / "managed" / "runner_eligibility.py"
    if path.is_symlink() or not path.is_file():
        raise ExportError("managed/runner_eligibility.py is missing")
    spec = importlib.util.spec_from_file_location("egp_export_game_eligibility", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, sha(path)


def execution_host(request):
    """Admit this host for the request, read now, never from the request's own claims."""
    wanted = request["platform"]
    if host_platform() != wanted:
        raise ExportError(f"a {wanted} export runs only on {wanted}; this host is {sys.platform}")
    if wanted == "linux":
        return {"platform": "linux", "rule": "native Linux"}
    reader, digest = eligibility_reader()
    try:
        proof = reader.check("windows", request.get("execution_host", {}).get("expected_host"))
    except (OSError, ValueError, RuntimeError) as error:
        raise ExportError("Windows host refused: " + str(error))
    return {**proof, "reader_sha256": digest}


def inputs_unchanged(request_path, request_digest, when):
    if sha(request_path) != request_digest:
        raise ExportError(f"the request file changed {when}")
    import contextlib
    import io
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = make_export_request.check(argparse.Namespace(request=Path(request_path)))
    lines = buffer.getvalue().splitlines()
    if code != 0:
        raise ExportError(f"inputs changed {when}: " + "; ".join(lines[:6]))


def assembly_name(settings):
    """[dotnet] project/assembly_name of project.godot, or "". Not an ini file: values such as the input map run over
    several lines, which configparser refuses, so only the one line is read."""
    section = re.search(r"^\[dotnet\]\s*$(.*?)(?=^\[|\Z)", settings, re.M | re.S)
    found = section and re.search(r'^project/assembly_name\s*=\s*"([^"]*)"', section.group(1), re.M)
    return found.group(1) if found else ""


def game_files(request):
    """Names, the project's .csproj and the game assembly, all read from the request."""
    project_files = {row["path"] for row in request["project"]["files"]}
    projects = sorted(p for p in project_files if "/" not in p and p.endswith(".csproj"))
    if len(projects) != 1:
        raise ExportError(f"the project needs exactly one .csproj at its root; found {projects or 'none'}")
    assembly = assembly_name((Path(request["project"]["root"]) / "project.godot").read_text(encoding="utf-8", errors="replace"))
    assembly = assembly or projects[0][:-len(".csproj")]
    suffix = ".exe" if request["platform"] == "windows" else ".x86_64"
    name = request["executable"]
    return {"csproj": projects[0], "assembly": assembly, "executable": name + suffix, "pck": name + ".pck",
            "console": name + ".console.exe" if request["platform"] == "windows" else None}


def selected_natives(request):
    """{addons-relative path: sha256} of every library and dependency the addons' .gdextension files select for
    this platform and mode (x86_64), the same selection the editor's export makes."""
    platform, mode = request["platform"], request["mode"]
    addon_root = Path(request["addons"]["root"])
    hashes = {row["path"]: row["sha256"] for row in request["addons"]["files"]}
    selected = {}
    for row in request["addons"]["files"]:
        if not row["path"].endswith(".gdextension"):
            continue
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string((addon_root / row["path"]).read_text(encoding="utf-8", errors="replace"))
        for section in ("libraries", "dependencies"):
            if not parser.has_section(section):
                continue
            for key, value in parser.items(section):
                tags = set(key.split("."))
                if platform not in tags or "editor" in tags:
                    continue
                if tags & {"debug", "release", "template_debug", "template_release"} and not tags & {mode, "template_" + mode}:
                    continue
                if tags & {"x86_32", "arm64", "arm32", "rv64", "universal"}:
                    continue
                for target in re.findall(r'"res://addons/([^"]+)"', value):
                    if target not in hashes:
                        raise ExportError(f"{row['path']} selects {target}, which is not in the request's addons")
                    selected[target] = hashes[target]
    if not selected:
        raise ExportError(f"no addon .gdextension selects a {platform} {mode} library")
    return selected


def plan(request_path):
    request_path = Path(request_path)
    request = json.loads(request_path.read_text(encoding="utf-8"))
    if request.get("schema") != 1 or request.get("kind") != "egp-exported-game-request":
        raise ExportError("not an exported-game request (make_export_request.py writes one)")
    inputs_unchanged(request_path, sha(request_path), "before the export")
    host = execution_host(request)
    names = game_files(request)
    natives = selected_natives(request)
    return request, {"request": str(request_path), "request_sha256": sha(request_path), "host": host, "source": request["source"],
                     "platform": request["platform"], "mode": request["mode"],
                     "template": request["templates"][request["mode"]], "names": names, "natives": natives,
                     "no_focus": request["no_focus"]}


def copy_checked(source, destination, digest):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    if sha(destination) != digest:
        raise ExportError(f"{source} changed while it was copied")


def with_no_focus(settings):
    """Project settings text with display/window/size/no_focus=true, for a test run on a shared host."""
    lines = settings.splitlines(keepends=True)
    newline = "\r\n" if settings.endswith("\r\n") else "\n"
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += newline
    start = next((i for i, line in enumerate(lines) if line.strip() == "[display]"), None)
    if start is None:
        return "".join(lines) + newline + "[display]" + newline + newline + "window/size/no_focus=true" + newline
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for i in range(start + 1, end):
        if re.match(r"window/size/no_focus\s*=", lines[i]):
            lines[i] = "window/size/no_focus=true" + newline
            return "".join(lines)
    lines.insert(start + 1, "window/size/no_focus=true" + newline)
    return "".join(lines)


def pathmap(root, mapped, seen=()):
    """PathMap pairs for one build root, so no host path reaches a shipped assembly. Roslyn matches prefixes
    ordinally, and Windows tools may spell the root in another case or with the other separator: map the given,
    absolute and resolved spellings and every spelling seen in the arguments."""
    spellings = {str(root), os.path.abspath(root), str(Path(root).resolve())}
    if os.name == "nt":
        keys = {s.rstrip("/\\").replace("/", "\\").lower() for s in spellings}
        for value in seen:
            value = str(value)
            for part in {value, value.split("=", 1)[-1]}:
                part = part.strip('"')
                norm = part.replace("/", "\\").lower()
                for key in keys:
                    if norm.startswith(key) and (len(norm) == len(key) or norm[len(key)] == "\\"):
                        spellings.add(part[:len(key)])
        spellings |= {s[0].swapcase() + s[1:] for s in spellings if s[1:2] == ":"}
        spellings |= {s.replace("\\", "/") for s in spellings} | {s.replace("/", "\\") for s in spellings}
    pairs = [s.rstrip("/\\") + "=" + mapped for s in sorted(spellings)]
    if any("," in pair or ";" in pair for pair in pairs):
        raise ExportError("the work folder must not contain ',' or ';' (MSBuild PathMap)")
    return ",".join(pairs)


def is_notice(rel):
    return "licenses" in rel.parts or rel.name.upper().startswith(NOTICE_NAMES)


def execute(request_path, work):
    request_path = Path(request_path)
    work = Path(work)
    request_digest = sha(request_path)
    request, p = plan(request_path)
    if not work.is_absolute():
        raise ExportError("--work must be an absolute path")
    if work.exists():
        raise ExportError(f"{work} exists; an export never reuses or overwrites a folder")
    p["host"] = execution_host(request)
    names = p["names"]
    project, package, feed, packs = work / "project", work / "package", work / "feed", work / "runtime-packs"
    for folder in (project, package, feed, packs, work / "home", work / "logs"):
        folder.mkdir(parents=True)

    project_root, addon_root = Path(request["project"]["root"]), Path(request["addons"]["root"])
    for row in request["project"]["files"]:
        copy_checked(project_root / relative(row["path"]), project / relative(row["path"]), row["sha256"])
    for row in request["addons"]["files"]:
        target = project / "addons" / relative(row["path"])
        if target.exists():
            raise ExportError(f"the project already has addons/{row['path']}; the addons come only from the request's addons folder")
        copy_checked(addon_root / relative(row["path"]), target, row["sha256"])
    for key, folder in (("feed", feed), ("runtime_packs", packs)):
        for row in request[key]["files"]:
            copy_checked(Path(request[key]["root"]) / relative(row["path"]), folder / relative(row["path"]), row["sha256"])
    if request["no_focus"]:
        settings = project / "project.godot"
        with settings.open(newline="") as stream:
            authored = stream.read()
        with settings.open("w", newline="") as stream:
            stream.write(with_no_focus(authored))

    from xml.sax.saxutils import escape
    (project / "NuGet.Config").write_text('<?xml version="1.0" encoding="utf-8"?>\n<configuration><packageSources><clear />'
                                          + "".join(f'<add key="{k}" value="{escape(str(v), {chr(34): "&quot;"})}" />' for k, v in (("egp", feed), ("runtime-packs", packs)))
                                          + "</packageSources></configuration>\n", encoding="utf-8")
    q = lambda value: json.dumps(str(value).replace("\\", "/"))
    preset = "EGP export"
    presets = ("[preset.0]\n\nname=" + q(preset) + "\nplatform=" + q("Windows Desktop" if p["platform"] == "windows" else "Linux")
               + '\nrunnable=true\nexport_filter="all_resources"\ninclude_filter=""\nexclude_filter=""\nexport_path=""\n\n[preset.0.options]\n\n'
               + "custom_template/debug=" + q(request["templates"]["debug"]["path"]) + "\ncustom_template/release=" + q(request["templates"]["release"]["path"])
               + '\nbinary_format/architecture="x86_64"\nbinary_format/embed_pck=false\ndotnet/embed_build_outputs=false\n'
               + ('application/modify_resources=false\n' if p["platform"] == "windows" else ""))
    (project / "export_presets.cfg").write_text(presets, encoding="utf-8")

    dotnet, editor = request["dotnet"]["path"], request["editor"]["path"]
    home = work / "home"
    env = dict(os.environ, DOTNET_EnableDiagnostics="0", DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1", DOTNET_NOLOGO="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", DOTNET_CLI_USE_MSBUILD_SERVER="0", MSBUILDDISABLENODEREUSE="1", UseSharedCompilation="false",
               DOTNET_ROOT=str(Path(dotnet).parent), DOTNET_ROLL_FORWARD="LatestPatch", DOTNET_MULTILEVEL_LOOKUP="0",
               DOTNET_GENERATE_ASPNET_CERTIFICATE="false", DOTNET_CLI_HOME=str(home), NUGET_PACKAGES=str(work / "nuget"),
               HOME=str(home), XDG_DATA_HOME=str(home / "data"), XDG_CONFIG_HOME=str(home / "config"), XDG_CACHE_HOME=str(home / "cache"),
               Deterministic="true", ContinuousIntegrationBuild="true", PathMap=pathmap(work, "/_/", [project, dotnet, editor]))
    if p["platform"] == "windows":
        env.update(APPDATA=str(home / "roaming"), LOCALAPPDATA=str(home / "local"), USERPROFILE=str(home))
    env["PATH"] = str(Path(dotnet).parent) + os.pathsep + env.get("PATH", "")
    commands = []

    def run(label, args):
        out, err = work / "logs" / (label + ".stdout.log"), work / "logs" / (label + ".stderr.log")
        with out.open("wb") as stdout, err.open("wb") as stderr:
            try:
                code = subprocess.run([str(a) for a in args], cwd=project, env=env, stdout=stdout, stderr=stderr, timeout=TIMEOUT).returncode
            except subprocess.TimeoutExpired:
                code = 124
        commands.append({"stage": label, "command": [str(a) for a in args], "exit": code, "stdout": str(out), "stderr": str(err)})
        text = out.read_text(encoding="utf-8", errors="replace") + "\n" + err.read_text(encoding="utf-8", errors="replace")
        for issues in sorted(work.rglob("msbuild_issues.csv")):
            text += "\n" + issues.read_text(encoding="utf-8", errors="replace")
        errors = [line.strip() for line in text.splitlines() if ERROR_LINE.search(line)]
        if code or errors:
            raise ExportError(f"{label} failed (exit {code}); " + ("; ".join(errors[:4]) or "no error line") + f"; logs in {work / 'logs'}")
        return text

    dotnet_contract.sdk_version(run("dotnet-version", [dotnet, "--version"]).strip())
    dotnet_contract.runtime_list(run("dotnet-runtimes", [dotnet, "--list-runtimes"]))
    configuration = "ExportRelease" if p["mode"] == "release" else "ExportDebug"
    run("dotnet-build", [dotnet, "build", project / names["csproj"], "-c", configuration, "--nologo", "--disable-build-servers",
                         "-p:UseSharedCompilation=false", "-nodeReuse:false"])
    run("import", [editor, "--headless", "--path", project, "--import"])
    run("export", [editor, "--headless", "--path", project, "--export-" + p["mode"], preset, package / names["executable"]])

    executable, pck = package / names["executable"], package / names["pck"]
    for required in (executable, pck):
        if not required.is_file() or not required.stat().st_size:
            raise ExportError(f"the export ended without {required.name}")
    if sha(executable) != p["template"]["sha256"]:
        raise ExportError(f"{executable.name} differs from the request's {p['mode']} template")
    if names["console"]:
        copy_checked(Path(request["console"]["path"]), package / names["console"], request["console"]["sha256"])
    if p["platform"] == "linux":
        executable.chmod(0o755)
    payload = {name: sorted(package.rglob(name)) for name in ("GodotSharp.dll", p["names"]["assembly"] + ".dll", p["names"]["assembly"] + ".runtimeconfig.json")}
    missing = [name for name, found in payload.items() if not found]
    if missing:
        raise ExportError("the Mono payload lacks " + ", ".join(missing))
    runtime_configs = [dotnet_contract.runtime_config(f) for f in payload[p["names"]["assembly"] + ".runtimeconfig.json"]]
    shipped = {}
    for f in package.rglob("*"):
        if f.is_file():
            shipped.setdefault(f.name, set()).add(sha(f))
    absent = [path for path, digest in sorted(p["natives"].items()) if digest not in shipped.get(PurePosixPath(path).name, set())]
    if absent:
        raise ExportError("addon libraries missing from the package or changed: " + ", ".join(absent))

    for row in request["project"]["files"]:
        rel = relative(row["path"])
        if is_notice(rel):
            copy_checked(project / rel, package / "licenses" / rel, row["sha256"])
    for row in request["addons"]["files"]:
        rel = relative(row["path"])
        if is_notice(rel):
            target = package / "licenses" / "addons" / rel
            if target.exists():
                raise ExportError(f"license file collision: {target}")
            copy_checked(addon_root / rel, target, row["sha256"])

    files = [{"path": f.relative_to(package).as_posix(), "sha256": sha(f), "bytes": f.stat().st_size}
             for f in sorted(package.rglob("*")) if f.is_file()]
    inputs_unchanged(request_path, request_digest, "during the export")
    archive = work / "package.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
        for row in files:
            z.write(package / row["path"], row["path"])
    inputs_unchanged(request_path, request_digest, "while the archive was written")
    receipt = {"schema": 1, "kind": "egp-exported-game-receipt", "state": "EXPORTED_RUNTIME_PENDING", "runtime_accepted": False,
               "request": str(request_path), "request_sha256": request_digest, "source": request["source"],
               "platform": p["platform"], "mode": p["mode"], "host": p["host"],
               "dotnet_framework": dotnet_contract.FRAMEWORK, "runtime_baseline": dotnet_contract.RUNTIME_VERSION,
               "runtime_configs": runtime_configs, "names": names, "natives": p["natives"], "no_focus": p["no_focus"],
               "commands": commands, "package": str(package), "files": files, "archive": str(archive), "archive_sha256": sha(archive)}
    path = work / "package-receipt.json"
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(json.dumps(receipt, indent=2) + "\n")
    return receipt, path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("plan", "execute"))
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "plan":
            print(json.dumps(plan(args.request)[1], indent=2))
            print("EXPORT GAME PLAN: OK")
            return 0
        if args.work is None:
            raise ExportError("execute needs --work DIR (a folder that does not exist yet)")
        receipt, path = execute(args.request, args.work)
    except (ExportError, ValueError, OSError, KeyError) as error:
        print("EXPORT GAME FAILED: " + str(error))
        return 1
    print(json.dumps(receipt, indent=2))
    print(f"EXPORTED GAME {receipt['archive']} sha256 {receipt['archive_sha256']} receipt {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
