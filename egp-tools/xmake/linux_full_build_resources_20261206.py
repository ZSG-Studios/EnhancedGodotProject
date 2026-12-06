#!/usr/bin/env python3
"""Run-local Linux xmake admission and systemd cgroup-v2 controller (stdlib only).

prepare --state DIR creates wrappers; configure xmake with the printed flags.
run --state DIR --cwd SOURCE -- xmake build -j16 --linkjobs=1 TARGET
always enters a unique user scope before launching the build. No host settings change.
"""
import argparse
import contextlib
import fcntl
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import uuid

GIB = 1024**3


def memory():
    m = {line.split(':')[0]: int(line.split()[1])*1024
         for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemTotal:', 'MemAvailable:'))}
    reserve = max(2*GIB, math.ceil(m['MemTotal']*.1))
    cap = max(0, m['MemAvailable']-reserve)
    cg = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().strip().split('::')[-1].lstrip('/')
    for p in [cg, *cg.parents]:
        if p == Path('/sys/fs'): break
        try:
            lim = (p/'memory.max').read_text().strip()
            if lim != 'max': cap = min(cap, max(0, int(lim)-int((p/'memory.current').read_text())))
        except OSError: pass
    return dict(total=m['MemTotal'], available=m['MemAvailable'], reserve=reserve, cap=cap)


def processes(root):
    rows = {}
    for p in Path('/proc').iterdir():
        if not p.name.isdigit(): continue
        try:
            s = (p/'stat').read_text().rsplit(')', 1)[1].split()
            rows[int(p.name)] = (int(s[1]), int(s[21])*os.sysconf('SC_PAGE_SIZE'))
        except (OSError, ValueError, IndexError): pass
    selected = {root}
    while True:
        new = {pid for pid,(ppid,_) in rows.items() if ppid in selected}
        if new <= selected: break
        selected |= new
    return {str(pid): rows[pid][1] for pid in selected if pid in rows}


@contextlib.contextmanager
def locked(state):
    with (state/'lock').open('a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def read(state): return json.loads((state/'state.json').read_text())


def write(state, data):
    tmp = state/'state.tmp'
    tmp.write_text(json.dumps(data, indent=2)+'\n')
    tmp.replace(state/'state.json')


def event(state, event_name, **kw):
    with (state/'events.jsonl').open('a') as f:
        f.write(json.dumps(dict(time=time.time(), event=event_name, pid=os.getpid(), **kw))+'\n')


def admission_charge(tree_rss, slot_measurements):
    """Reservations plus unreserved tree overhead; each slot has (reserve, RSS)."""
    measured_slots = sum(rss for reserve, rss in slot_measurements)
    reserved_slots = sum(max(reserve, rss) for reserve, rss in slot_measurements)
    return reserved_slots + max(0, tree_rss - measured_slots)


def tool(state, name, argv):
    inherited = os.environ.get('EGP_RESOURCE_TOKEN')
    if inherited:
        with locked(state):
            d = read(state)
            if inherited in d['slots'] and str(os.getpid()) in processes(int(inherited)):
                os.execv(d['tools'][name], [d['tools'][name], *argv])
    # Probe invocations also use admission; no unaccounted compiler launch path.
    link = name in ('ld','ar') or (name in ('gcc','g++','clang','clang++') and '-c' not in argv and '-E' not in argv)
    kind = 'link' if link else 'compile'
    token = str(os.getpid())
    while True:
        with locked(state):
            d = read(state)
            if not d.get('active'): raise RuntimeError('controller inactive: run commands through run/fixture')
            if not Path('/proc/'+str(d['controller'])).exists(): raise RuntimeError('controller exited')
            d['slots'] = {p:v for p,v in d['slots'].items() if Path('/proc/'+p).exists()}
            reserve = max(d[kind+'_bytes'], d.get(kind+'_peak', 0)*1.5)
            if reserve > d['cap']-128*1024**2:
                raise RuntimeError('observed tool reservation cannot fit cap; larger budget required')
            tree = sum(processes(d['controller']).values())
            slot_measurements = [(v['reserve'], sum(processes(int(p)).values()))
                                 for p,v in d['slots'].items()]
            # Keep controller/waiting-wrapper/unmanaged-child overhead in addition
            # to each admitted slot's larger reservation or measured subtree RSS.
            used = admission_charge(tree, slot_measurements)
            free = min(d['cap']-used, memory()['cap'])
            if reserve <= free and (not link or not any(v['kind']=='link' for v in d['slots'].values())):
                d['slots'][token] = dict(kind=kind, reserve=reserve)
                write(state,d)
                event(state,'admit',kind=kind,reservation=reserve,concurrency=len(d['slots']),argv=argv)
                break
            write(state,d)
        time.sleep(.1)
    peak = 0
    try:
        env = os.environ.copy(); env['EGP_RESOURCE_TOKEN'] = token
        proc = subprocess.Popen([d['tools'][name], *argv], env=env)
        while proc.poll() is None:
            peak = max(peak, sum(processes(os.getpid()).values()))
            time.sleep(.05)
        return proc.returncode
    finally:
        with locked(state):
            d=read(state); d['slots'].pop(token,None)
            d[kind+'_peak']=max(d.get(kind+'_peak',0),peak)
            write(state,d); event(state,'release',kind=kind,peak_rss=peak)


def monitor(state, cwd, command, cap, scoped):
    cg = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().strip().split('::')[-1].lstrip('/')
    controls = {}
    if scoped:
        controls={k:(cg/k).read_text().strip() for k in ('memory.max','memory.high','memory.swap.max')}
        if int(controls['memory.max']) != cap or controls['memory.swap.max'] != '0':
            raise RuntimeError('scope controls differ from requested cap')
    with locked(state):
        d=read(state)
        if d.get('active') and Path('/proc/'+str(d.get('controller',0))).exists():
            raise RuntimeError('state already owned by active controller')
        if cap < max(d['compile_bytes'],d['link_bytes'])+128*1024**2:
            raise RuntimeError('insufficient cap for conservative admission')
        d.update(active=True,controller=os.getpid(),slots={},cap=cap)
        write(state,d)
        event(state,'start',command=command,cwd=cwd,budget=memory(),cap=cap,cgroup=str(cg),controls=controls)
    env=os.environ.copy(); env['PATH']=str(state/'bin')+os.pathsep+env['PATH']
    env.update(CMAKE_BUILD_PARALLEL_LEVEL='1',MAKEFLAGS='-j1',CARGO_BUILD_JOBS='1')
    peak=0; rc=1
    try:
        p=subprocess.Popen(command,cwd=cwd,env=env)
        while True:
            rows=processes(os.getpid()); rss=sum(rows.values()); peak=max(peak,rss)
            with locked(state):
                d=read(state); event(state,'sample',children=rows,rss=rss,concurrency=len(d['slots']))
            rc=p.poll()
            if rc is not None: break
            time.sleep(.25)
        return rc
    finally:
        with locked(state):
            d=read(state); d['active']=False; write(state,d)
            stats={}
            if scoped:
                for key in ('memory.peak','memory.events','memory.swap.peak'):
                    if (cg/key).exists(): stats[key]=(cg/key).read_text().strip()
            event(state,'finish',returncode=rc,peak_rss=peak,cgroup_stats=stats)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['prepare','run','inside','fixture','tool'])
    ap.add_argument('--state',required=True,type=Path)
    ap.add_argument('--cwd',default=os.getcwd())
    ap.add_argument('--compile-gib',type=float,default=1317433344/GIB)
    ap.add_argument('--link-gib',type=float,default=1659494400/GIB)
    ap.add_argument('--cap',type=int)
    ap.add_argument('--name')
    a,cmd=ap.parse_known_args(); cmd=cmd[1:] if cmd[:1]==['--'] else cmd
    state=a.state.resolve()
    if a.mode=='prepare':
        state.mkdir(parents=True,exist_ok=True)
        if (state/'state.json').exists(): raise RuntimeError('state exists; select unique directory')
        tools={n:shutil.which(n) for n in ('gcc','g++','clang','clang++','ar','ld')}
        tools={n:p for n,p in tools.items() if p}
        if not tools: raise RuntimeError('no compiler tools found')
        (state/'bin').mkdir()
        write(state,dict(tools=tools,compile_bytes=int(a.compile_gib*GIB),link_bytes=int(a.link_gib*GIB),slots={},active=False))
        for name in tools:
            script='#!/bin/sh\nexec '+shlex.join([sys.executable,str(Path(__file__).resolve()),'tool','--state',str(state),'--name',name])+' -- "$@"\n'
            p=state/'bin'/name; p.write_text(script); p.chmod(0o755)
        print(json.dumps(dict(state=str(state),configure=[f'--{k}={state}/bin/{n}' for k,n in [('cc','gcc'),('cxx','g++'),('ld','g++'),('sh','g++'),('ar','ar')] if n in tools],path=str(state/'bin')),indent=2))
        return 0
    if a.mode=='tool': return tool(state,a.name,cmd)
    if not cmd: raise RuntimeError('command required after --')
    if Path(cmd[0]).name == 'xmake' and '-P' not in cmd and '--project' not in cmd and not any(x.startswith('--project=') for x in cmd):
        cmd += ['-P', str(Path(a.cwd).resolve())]
    if a.mode=='run':
        cap=memory()['cap']
        if a.cap: cap=min(cap,a.cap)
        # cgroup memory limits are page-granular: never let kernel rounding
        # raise the requested budget or invalidate strict installed-cap checks.
        page_size = os.sysconf('SC_PAGE_SIZE')
        cap = (cap // page_size) * page_size
        if cap <= 0: raise RuntimeError('available cap is smaller than one page')
        unit='egp-full-20261206-'+uuid.uuid4().hex[:12]
        command=['systemd-run','--user','--scope','--quiet','--unit='+unit,'-p','MemoryMax='+str(cap),'-p','MemoryHigh='+str(int(cap*.9)),'-p','MemorySwapMax=0',sys.executable,str(Path(__file__).resolve()),'inside','--state',str(state),'--cwd',a.cwd,'--cap',str(cap),'--',*cmd]
        print(shlex.join(command),flush=True)
        return subprocess.call(command)
    return monitor(state,a.cwd,cmd,a.cap or memory()['cap'],a.mode=='inside')

if __name__=='__main__':
    sys.exit(main())
