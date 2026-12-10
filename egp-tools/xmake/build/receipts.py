"""Receipts, logs and failure files for the EGP build driver. Standard library only.

One receipt format on every platform:

    <title>
    platform: <name> <arch>   mode: <mode>   cold: <yes|addons-rerun|no>
    started: <UTC ISO time>   jobs: <N> (<how the count was chosen>)
    command: <argv>
    source: root <commit> engine <commit> gde <commit>
    source dirty files: <N>
        dirty: <git status line>            (one per dirty file)
    tools: <name version> | <name version> | ...
    output: <root>   log: <log>
    preflight: ...
    step <name>: ok <UTC time>              (or FAILED)
    finished: <UTC ISO time>
    sha256:
    <64 hex>  <absolute path>
    result: OK                              (or: result: FAILED at <step>)

Times are UTC. Tool versions are read from the tools, never typed in.
"""
import hashlib
import re
import subprocess
import time
import zipfile
from pathlib import Path

ERROR = re.compile(r"\berror\b|\bfatal\b|FAILED|^\s*FAIL\b|Traceback|\bKilled\b|undefined reference|out of memory|cannot find", re.I)
ANSI = re.compile(r"\x1b\[[0-9;]*m")
HASH_LINE = re.compile(r"^([0-9a-f]{64})\s+(\S.*?)\s*$")
# Compiler and build-tool warnings: gcc/clang "warning:", MSVC/clang-cl "warning C4189:", linker "warning LNK4098:",
# C# "warning CS8618:", xmake "warning:", CMake "CMake Warning", preflight "WARN".
WARNING = re.compile(r"\bwarning(\s+[a-z]+\d+)?\s*:|^CMake Warning|^\s*WARN\b", re.I)
# The engine is compiled from a copy of its sources inside the output root (one copy per mode and template).
ENGINE_COPY = re.compile(r"[^\s'\"]*?/build/(?:linux|windows)/[^/]+/[^/]+/[^/]+/source/(?:\./)?")
MSBUILD_PROJECT = re.compile(r"\s*\[[^\]]*\.csproj[^\]]*\]\s*$")


def utc_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def utc_clock():
    return time.strftime("%H:%M:%S", time.gmtime())


def utc_stamp():
    return time.strftime("%Y%m%d-%H%M%S", time.gmtime())


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hash_lines(paths):
    return [f"{sha256(p)}  {p}" for p in paths]


def recorded_hashes(receipt):
    """Maps each path named on a sha256 line of a receipt to its hash (path compared without case or slash form)."""
    recorded = {}
    for line in Path(receipt).read_text(encoding="utf-8", errors="replace").splitlines():
        match = HASH_LINE.match(line.strip())
        if match:
            recorded[match.group(2).replace("\\", "/").lower()] = match.group(1)
    return recorded


def is_ok(receipt):
    return re.search(r"^result: OK\s*$", Path(receipt).read_text(encoding="utf-8", errors="replace"), re.M) is not None


def source_lines(git, src, ignore=()):
    """The source and dirty-file lines. `ignore` holds path fragments whose status lines are left out."""
    def run(*args):
        return subprocess.run([git, "-C", str(src), *args], capture_output=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL).stdout.strip()

    skip = ("__pycache__", *ignore)
    dirty = [line for line in run("status", "--porcelain", "--ignore-submodules=none").splitlines()
             if not any(fragment in line for fragment in skip)]
    head = (f"source: root {run('rev-parse', 'HEAD')} engine {run('-C', 'egp-engine', 'rev-parse', 'HEAD')} "
            f"gde {run('-C', 'egp-gde', 'rev-parse', 'HEAD')}")
    return [head, f"source dirty files: {len(dirty)}"] + ["    dirty: " + line for line in dirty]


class Receipt:
    """A receipt that is written line by line, so an interrupted build leaves what it reached."""

    def __init__(self, path, log):
        self.path, self.log = Path(path), Path(log)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")
        self.log.write_text("", encoding="utf-8")

    def add(self, *lines):
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            for line in lines:
                handle.write(str(line) + "\n")

    def note(self, text):
        with self.log.open("a", encoding="utf-8", errors="replace", newline="\n") as handle:
            handle.write(text + "\n")

    def step(self, name):
        self.note(f"== {name} {utc_clock()}")

    def ok(self, name):
        self.add(f"step {name}: ok {utc_clock()}")

    def fail(self, name):
        self.add(f"step {name}: FAILED {utc_clock()}", f"result: FAILED at {name}")


class StepFailed(Exception):
    """A build step did not produce what it must; the receipt already says which."""


def write_errors(log):
    """Writes the first 20 distinct error lines of a log, and the 10 lines after a Traceback, to <log>.errors.txt."""
    log = Path(log)
    seen, lines, follow = set(), [], 0
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    for raw in text.splitlines():
        line = ANSI.sub("", raw).rstrip()[:300]
        if follow and line.strip():
            lines.append("    " + line.strip())
            follow -= 1
            continue
        line = line.strip()
        if line and ERROR.search(line) and line not in seen:
            seen.add(line)
            lines.append(line)
            follow = 10 if "Traceback" in line else 0
            if len(seen) == 20:
                break
    target = Path(str(log) + ".errors.txt")
    target.write_text("\n".join(lines or [f"no error line matched; see the last lines of {log}"]) + "\n", encoding="utf-8")
    return target


def warning_lines(log, roots=()):
    """Distinct warning lines of a log with their counts, the given roots cut, so one warning reads the same
    in every tree and output root. Read line by line: a verbose log costs no memory."""
    cut = sorted({str(Path(root)).replace("\\", "/").rstrip("/") + "/" for root in roots if root}, key=len, reverse=True)
    counts = {}
    with Path(log).open("rb") as handle:
        for raw in handle:
            line = ANSI.sub("", raw.decode("utf-8", "replace")).strip()
            if not WARNING.search(line):
                continue
            line = MSBUILD_PROJECT.sub("", line).replace("\\", "/")
            for root in cut:
                line = line.replace(root, "")
            line = re.sub(r"\s+", " ", ENGINE_COPY.sub("egp-engine/", line))
            counts[line] = counts.get(line, 0) + 1
    return counts


def write_warnings(log, roots=()):
    """Writes <log>.warnings.txt (count, then the warning, most frequent first). Returns (distinct, path)."""
    counts = warning_lines(log, roots)
    path = Path(str(log) + ".warnings.txt")
    path.write_text("".join(f"{count:6d}  {line}\n" for line, count in sorted(counts.items(), key=lambda i: (-i[1], i[0]))),
                    encoding="utf-8")
    return len(counts), path


# Logs that tools write inside an output root (the C# builds and the glue generation write one per phase): the driver's
# stage log names only the phase, so their warnings are counted from these files.
INNER_LOGS = (".egp-data/logs/*.log", ".egp-data/build/xmake/*/*/*/managed/logs/*.log")


def inner_logs(roots):
    """The tool logs inside the output roots with their (modification time, size): compare two readings to find the
    logs a stage wrote (a clock reading is not enough: a file's time stamp can be earlier than the clock)."""
    found = {path for root in roots for pattern in INNER_LOGS for path in Path(root).glob(pattern)}
    return {path: (path.stat().st_mtime_ns, path.stat().st_size) for path in found if path.is_file()}


def write_inner_warnings(stage_log, logs, roots=()):
    """Writes <stage_log>.inner-warnings.txt: the distinct warning lines of the tool logs of one stage, each with its
    count and the phase that printed it (the log name without its time stamp). Returns (distinct, path)."""
    counts = {}
    for log in logs:
        phase = re.sub(r"^\d{8}T\d{6}-\d+-", "", Path(log).stem)
        for line, count in warning_lines(log, roots).items():
            counts[(phase, line)] = counts.get((phase, line), 0) + count
    path = Path(str(stage_log) + ".inner-warnings.txt")
    path.write_text("".join(f"{count:6d}  {phase}: {line}\n" for (phase, line), count
                            in sorted(counts.items(), key=lambda i: (-i[1], i[0]))), encoding="utf-8")
    return len(counts), path


def write_transport(tar, base, folders, extra):
    """Writes one tar of the given folders under `base` plus `extra` ({name in the tar: file}), members sorted,
    and <tar>.sha256.txt beside it ("<sha256>  <name>"). An existing tar is an error."""
    import tarfile
    if tar.exists():
        raise SystemExit(f"{tar} exists")
    members = sorted([(path.relative_to(base).as_posix(), path) for folder in folders
                      for path in (base / folder).rglob("*") if path.is_file()] + sorted(extra.items()))
    with tarfile.open(tar, "w") as archive:
        for name, path in members:
            archive.add(str(path), arcname=name, recursive=False)
    Path(f"{tar}.sha256.txt").write_text(f"{sha256(tar)}  {tar.name}\n", encoding="ascii")
    return [name for name, _ in members]


def read_transport(tar, into):
    """Checks a transport tar against its .sha256.txt and unpacks it into the new folder `into` (plain files
    only, no path outside it). Returns the member names. Raises ValueError on any mismatch."""
    import tarfile
    beside = Path(f"{tar}.sha256.txt")
    if not (Path(tar).is_file() and beside.is_file()):
        raise ValueError(f"missing {tar} or {beside}")
    want = beside.read_text(encoding="ascii").split()[0]
    got = sha256(tar)
    if got != want:
        raise ValueError(f"{tar}: sha256 {got}, {beside.name} says {want}")
    into.mkdir()
    names = []
    with tarfile.open(tar) as archive:
        for member in archive.getmembers():
            target = (into / member.name).resolve()
            if not (member.isfile() or member.isdir()) or into.resolve() not in [target, *target.parents]:
                raise ValueError(f"{tar}: member {member.name} is not a plain file or folder inside the transport")
            if member.isdir():   # folders come with their files; a tar made by hand lists them too
                continue
            archive.extract(member, into, filter="data")
            names.append(member.name)
    return names


def check_sums(sums):
    """Checks every "<sha256>  <name>" line of a SHA256SUMS file against the file beside it. Returns the names;
    raises ValueError on a mismatch or a missing file."""
    names = set()
    for line in Path(sums).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        want, name = line.split(None, 1)
        name = name.lstrip("*")
        path = Path(sums).parent / name
        if not path.is_file() or sha256(path) != want:
            raise ValueError(f"SHA256SUMS: {name} does not match")
        names.add(name)
    return names


def package_entries(path):
    """Content hashes of a .nupkg's members. The .psmdcp part has a random name and a time stamp; it is metadata only."""
    with zipfile.ZipFile(path) as archive:
        return {name: hashlib.sha256(archive.read(name)).hexdigest()
                for name in archive.namelist() if not name.endswith(".psmdcp")}


XMAKE_KEYS = ("toolchain", "cc", "cxx", "ld", "sh", "ar", "vs", "vs_toolset", "vs_sdkver")


def xmake_toolchain(config_dir, plat, arch):
    """The compiler settings xmake recorded for a configuration: <config dir>/.xmake/<plat>/<arch>/xmake.conf."""
    conf = Path(config_dir) / ".xmake" / plat / arch / "xmake.conf"
    if not conf.is_file():
        return {}
    found = {}
    for key, value in re.findall(r'^\s*(\w+)\s*=\s*"([^"]*)"', conf.read_text(encoding="utf-8", errors="replace"), re.M):
        if key in XMAKE_KEYS:
            found[key] = value
    return found


def cmake_compilers(root):
    """The compilers CMake recorded for each vendor build under an output root: {component: [text, ...]}.

    CMake writes CMakeFiles/<version>/CMake<LANG>Compiler.cmake when it configures; the component is the
    folder after "vendors" in its path, or the build folder's own path when there is none."""
    root = Path(root)
    found = {}
    for record in sorted(root.rglob("CMake*Compiler.cmake")) if root.is_dir() else []:
        language = re.fullmatch(r"CMake(\w+)Compiler\.cmake", record.name)
        if not language or language.group(1) == "RC":
            continue
        text = record.read_text(encoding="utf-8", errors="replace")
        lang = language.group(1)

        def value(name):
            match = re.search(rf'set\(CMAKE_{lang}_{name} "([^"]*)"\)', text)
            return match.group(1) if match else ""

        parts = record.relative_to(root).parts
        component = parts[parts.index("vendors") + 1] if "vendors" in parts[:-1] else "/".join(parts[:-3]) or "."
        identity = " ".join(filter(None, [value("COMPILER_ID"), value("COMPILER_VERSION")])) or "unknown"
        variant = value("COMPILER_FRONTEND_VARIANT")
        line = f"{lang} {identity}{' (' + variant + ' front end)' if variant else ''} {value('COMPILER')}"
        if line not in found.setdefault(component, []):
            found[component].append(line)
    return found
