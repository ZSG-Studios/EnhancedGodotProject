#!/usr/bin/env python3
"""Compile actual ShaderRD cache worker/join bodies against a bounded CPU seam.

Run compilation/execution only on the build host (--host, checked by host_identity). --emit-only performs static
extraction. The seam supplies thread pool, RD bytecode admission and compilation outcomes; it never substitutes the
production worker or post-join reduction.

Two parts, each a quality entry of its own:
  --part stress  the ordinary and instrumented builds and their six cases (14 checks), on Linux and Windows;
  --part tsan    the ThreadSanitizer build and its race case (2 checks), on Linux. TSan is what sees the race;
                 ordinary outcomes alone cannot. No compiler EGP uses on Windows has TSan, so Windows records it N/A.
Every expected check of the part must run and pass; one that did not run is printed NOT RUN and fails the part.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host_identity  # noqa: E402
import native_compile  # noqa: E402


def method(source, name):
    start = source.index('void ShaderRD::' + name + '(')
    opening = source.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


HARNESS = r'''
#include <atomic>
#include <bitset>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <mutex>
#include <set>
#include <thread>
#include <vector>
#define ENABLE_SHADER_CACHE 1
#define ERR_FAIL_COND(x) do { if (x) std::abort(); } while (false)
struct RID { int id=0; bool is_null() const { return id==0; } };
template<class T> struct Slots {
    std::unique_ptr<T[]> data; unsigned count=0;
    struct Proxy { Slots *self; T &operator[](unsigned i) { return self->data[i]; } } write{this};
    void resize(unsigned n) { data.reset(new T[n]{}); count=n; }
    unsigned size() const { return count; }
    T &operator[](unsigned i) { return data[i]; }
    const T &operator[](unsigned i) const { return data[i]; }
    void clear() { data.reset(); count=0; }
};
// Instrument only shared group stores to prove worker ownership violations without UB.
struct TrackingFlags {
    bool value=false; std::mutex lock; std::set<std::thread::id> worker_writers;
    std::thread::id owner=std::this_thread::get_id();
    struct Cell {
        TrackingFlags *self;
        Cell &operator=(bool value) { std::lock_guard<std::mutex> guard(self->lock); self->value=value; if(std::this_thread::get_id()!=self->owner) self->worker_writers.insert(std::this_thread::get_id()); return *this; }
        operator bool() const { return self->value; }
    };
    struct Proxy { TrackingFlags *self; Cell operator[](unsigned) { return {self}; } } write{this};
    void resize(unsigned) {}
    Cell operator[](unsigned) { return {this}; }
};
struct WorkerThreadPool {
    using GroupID=int;
    std::vector<std::thread> workers;
    static WorkerThreadPool *get_singleton() { static WorkerThreadPool p; return &p; }
    void wait_for_group_task_completion(GroupID) { for (auto &t:workers) t.join(); workers.clear(); }
};
struct RD {
    unsigned reject_mask=0;
    static RD *get_singleton() { static RD d; return &d; }
    RID shader_create_from_bytecode_with_samplers(int variant,RID,int) {
        return (reject_mask & (1u<<variant)) ? RID{} : RID{variant+1};
    }
    void free_rid(RID) {}
};
struct ShaderRD {
    struct Define { int group=0; };
    struct Version {
        Slots<RID> variants; Slots<int> variant_data;
    #ifdef TRACK_GROUP_WRITES
        TrackingFlags group_loaded_from_cache;
#else
        Slots<bool> group_loaded_from_cache;
#endif
        Slots<uint8_t> variant_cache_rejected;
        Slots<int> group_compilation_tasks;
        bool valid=false;
    };
    struct CompileData { Version *version; int group=0; };
    Slots<bool> variants_enabled, group_enabled;
    Slots<Define> variant_defines;
    std::vector<std::vector<int>> group_to_variant_map{{0,1,2,3}};
    int immutable_samplers=0;
    bool shader_cache_user_dir_valid=true;
    // Independent counters avoid introducing synchronization between fallback workers.
    Slots<unsigned> compile_counts;
    unsigned compile_fail_mask=0;
    unsigned saves=0;
    void _compile_variant(uint32_t p_variant, CompileData p_data) {
        int variant=group_to_variant_map[p_data.group][p_variant];
        ++compile_counts[variant];
        if (!(compile_fail_mask & (1u<<variant))) p_data.version->variants.write[variant]=RID{variant+1};
    }
    void _save_to_cache(Version *,int) { ++saves; }
    void _load_variant_from_cache(uint32_t,CompileData);
    void _compile_version_end(Version *,int);
};
@METHODS@
int main(int argc,char **argv) {
    unsigned reject=argc>1?std::strtoul(argv[1],nullptr,0):3;
    unsigned disabled=argc>2?std::strtoul(argv[2],nullptr,0):0;
    unsigned compile_fail=argc>3?std::strtoul(argv[3],nullptr,0):0;
    ShaderRD shader; ShaderRD::Version v;
    shader.variants_enabled.resize(4); shader.group_enabled.resize(1); shader.group_enabled[0]=true;
    shader.variant_defines.resize(4);shader.compile_counts.resize(4);
    v.variants.resize(4);v.variant_data.resize(4);v.variant_cache_rejected.resize(4);
    v.group_loaded_from_cache.resize(1);v.group_loaded_from_cache[0]=true;
    v.group_compilation_tasks.resize(1);v.group_compilation_tasks[0]=1;
    RD::get_singleton()->reject_mask=reject; shader.compile_fail_mask=compile_fail;
    for(unsigned i=0;i<4;++i) { shader.variants_enabled[i]=!(disabled&(1u<<i));v.variant_data[i]=i; }
    std::atomic<unsigned> ready{0}; std::atomic<bool> go{false};
    for(unsigned i=0;i<4;++i) WorkerThreadPool::get_singleton()->workers.emplace_back([&,i] {
        ready.fetch_add(1);while(!go.load()) std::this_thread::yield();
        shader._load_variant_from_cache(i,{&v,0});
    });
    while(ready.load()!=4) std::this_thread::yield();go.store(true);
    shader._compile_version_end(&v,0);
    unsigned active_rejections=reject&~disabled&15;
    unsigned expected_compiles=static_cast<unsigned>(std::bitset<32>(active_rejections).count());
    bool valid=!(active_rejections&compile_fail);
    unsigned expected_saves=valid&&active_rejections?1:0;
    unsigned compiles=0;for(unsigned i=0;i<4;++i) compiles+=shader.compile_counts[i];
    bool okay=compiles==expected_compiles&&shader.saves==expected_saves&&v.valid==valid&&v.group_compilation_tasks[0]==0;
    if(valid) { for(unsigned i=0;i<4;++i) okay=okay&&(v.variants[i].id==((disabled&(1u<<i))?0:int(i+1))); }
#ifdef TRACK_GROUP_WRITES
    unsigned expected_writers=@FIXED@?0:expected_compiles;
    okay=okay&&v.group_loaded_from_cache.worker_writers.size()==expected_writers;
    std::cout<<"worker_group_writers="<<v.group_loaded_from_cache.worker_writers.size()<<" expected="<<expected_writers<<" ";
#endif
    std::cout<<"compiles="<<compiles<<" saves="<<shader.saves<<" valid="<<v.valid<<" verdict="<<(okay?"PASS":"FAIL")<<"\n";
    return okay?0:2;
}
'''


CASES = (('all-hit', 0, 0, 0), ('one-reject', 1, 0, 0), ('multi-reject', 3, 0, 0), ('disabled-rejects', 3, 3, 0),
         ('mixed', 15, 10, 0), ('fallback-failure', 3, 0, 1))
# Each part's builds: (label, defines, TSan), and the cases each build runs.
PARTS = {'stress': (('ordinary', (), False, CASES), ('instrumented', ('TRACK_GROUP_WRITES',), False, CASES)),
         'tsan': (('tsan', (), True, tuple(c for c in CASES if c[0] == 'multi-reject')),)}


def expected_checks(part):
    """The labels a part must report: each build's compile, then its cases (14 for stress, 2 for tsan)."""
    return tuple(f'{label}-{step}' for label, _, _, cases in PARTS[part] for step in ('compile', *(c[0] for c in cases)))


def compile_command(compiler, cpp, binary, defines, tsan):
    """One build at -O1 with threads; the command line follows the compiler's style (native_compile)."""
    if native_compile.style_of(compiler) == 'msvc':
        if tsan:
            raise ValueError('ThreadSanitizer needs a gcc-style compiler (g++ or clang++ on Linux)')
        return [str(compiler), '/nologo', '/std:c++17', '/EHsc', '/O1', *('/D' + d for d in defines), str(cpp),
                '/Fe:' + str(binary), '/Fo:' + str(binary.parent) + os.sep]
    return [str(compiler), '-std=c++17', '-O1', *([] if os.name == 'nt' else ['-pthread']), *('-D' + d for d in defines),
            *(['-fsanitize=thread', '-g'] if tsan else []), str(cpp), '-o', str(binary)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--header', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--expect-race', action='store_true')
    parser.add_argument('--emit-only', action='store_true')
    parser.add_argument('--part', choices=sorted(PARTS), help='the part to compile and run (required unless --emit-only)')
    parser.add_argument('--compiler', help='C++ compiler for the part (required unless --emit-only)')
    parser.add_argument('--host', type=Path, help='host.json of this build home (required unless --emit-only)')
    args = parser.parse_args()
    if not args.emit_only and not (args.part and args.compiler and args.host):
        parser.error('compiling and running needs --part, --compiler and --host')
    source_path, header_path = Path(args.source), Path(args.header)
    source, header = source_path.read_text(), header_path.read_text()
    worker = method(source, '_load_variant_from_cache')
    end = method(source, '_compile_version_end')
    fixed = 'variant_cache_rejected[variant] = 1;' in worker
    if fixed:
        assert 'LocalVector<uint8_t> variant_cache_rejected;' in header, 'shader_rd.h: no LocalVector<uint8_t> variant_cache_rejected'
        # The size may be cast to the vector's index type (static_cast<uint32_t>(...)); both spell the same resize.
        assert re.search(r'variant_cache_rejected\.resize_initialized\((?:static_cast<uint32_t>\()?variant_defines\.size\(\)\)?\)', source), \
            'shader_rd.cpp: variant_cache_rejected is not resized to variant_defines.size()'
        assert 'variant_cache_rejected[group_to_variant_map[p_group][i]] = 0;' in source, 'shader_rd.cpp: the group reset of variant_cache_rejected is missing'
        assert 'group_loaded_from_cache.write' not in worker, '_load_variant_from_cache still writes group_loaded_from_cache'
        assert end.index('wait_for_group_task_completion') < end.index('variant_cache_rejected[variant_id]'), \
            '_compile_version_end reads variant_cache_rejected before the group tasks are joined'
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    cpp = output / 'shader_cache_concurrency.cpp'
    cpp.write_text(HARNESS.replace('@METHODS@', worker + '\n' + end).replace('@FIXED@', 'true' if fixed else 'false'))
    result = {'source': str(source_path), 'source_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(), 'header_sha256': hashlib.sha256(header_path.read_bytes()).hexdigest(), 'extracted_methods': ['_load_variant_from_cache', '_compile_version_end'], 'fixed_layout': fixed, 'emit_only': args.emit_only, 'checks': []}
    if not args.emit_only:
        result['host'] = host_identity.admit(args.host, [output.absolute()])
        result['part'] = args.part
        for label, defines, tsan, cases in PARTS[args.part]:
            binary = native_compile.executable(output / ('shader_cache_' + label))
            command = compile_command(args.compiler, cpp, binary, defines, tsan)
            compiled = subprocess.run(command, capture_output=True, text=True)
            (output / (label + '-compile.log')).write_text(compiled.stdout + compiled.stderr)
            result['checks'].append({'label': label + '-compile', 'command': command, 'exit': compiled.returncode})
            if compiled.returncode:
                break
            for case, reject, disabled, failure in cases:
                # TSan can fail before main when ASLR places a mapping in its shadow region.
                # Never retry a race, a test failure, or an unfamiliar runtime diagnostic.
                retries = 0
                while True:
                    run = subprocess.run([str(binary), str(reject), str(disabled), str(failure)],
                                         capture_output=True, text=True, timeout=20,
                                         env={**os.environ, 'TSAN_OPTIONS': 'halt_on_error=1:exitcode=66'})
                    log = run.stdout + run.stderr
                    if not (tsan and retries < 7 and run.returncode == 66 and not run.stdout
                            and run.stderr.splitlines() == [
                                'FATAL: ThreadSanitizer: encountered an incompatible memory layout but was unable to disable ASLR (perhaps sandboxing is enabled?).',
                                'FATAL: Please rerun with lower ASLR entropy, ASLR disabled, and/or sandboxing disabled.',
                            ]):
                        break
                    retries += 1
                    (output / f'{label}-{case}-layout-{retries}.log').write_text(log)
                (output / (label + '-' + case + '.log')).write_text(log)
                expected_race = label == 'tsan' and args.expect_race
                passed = (run.returncode == 66 and 'WARNING: ThreadSanitizer: data race' in log and '_load_variant_from_cache' in log) if expected_race else run.returncode == 0
                result['checks'].append({'label': label + '-' + case, 'exit': run.returncode, 'expected_race': expected_race, 'pass': passed})
                if retries:
                    result['checks'][-1]['layout_retries'] = retries
        expected = expected_checks(args.part)
        ran = {c['label'] for c in result['checks']}
        result['not_run'] = [label for label in expected if label not in ran]
        result['pass'] = not result['not_run'] and len(result['checks']) == len(expected) and all(c.get('pass', c['exit'] == 0) for c in result['checks'])
        for label in result['not_run']:
            print(f'NOT RUN {label}', file=sys.stderr)
    (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
    return 0 if args.emit_only or result['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
