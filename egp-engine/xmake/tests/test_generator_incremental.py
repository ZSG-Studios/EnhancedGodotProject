"""One real app-icon generator + tiny C++ consumer, isolated from engine builds."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
LOG = ROOT / '.egp-data/logs/xmake-migration/worker-1/generator-incremental'
TOOL = ROOT / '.egp-data/cache/xmake/tool/xmake-bundle-v3.1.3.linux.x86_64'


class GeneratorRelocationRegression(unittest.TestCase):
    def test_vendor_only_helper_move_and_real_input_change(self):
        LOG.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix='fixture-', dir=LOG))
        authored, output = scratch / 'authored', scratch / 'generated'
        (authored / 'main').mkdir(parents=True)
        output.mkdir()
        shutil.copy2(ROOT / 'egp-engine/main/main_builders.py', authored / 'main/main_builders.py')
        shutil.copy2(ROOT / 'egp-engine/main/app_icon.png', authored / 'main/app_icon.png')
        profiles = []
        for name in ['graph-a', 'graph-b']:
            profile = scratch / name
            (profile / 'generators').mkdir(parents=True)
            shutil.copy2(ROOT / 'egp-engine/xmake/generate.py', profile / 'generate.py')
            shutil.copy2(ROOT / 'egp-engine/xmake/target_profiles.json', profile / 'target_profiles.json')
            shutil.copy2(ROOT / 'egp-engine/xmake/generators/support.py', profile / 'generators/support.py')
            (profile / 'vendor.lua').write_text('-- ' + name + ' unrelated vendor-only metadata\n')
            profiles.append(profile)
        header = output / 'main/app_icon.gen.h'
        job = dict(name='app_icon', helper='main/main_builders.py', function='make_app_icon',
                   outputs=[str(header)], inputs=[str(authored / 'main/app_icon.png')], values=None, extra=[])
        (scratch / 'job.json').write_text(json.dumps(job))
        driver = scratch / 'driver.py'
        driver.write_text('''import importlib.util,json,sys
from pathlib import Path
profile,source,output,job=map(Path,sys.argv[1:])
s=importlib.util.spec_from_file_location("egp_fixture_generator",profile/"generate.py")
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
m.execute(source,output,[json.loads(job.read_text())],m.Options(production=False))
''')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONHASHSEED='0',
                   XMAKE_GLOBALDIR=str(scratch / 'global'),
                   XMAKE_CONFIGDIR=str(scratch / 'config'), NO_COLOR='1', XMAKE_COLORTERM='nocolor')
        records = []

        def run(name, args):
            p = subprocess.run(list(map(str, args)), cwd=ROOT, env=env, capture_output=True, text=True)
            log = scratch / (name + '.log')
            log.write_text(p.stdout + p.stderr)
            records.append(dict(name=name, command=list(map(str, args)), cwd=str(ROOT), exit=p.returncode, log=str(log)))
            (scratch / 'commands.json').write_text(json.dumps(records, indent=2))
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            return p.stdout

        def generate(name, profile):
            return json.loads(run(name, [sys.executable, driver, profile, authored, output, scratch / 'job.json']))

        self.assertEqual(generate('first', profiles[0])['regenerated'], ['app_icon'])
        project = scratch / 'consumer'
        project.mkdir()
        (project / 'consumer.cpp').write_text('#include "main/app_icon.gen.h"\nunsigned icon_byte(unsigned i) { return app_icon_png[i % sizeof(app_icon_png)]; }\n')
        (project / 'xmake.lua').write_text(f'''set_project("generator-boundary-fixture")
target("consumer")
 set_kind("object")
 set_objectdir("{(scratch / 'build/objects').as_posix()}")
 set_dependir("{(scratch / 'build/dependencies').as_posix()}")
 set_autogendir("{(scratch / 'build/autogen').as_posix()}")
 set_policy("build.ccache",false)
 set_languages("cxx17")
 add_includedirs("{output.as_posix()}")
 add_files("consumer.cpp")
''')
        run('configure', [TOOL, 'f', '-P', project, '-p', 'linux', '-a', 'x86_64', '-m', 'debug', '-y'])
        (scratch / 'build/dependencies/consumer/linux/x86_64/debug').mkdir(parents=True, exist_ok=True)
        run('consumer-first', [TOOL, 'build', '-P', project, '-vD', '-j16', 'consumer'])
        objects = list((scratch / 'build').rglob('consumer.cpp.o'))
        self.assertEqual(len(objects), 1)
        obj = objects[0]
        object_before = (obj.stat().st_mtime_ns, hashlib.sha256(obj.read_bytes()).hexdigest())
        header_before = (header.stat().st_mtime_ns, hashlib.sha256(header.read_bytes()).hexdigest())
        moved = generate('relocated-vendor-only', profiles[1])
        # Record content/mtime even on the first failing oracle run.
        (scratch / 'relocation.json').write_text(json.dumps(dict(result=moved, header_before=header_before,
             header_after=(header.stat().st_mtime_ns, hashlib.sha256(header.read_bytes()).hexdigest())), indent=2))
        self.assertEqual(moved['regenerated'], [])
        self.assertEqual((header.stat().st_mtime_ns, hashlib.sha256(header.read_bytes()).hexdigest()), header_before)
        run('consumer-relocated', [TOOL, 'build', '-P', project, '-vD', '-j16', 'consumer'])
        self.assertEqual((obj.stat().st_mtime_ns, hashlib.sha256(obj.read_bytes()).hexdigest()), object_before)
        # Preserve mtime: content, not stat, must invalidate a real generator input.
        image = authored / 'main/app_icon.png'
        stamp = image.stat()
        image.write_bytes(image.read_bytes() + b'\x00')
        os.utime(image, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertEqual(generate('changed-input', profiles[1])['regenerated'], ['app_icon'])
        self.assertNotEqual(hashlib.sha256(header.read_bytes()).hexdigest(), header_before[1])
        run('consumer-changed', [TOOL, 'build', '-P', project, '-vD', '-j16', 'consumer'])
        self.assertNotEqual(obj.stat().st_mtime_ns, object_before[0])
        self.assertNotEqual(hashlib.sha256(obj.read_bytes()).hexdigest(), object_before[1])
        # Tool bytes still participate: unrelated comment changes trigger generator
        # evaluation, while vendor metadata not used by this job does not.
        with (profiles[1] / 'generators/support.py').open('a') as f:
            f.write('\n# fixture tool-content change\n')
        self.assertEqual(generate('changed-tool', profiles[1])['regenerated'], ['app_icon'])
        (scratch / 'result.json').write_text(json.dumps(dict(status='passed', relocation_skipped=True,
             consumer_unchanged=True, changed_input_propagates=True, changed_tool_reexecutes=True,
             engine_builds=0, engine_runtime=0, fixture_object=str(obj)), indent=2))
        print('fixture evidence: ' + str(scratch))


if __name__ == '__main__':
    unittest.main()
