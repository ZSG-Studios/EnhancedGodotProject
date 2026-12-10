#!/usr/bin/env python3
"""Write the identity of one exported-game run from a finished build's own receipts. Standard library only.

    make_export_request.py write --receipt R [--receipt R ...] --platform linux|windows --mode debug|release
        [--addon-mode debug|release] --editor FILE --template-debug FILE --template-release FILE [--console FILE]
        [--addon-zip ZIP ...]
        --addons DIR --feed DIR --runtime-packs DIR --project DIR --dotnet FILE [--executable NAME]
        [--expected-host COMPUTERNAME (Windows)] [--no-focus] --out REQUEST.json
    make_export_request.py check --request REQUEST.json

"write" binds every input to the receipts by sha256 and refuses what it cannot bind; nothing in the request is
typed by hand:
  - the receipts must all name the same source (root, engine, gde) and have result OK where they state one;
  - the editor, both templates, the Windows console launcher, every .nupkg of the feed, every addon native
    (.so/.dll under addons/*/bin), each addon zip and its .manifest.json
    must appear in a receipt's hash lines with the same sha256 and file name;
  - the dotnet executable, the other addon files, the runtime packs and the project files are hashed as found (the addons come from
    the install of the bound build, the runtime packs are a test tool, the project is source).
The request is written once (never overwritten). The last line printed is "EXPORT REQUEST <path> sha256 <hex>".

"check" re-hashes every file the request names and prints "EXPORT REQUEST CHECK: OK" or the first differences;
run it right before the export, so the export uses exactly the bound inputs. Exit 0 only on OK.

A Windows request names the computer the export must run on (--expected-host); export_game.py admits it only
when that computer is a Windows server (managed/runner_eligibility.py). --no-focus makes export_game.py set
display/window/size/no_focus=true in its scratch copy of project.godot. --executable names the exported game (default "game").

export_game.py executes the request. The export is the one R8-exported-game uses (editor --import, dotnet build, editor --export-<mode> with
the two templates as custom templates).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HASH_LINE = re.compile(r"^([0-9a-f]{64})\s+(.+?)\s*$")
SOURCE_LINE = re.compile(r"^source: root ([0-9a-f]{40}) engine ([0-9a-f]{40}) gde ([0-9a-f]{40})\s*$")


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def base_name(path_text):
    return path_text.replace("\\", "/").rsplit("/", 1)[-1]


def read_receipt(path):
    """(source triple or None, result or None, {(sha256, file name)})."""
    source, result, hashes = None, None, set()
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        found = SOURCE_LINE.match(line)
        if found and source is None:
            source = found.groups()
        if line.startswith("result:") and result is None:
            result = line.split(":", 1)[1].strip()
        found = HASH_LINE.match(line)
        if found:
            hashes.add((found.group(1), base_name(found.group(2))))
    return source, result, hashes


def tree(root, problems, label):
    root = Path(root)
    if not root.is_dir():
        problems.append(f"{label}: no folder {root}")
        return []
    return [{"path": p.relative_to(root).as_posix(), "sha256": sha(p), "size": p.stat().st_size}
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()]


def bound(path, hashes, problems, label):
    path = Path(path)
    if not path.is_file():
        problems.append(f"{label}: no file {path}")
        return None
    digest = sha(path)
    if (digest, path.name) not in hashes:
        problems.append(f"{label}: {path.name} sha256 {digest} is in no given receipt")
    return {"path": str(path), "sha256": digest}


def write(args):
    problems, hashes, receipts, sources = [], set(), [], set()
    for receipt in args.receipt:
        if not Path(receipt).is_file():
            problems.append(f"receipt: no file {receipt}")
            continue
        source, result, found = read_receipt(receipt)
        if source is None:
            problems.append(f"receipt: {receipt} names no source")
        else:
            sources.add(source)
        if result is not None and result != "OK":
            problems.append(f"receipt: {receipt} has result {result}")
        hashes |= found
        receipts.append({"path": str(receipt), "sha256": sha(receipt)})
    if len(sources) > 1:
        problems.append("receipt: the receipts name different sources: " + "; ".join(" ".join(s) for s in sorted(sources)))
    request = {"schema": 1, "kind": "egp-exported-game-request", "platform": args.platform, "mode": args.mode,
               "addon_mode": args.addon_mode or args.mode,
               "source": dict(zip(("root", "engine", "gde"), next(iter(sources)))) if len(sources) == 1 else None,
               "receipts": receipts,
               "editor": bound(args.editor, hashes, problems, "editor"),
               "templates": {"debug": bound(args.template_debug, hashes, problems, "template debug"),
                             "release": bound(args.template_release, hashes, problems, "template release")},
               "console": bound(args.console, hashes, problems, "console") if args.console else None,
               "addon_zips": [{"zip": bound(z, hashes, problems, "addon zip"),
                               "manifest": bound(Path(str(z) + ".manifest.json"), hashes, problems, "addon zip manifest")}
                              for z in (args.addon_zip or [])]}
    request["dotnet"] = {"path": str(args.dotnet), "sha256": sha(args.dotnet)} if args.dotnet.is_file() else None
    if request["dotnet"] is None:
        problems.append(f"dotnet: no file {args.dotnet}")
    request["executable"] = args.executable
    request["no_focus"] = bool(args.no_focus)
    request["execution_host"] = {"platform": args.platform, "expected_host": args.expected_host} if args.platform == "windows" else {"platform": "linux"}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.executable):
        problems.append(f"executable: {args.executable!r} is not a plain file name")
    if args.platform == "windows" and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", args.expected_host or ""):
        problems.append("execution host: a Windows export needs --expected-host, the bare computer name of the Windows server")
    if args.platform == "windows" and not args.console:
        problems.append("console: a Windows export needs --console (the console launcher of the template)")
    for key, folder in (("addons", args.addons), ("feed", args.feed), ("runtime_packs", args.runtime_packs), ("project", args.project)):
        request[key] = {"root": str(folder), "files": tree(folder, problems, key)}
    for row in request["feed"]["files"]:
        if row["path"].endswith(".nupkg") and (row["sha256"], base_name(row["path"])) not in hashes:
            problems.append(f"feed: {row['path']} sha256 {row['sha256']} is in no given receipt")
    natives = [r for r in request["addons"]["files"] if "/bin/" in r["path"] and r["path"].endswith((".so", ".dll"))]
    if not natives:
        problems.append("addons: no native library under addons/*/bin")
    for row in natives:
        if (row["sha256"], base_name(row["path"])) not in hashes:
            problems.append(f"addons: {row['path']} sha256 {row['sha256']} is in no given receipt")
    if not any(r["path"] == "project.godot" for r in request["project"]["files"]):
        problems.append("project: no project.godot")
    if problems:
        for line in problems[:20]:
            print("REFUSED " + line)
        print(f"EXPORT REQUEST: refused, {len(problems)} problem(s)")
        return 1
    data = (json.dumps(request, indent=1, sort_keys=True) + "\n").encode("utf-8")
    with open(args.out, "xb") as handle:
        handle.write(data)
    print(f"EXPORT REQUEST {args.out} sha256 {hashlib.sha256(data).hexdigest()}")
    return 0


def check(args):
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    if request.get("schema") != 1 or request.get("kind") != "egp-exported-game-request":
        print("EXPORT REQUEST CHECK: not an exported-game request")
        return 1
    differences = []
    single = [request["editor"], request["templates"]["debug"], request["templates"]["release"]] + request["receipts"]
    single += ([request["console"]] if request.get("console") else []) + [row[k] for row in request.get("addon_zips", []) for k in ("zip", "manifest")]
    single += [request["dotnet"]]
    for row in single:
        if not Path(row["path"]).is_file() or sha(row["path"]) != row["sha256"]:
            differences.append(f"changed or missing: {row['path']}")
    for key in ("addons", "feed", "runtime_packs", "project"):
        root = Path(request[key]["root"])
        now = {r["path"]: r["sha256"] for r in tree(root, differences, key)}
        then = {r["path"]: r["sha256"] for r in request[key]["files"]}
        differences += [f"{key}: changed {p}" for p in sorted(set(now) & set(then)) if now[p] != then[p]]
        differences += [f"{key}: missing {p}" for p in sorted(set(then) - set(now))]
        differences += [f"{key}: extra {p}" for p in sorted(set(now) - set(then))]
    for line in differences[:20]:
        print(line)
    print("EXPORT REQUEST CHECK: " + ("OK" if not differences else f"{len(differences)} difference(s)"))
    return 0 if not differences else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest="action", required=True)
    w = actions.add_parser("write")
    w.add_argument("--receipt", action="append", required=True)
    w.add_argument("--platform", choices=("linux", "windows"), required=True)
    w.add_argument("--mode", choices=("debug", "release"), required=True)
    w.add_argument("--addon-mode", choices=("debug", "release"))
    w.add_argument("--console", type=Path)
    w.add_argument("--addon-zip", type=Path, action="append")
    w.add_argument("--executable", default="game")
    w.add_argument("--expected-host")
    w.add_argument("--no-focus", action="store_true")
    for name in ("editor", "template-debug", "template-release", "addons", "feed", "runtime-packs", "project", "dotnet", "out"):
        w.add_argument("--" + name, type=Path, required=True)
    c = actions.add_parser("check")
    c.add_argument("--request", type=Path, required=True)
    args = parser.parse_args(argv)
    return write(args) if args.action == "write" else check(args)


if __name__ == "__main__":
    sys.exit(main())
