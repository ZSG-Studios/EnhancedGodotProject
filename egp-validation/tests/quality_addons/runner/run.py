"""Prepare or execute the real managed/addon regression on a frozen server case.

No xmake/engine/addon producers are invoked. Input prefixes remain read-only.
Execute this runner through the coordinator-owned server broker request.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import host_identity


def pathmap(root, mapped, seen=()):
    """PathMap pairs for one build root. Roslyn matches prefixes ordinally, while Windows tools
    may spell the root in another case or with the other separator than the resolved path:
    map the given, absolute and resolved spellings and every spelling seen in argv/cwd."""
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
        raise RuntimeError("Deterministic PathMap roots must not contain ',' or ';'")
    return ",".join(pairs)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "build", "run"))
    for name in ("source", "prefix", "gde-object", "editor", "dotnet", "feed", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--host", type=Path, help="host.json of this build home; required for build and run")
    parser.add_argument("--cases", default="ownership,glaze")
    parser.add_argument("--expect-failed-check", action="append", default=[])
    args = parser.parse_args()
    for name in ("source", "prefix", "gde_object", "editor", "dotnet", "feed", "output"):
        setattr(args, name, getattr(args, name).resolve())
    selected = args.cases.split(",")
    cases = {"ownership": "ownership/OwnershipCases.cs", "glaze": "ui_data/GlazeBomCases.cs",
             "jolt": "jolt/JoltCases.cs", "rollback": "rollback/RollbackCases.cs"}
    if any(s not in cases for s in selected) or len(set(selected)) != len(selected):
        raise ValueError("Select nonempty distinct ownership/glaze/jolt/rollback cases")
    output = args.output
    # Pass a fresh child of the broker-owned output, whose root already contains
    # resource custody files when this command starts.
    if output.exists():
        raise ValueError("Output must be a new owned case path; never overwrite an existing run")
    if any(output == p or output in p.parents or p in output.parents for p in (args.source, args.prefix)):
        raise ValueError("Output must be separate from frozen source and input prefix")
    runner = args.source / "egp-validation/tests/quality_addons/runner"
    # Validate every predecessor before creating the mutable output.
    required = [args.gde_object, args.editor, args.dotnet, runner / "QualityAddons.csproj",
                runner / "QualityAddonsRunner.cs", runner / "project.godot", runner / "QualityAddons.tscn"]
    required += [runner.parent / cases[s] for s in selected]
    if any(not p.is_file() for p in required) or not args.feed.is_dir() or not (args.prefix / "addons").is_dir():
        raise ValueError("Missing frozen case, production GdeObject, qualified editor/dotnet/feed or addon prefix")
    if not list(args.feed.glob("*")):
        raise ValueError("Qualified SDK package feed is empty")
    if args.action != "prepare":
        if args.host is None:
            raise RuntimeError("Compilation/headless execution needs the build home host file (--host); local prepare is static only")
        host_identity.admit(args.host, [output])
    project = output / "project"
    (project / "cases").mkdir(parents=True)
    (project / "production").mkdir()
    for name in ("QualityAddons.csproj", "QualityAddonsRunner.cs", "project.godot", "QualityAddons.tscn"):
        shutil.copy2(runner / name, project / name)
    for suite in selected:
        shutil.copy2(runner.parent / cases[suite], project / "cases" / Path(cases[suite]).name)
    shutil.copy2(args.gde_object, project / "production/GdeObject.cs")
    (project / "addons").mkdir()
    (project / "production/wrappers").mkdir()
    modules = {"glaze": ("gde_glaze",), "rollback": ("gde_joltln-compat", "gde_litenet")}
    for suite in selected:
        for name in modules.get(suite, ()):
            module = args.prefix / "addons" / name
            shutil.copytree(module, project / "addons" / name)
            for wrapper in (module / "csharp").glob("*.cs"):
                shutil.copy2(wrapper, project / "production/wrappers" / wrapper.name)
    if "rollback" in selected:
        for relative in (
            "gde_joltln-compat/csharp/JoltLNRollback.cs",
            "gde_litenet/managed/LiteEntitySystem.dll",
            "gde_litenet/managed/LiteNetLib.dll",
        ):
            if not (project / "addons" / relative).is_file():
                raise ValueError(f"Rollback requires the matched JoltLN and LiteNet prefix: {relative}")
    if {"jolt", "rollback"}.intersection(selected):
        settings = project / "project.godot"
        settings.write_text(settings.read_text().replace('/physics_engine="Dummy"', '/physics_engine="Jolt Physics"'))
    manifests = sorted((project / "addons").rglob("*.gdextension"))
    if "glaze" in selected and not any("glaze" in p.name for p in manifests):
        raise ValueError("Glaze case requires real built Glaze extension in selected prefix")
    (project / ".godot").mkdir()
    (project / ".godot/extension_list.cfg").write_text("".join("res://" + p.relative_to(project).as_posix() + "\n" for p in manifests))
    (project / "NuGet.Config").write_text('<configuration><packageSources><clear/><add key="qualified" value="' +
        escape(str(args.feed), {'"': '&quot;'}) + '"/></packageSources></configuration>\n')
    (project / "global.json").write_text(json.dumps({"sdk": {"version": "11.0.101", "rollForward": "disable"}}) + "\n")
    inputs = {str(p): digest(p) for p in required}
    prefix_inputs = {str(p.relative_to(args.prefix)): digest(p) for p in (args.prefix / "addons").rglob("*") if p.is_file()}
    record = {"schema": "egp-quality-addons-run-1", "cases": selected, "inputs": inputs,
              "prefix": str(args.prefix), "prefix_inputs": prefix_inputs, "phases": [], "executed": False}
    receipt = output / "receipt.json"
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    if args.action == "prepare":
        print(receipt)
        return 0
    env = dict(os.environ, DOTNET_ROOT=str(args.dotnet.parent), DOTNET_ROOT_X64=str(args.dotnet.parent),
               DOTNET_HOST_PATH=str(args.dotnet), DOTNET_CLI_HOME=str(output / "dotnet-home"),
               NUGET_PACKAGES=str(output / "packages"), DOTNET_EnableDiagnostics="0",
               DOTNET_EnableDiagnostics_IPC="0", DOTNET_ROLL_FORWARD="Disable",
               DOTNET_CLI_TELEMETRY_OPTOUT="1", EGP_QUALITY_ADDONS_CASES=args.cases,
               EGP_QUALITY_ADDONS_RESULT=str(output / "runtime-result.json"))
    # Broker scopes enter through root then setpriv. Do not inherit root's
    # XDG runtime directory into the unprivileged compiler/runtime cohort.
    if os.name != "nt":
        import pwd
        runtime_directory = output / "xdg-runtime"
        runtime_directory.mkdir(mode=0o700)
        env["XDG_RUNTIME_DIR"] = str(runtime_directory)
        for variable, directory in (("XDG_DATA_HOME", "xdg-data"), ("XDG_CONFIG_HOME", "xdg-config"),
                                    ("XDG_CACHE_HOME", "xdg-cache")):
            selected_directory = output / directory
            selected_directory.mkdir(mode=0o700)
            env[variable] = str(selected_directory)
        env["USER"] = env["LOGNAME"] = pwd.getpwuid(os.getuid()).pw_name
        record["runtime_user"] = {"uid": os.getuid(), "user": env["USER"]}
    record["environment"] = {k: env[k] for k in ("DOTNET_ROOT", "DOTNET_CLI_HOME", "NUGET_PACKAGES",
        "XDG_RUNTIME_DIR", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME") if k in env}
    env["PATH"] = str(args.dotnet.parent) + os.pathsep + env.get("PATH", "")
    # Deterministic C# outputs: MSBuild reads these as properties; no build-host paths in assemblies.
    env.update(Deterministic="true", ContinuousIntegrationBuild="true", PathMap=pathmap(project, "/_/", sys.argv[1:] + [os.getcwd()]))
    commands = [("build", [str(args.dotnet), "build", str(project / "QualityAddons.csproj"), "-m:32", "--nologo",
                          "--disable-build-servers", "-p:UseSharedCompilation=false", "-p:NuGetAudit=false"]),
                ("import", [str(args.editor), "--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy",
                            "--audio-driver", "Dummy", "--path", str(project), "--editor", "--quit"]),
                ("runtime", [str(args.editor), "--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy",
                             "--audio-driver", "Dummy", "--path", str(project), "--log-file", str(output / "engine.log")])]
    if args.action == "build":
        commands = commands[:1]
    for phase, command in commands:
        with (output / (phase + ".log")).open("w") as log:
            child = subprocess.run(command, cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT)
        record["phases"].append({"phase": phase, "argv": command, "exit": child.returncode})
        receipt.write_text(json.dumps(record, indent=2) + "\n")
        if phase != "runtime" and child.returncode:
            raise RuntimeError("Actual Godot SDK consumer compilation failed; see build.log")
    if args.action == "build":
        record.update(executed=True, runtime_executed=False)
        receipt.write_text(json.dumps(record, indent=2) + "\n")
        print(receipt)
        return 0
    result = json.loads((output / "runtime-result.json").read_text())
    failed = sorted(c["name"] for c in result["checks"] if not c["passed"])
    expected = sorted(args.expect_failed_check)
    actual_exit = record["phases"][-1]["exit"]
    if failed != expected or actual_exit != (1 if expected else 0) or not result["checks"]:
        raise RuntimeError("Runtime failed-check set or exit differs from explicit predecessor/successor expectation")
    for suite, count in {"jolt": 11, "rollback": 35}.items():
        if suite in selected and sum(row["name"].startswith(suite + "/") for row in result["checks"]) != count:
            raise RuntimeError(f"{suite} did not record its expected {count} checks")
    if result["runtime"] != "11.0.1":
        raise RuntimeError("Runtime cohort differs from required 11.0.1")
    errors = {phase: [line.split("ERROR:", 1)[1].strip() for line in (output / (phase + ".log")).read_text(errors="replace").splitlines()
                      if "ERROR:" in line] for phase in ("import", "runtime")}
    record["engine_errors"] = {"observed": errors, "expected_runtime": []}
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    if errors["import"] or errors["runtime"]:
        raise RuntimeError("Unexpected engine diagnostics; see import.log and runtime.log")
    if any(digest(args.prefix / p) != h for p, h in prefix_inputs.items()):
        raise RuntimeError("Frozen addon prefix changed during run")
    record.update(executed=True, expectation_matched=True, failed_checks=failed, runtime=result)
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    print(receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
