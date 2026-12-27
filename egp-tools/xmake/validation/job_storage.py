"""Exact-list job cleanup. No production authority is inferred from a PASS file.

An independent owning producer freezes root/owner/manifest/result identities and
provides current terminal/consumer release facts. Ordinary hooks without this
handoff stay non-destructive. No scans, recursive deletion, clocks or daemons.
"""
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import stat

MANIFEST = 'cleanup-manifest.json'
REPORT = 'cleanup-report.json'
MAX_FILES = 4096
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_BATCH_BYTES = 256 * 1024 * 1024
MAX_RECORD_BYTES = 1024 * 1024


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def safe(path):
    for item in (path, *path.parents):
        info = item.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'link or reparse path')
    return path


def job_root(root):
    root = Path(root).absolute()
    require('.egp-data' in root.parts and '..' not in root.parts, 'outside generated job')
    safe(root)
    require(root.is_dir() and root.resolve(strict=True) == root, 'noncanonical job root')
    return root


def relative_name(relative):
    require(isinstance(relative, str) and bool(relative), 'invalid relative name')
    require('\\' not in relative and ':' not in relative and not PurePosixPath(relative).is_absolute()
            and all(x not in ('', '.', '..') for x in relative.split('/')), 'invalid relative path')
    return relative


def plain(root, relative):
    relative_name(relative)
    path = root.joinpath(*PurePosixPath(relative).parts)
    require(path.is_relative_to(root), 'path escapes root')
    safe(path)  # reject linked ancestors before resolving them
    require(path.resolve(strict=True).is_relative_to(root), 'resolved path escapes root')
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'not exclusive regular file')
    require(info.st_uid == root.stat().st_uid and info.st_dev == root.stat().st_dev, 'foreign owner/device')
    return path, info


def durable(path, value):
    if path.exists() or path.is_symlink():
        safe(path)
        require(path.is_file() and path.stat().st_nlink == 1, 'occupied nonexclusive proof destination')
    with path.open('w' if path.exists() else 'x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def write_report(root, value):
    # Never truncate an accepted prior journal. A leftover staging proof is HOLD.
    stage = root / (REPORT + '.next')
    require(not stage.exists() and not stage.is_symlink(), 'occupied proof staging destination')
    durable(stage, value)  # exclusive file create + file fsync
    os.replace(stage, root / REPORT)  # directory crash durability is NOT inferred


def bounded_json(root, name):
    path, info = plain(root, name)
    require(info.st_size <= MAX_RECORD_BYTES, 'record exceeds cleanup bound')
    value = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(value, dict), 'unknown record type')
    return value


def inventory(root, paths):
    root = job_root(root)
    require(isinstance(paths, list) and len(paths) <= MAX_FILES, 'unbounded temporary list')
    rows, total = [], 0
    for name in paths:
        relative_name(name)
        path, info = plain(root, name)
        require(name.startswith('intermediates/') and path.suffix in ('.o', '.obj', '.tmp'), 'not disposable intermediate class')
        total += info.st_size
        require(info.st_size <= MAX_FILE_BYTES and total <= MAX_BATCH_BYTES, 'cleanup byte bound')
        rows.append(dict(path=name, sha256=digest(path), size=info.st_size,
                         device=info.st_dev, inode=info.st_ino, mtime_ns=info.st_mtime_ns))
    require(len({x['path'] for x in rows}) == len(rows), 'duplicate intermediate')
    return rows


class Authorization:
    """Trusted owner handoff, never manufactured by automatic() or a hook.

    release(phase) must return CURRENT independent terminal/consumer facts. A
    manifest hash or historical result alone is explicitly insufficient.
    Windows SID/owner-token admission belongs to the caller; st_uid is checked
    additionally and is not represented as Windows account authentication.
    """
    __slots__ = ('root','job_id','owner','uid','identity','manifest_sha256','result_sha256','release')

    def __delattr__(self, name):
        raise AttributeError('authorization is frozen')

    def __setattr__(self, name, value):
        if hasattr(self, name):
            raise AttributeError('authorization is frozen; obtain a new independent handoff')
        object.__setattr__(self, name, value)

    def __init__(self, root, job_id, owner, uid, manifest_sha256, result_sha256, release):
        self.root = job_root(root)
        require(isinstance(job_id, str) and bool(job_id) and isinstance(owner, str) and bool(owner), 'missing owner/job')
        info = self.root.stat()
        require(type(uid) is int and uid == info.st_uid, 'unexpected admitted uid')
        require(callable(release), 'missing current release provider')
        for h in (manifest_sha256, result_sha256):
            require(isinstance(h, str) and len(h) == 64 and all(c in '0123456789abcdef' for c in h), 'invalid frozen identity')
        self.job_id, self.owner, self.uid = job_id, owner, uid
        self.identity = (info.st_dev, info.st_ino)
        self.manifest_sha256, self.result_sha256 = manifest_sha256, result_sha256
        self.release = release

    def verify(self, root, phase):
        require(root == self.root and job_root(root) == self.root, 'unexpected admitted root')
        info = root.stat()
        require((info.st_dev, info.st_ino) == self.identity and info.st_uid == self.uid, 'scope owner/identity changed')
        facts = self.release(phase)
        require(isinstance(facts, dict) and facts.get('root') == str(root)
                and facts.get('job_id') == self.job_id and facts.get('owner') == self.owner
                and facts.get('terminal') is True and facts.get('consumers') == []
                and facts.get('custody') == dict(passed=True, remaining_pids=[]), 'missing current owner/custody/consumer release')


def register_closed_intermediates(root, job_id, files, result, retained):
    """Record exact closed outputs, not authorization or terminal success."""
    root = job_root(root)
    receipt, _ = plain(root, result)
    rows = []
    for name in retained:
        path, _ = plain(root, name)
        rows.append(dict(path=name, sha256=digest(path)))
    require(not (root / MANIFEST).exists(), 'preserve registered job')
    durable(root / MANIFEST, dict(schema=1, job_id=job_id, result=result,
        result_sha256=digest(receipt), retained=rows, files=inventory(root, files)))


def valid_rows(rows):
    require(isinstance(rows, list) and len(rows) <= MAX_FILES, 'unbounded list')
    total = 0
    names = set()
    for row in rows:
        require(isinstance(row, dict), 'unknown file record')
        name = relative_name(row['path'])
        require(name.startswith('intermediates/') and PurePosixPath(name).suffix in ('.o','.obj','.tmp'), 'invalid intermediate class')
        require(name not in names, 'duplicate file'); names.add(name)
        for field in ('size','device','inode','mtime_ns'):
            require(type(row[field]) is int and row[field] >= 0, 'invalid file accounting')
        require(row['size'] <= MAX_FILE_BYTES, 'file size bound')
        total += row['size']
    require(total <= MAX_BATCH_BYTES, 'batch size bound')


def prior_report(root, binding, rows):
    if not (root / REPORT).exists() and not (root / REPORT).is_symlink():
        return [], 0
    report = bounded_json(root, REPORT)
    require(all(report.get(k) == v for k,v in binding.items()), 'prior proof identity/schema mismatch')
    require(report.get('phase') in ('preflight','post-run') and report.get('state') == 'DONE', 'unknown prior/crash interval')
    removed, size = report.get('removed'), report.get('bytes_removed')
    require(isinstance(removed,list) and len(removed) <= MAX_FILES
            and all(isinstance(n,str) for n in removed) and len(set(removed)) == len(removed), 'invalid removed list')
    declared = {row['path']:row['size'] for row in rows}
    require(set(removed) <= set(declared), 'prior files outside inventory')
    require(type(size) is int and size >= 0 and size == sum(declared[n] for n in removed), 'invalid prior byte accounting')
    require(all(not (root/n).exists() and not (root/n).is_symlink() for n in removed), 'removed name reused')
    return removed, size


def automatic(root, phase, authorization=None, _lease=None, owner_success=False):
    answer = dict(schema=2, phase=phase, state='HOLD', removed=[], bytes_removed=0)
    lock = None
    writable = False
    try:
        require(phase in ('preflight','post-run'), 'unknown phase')
        root = job_root(root)
        require(isinstance(authorization,Authorization), 'no independent owner authorization')
        require(phase != 'post-run' or owner_success is True, 'owning workflow not explicitly successful')
        authorization.verify(root,phase)
        if (root/'storage-active.lock').exists() or (root/'storage-active.lock').is_symlink():
            _, info = plain(root,'storage-active.lock')
            require(_lease == (info.st_dev,info.st_ino), 'active workflow owns scope')
        lock = root/'cleanup.lock'
        fd = os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
        manifest = bounded_json(root,MANIFEST)
        require(digest(root/MANIFEST) == authorization.manifest_sha256, 'manifest changed after authorization')
        require(manifest.get('schema') == 1 and manifest.get('job_id') == authorization.job_id, 'manifest job mismatch')
        receipt, _ = plain(root,manifest['result'])
        require(manifest['result_sha256'] == authorization.result_sha256 == digest(receipt), 'frozen result mismatch')
        proof = bounded_json(root,manifest['result'])
        require(proof.get('job_id') == authorization.job_id and proof.get('state') == 'PASS'
                and proof.get('custody') == dict(passed=True,remaining_pids=[])
                and proof.get('consumers') == [] and proof.get('intermediates_unused') is True, 'missing durable successful result')
        protected = {MANIFEST,REPORT,'cleanup.lock','storage-active.lock',manifest['result']}
        retained = manifest['retained']; total = 0
        require(isinstance(retained,list) and 0 < len(retained) <= MAX_FILES, 'missing bounded retention')
        for row in retained:
            require(row['path'] not in (REPORT,REPORT+'.next','cleanup.lock','storage-active.lock'), 'coordination proof declared retained input')
            path,info = plain(root,row['path']); total += info.st_size
            require(info.st_size <= MAX_FILE_BYTES and total <= MAX_BATCH_BYTES and digest(path) == row['sha256'], 'retained evidence changed/unbounded')
            with path.open('r+b') as stream: os.fsync(stream.fileno())
            protected.add(row['path'])
        with receipt.open('r+b') as stream: os.fsync(stream.fileno())
        rows = manifest['files']; valid_rows(rows)
        require(not any(row['path'] in protected for row in rows), 'protected file listed')
        binding = dict(schema=2,job_id=authorization.job_id,owner=authorization.owner,uid=authorization.uid,root=str(root),
                       scope=list(authorization.identity),manifest_sha256=authorization.manifest_sha256,
                       result_sha256=authorization.result_sha256)
        done,size = prior_report(root,binding,rows)
        pending = [row for row in rows if row['path'] not in done]
        require(inventory(root,[row['path'] for row in pending]) == pending, 'candidate identity changed/unknown absence')
        answer.update(binding,removed=list(done),bytes_removed=size,state='READY')
        # Validate/reserve the final journal BEFORE deletion; unknown prior proof is NEVER overwritten.
        write_report(root,answer); writable = True
        for row in pending:
            authorization.verify(root,phase)
            require(digest(root/MANIFEST) == authorization.manifest_sha256 and digest(receipt) == authorization.result_sha256, 'authorization input drift')
            for retained_row in retained:
                path,_ = plain(root,retained_row['path'])
                require(digest(path) == retained_row['sha256'], 'retained evidence drift')
            require(inventory(root,[row['path']]) == [row], 'candidate changed before unlink')
            (root/row['path']).unlink()
            answer['removed'].append(row['path']); answer['bytes_removed'] += row['size']
            write_report(root,answer)
        answer['state'] = 'DONE'; write_report(root,answer)
    except Exception as error:  # provider/IO failure is HOLD, never disposal authority
        answer.update(state='HOLD',reason=str(error))
        if writable:
            try: write_report(root,answer)
            except (OSError,ValueError) as writing:
                answer['report_error'] = str(writing)
    finally:
        if lock is not None:
            # Only unlink if this invocation actually created the lock.
            if 'fd' in locals():
                try: lock.unlink()
                except OSError as error: answer.update(state='HOLD',lock_error=str(error))
    return answer


class OwnerSettlement:
    def __init__(self,root,lease,authorization):
        self.root,self.lease,self.authorization = root,lease,authorization
        self.success = False
    def authorize(self,authorization):
        require(isinstance(authorization,Authorization) and authorization.root == self.root,'wrong owner handoff')
        self.authorization = authorization
    def complete(self,code):
        self.success = type(code) is int and code == 0


@contextmanager
def workflow(root, authorization=None):
    root = Path(root).absolute()
    active = None; lease = None
    if '.egp-data' in root.parts:
        root = job_root(root)
        active = root/'storage-active.lock'
        fd = os.open(active,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        info = os.fstat(fd); lease = (info.st_dev,info.st_ino); os.close(fd)
    owner = OwnerSettlement(root,lease,authorization)
    try:
        automatic(root,'preflight',authorization,lease)
        yield owner
    except BaseException:
        raise  # preserve all newly generated files on exception/interrupt
    else:
        if owner.success:
            automatic(root,'post-run',owner.authorization,lease,owner_success=True)
    finally:
        if active is not None:
            active.unlink()
