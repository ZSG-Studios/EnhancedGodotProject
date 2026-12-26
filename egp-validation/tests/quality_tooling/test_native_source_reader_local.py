"""Opt-in local compatibility: self-authored scratch Git objects, no EGP payloads."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "egp-tools/xmake"))
import native_source_mirror as m
import native_source_reader as r


class LocalCompatibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Explicit isolated test inputs; no executable discovery or user config.
        cls.git = os.environ['EGP_FIXTURE_GIT']
        cls.base = Path(os.environ['EGP_READER_FIXTURE']).resolve()
        if '.egp-data' not in cls.base.parts or cls.base.exists():
            raise ValueError('Fresh ignored scratch fixture required')
        cls.base.mkdir(parents=True)
        cls.template = cls.base/'empty-template'; cls.template.mkdir()
        cls.env={'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':os.devnull,
                 'GIT_NO_REPLACE_OBJECTS':'1','GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0',
                 'GIT_AUTHOR_NAME':'Fixture Author','GIT_AUTHOR_EMAIL':'fixture@example.invalid',
                 'GIT_COMMITTER_NAME':'Fixture Author','GIT_COMMITTER_EMAIL':'fixture@example.invalid',
                 'GIT_AUTHOR_DATE':'2000-01-01T00:00:00+0000','GIT_COMMITTER_DATE':'2000-01-01T00:00:00+0000'}
        cls.root=cls.base/'root'; cls.child=cls.base/'child'
        for repo in (cls.root,cls.child):
            cls.command(None,['init','--initial-branch=main','--template='+str(cls.template),str(repo)])
        cls.main_bytes=b'// self-authored root fixture\n'
        cls.child_bytes=b'// self-authored nested fixture\n'
        cls.main_blob=cls.command(cls.root,['hash-object','-w','--stdin'],cls.main_bytes).decode().strip()
        cls.child_blob=cls.command(cls.child,['hash-object','-w','--stdin'],cls.child_bytes).decode().strip()
        tree=cls.command(cls.child,['mktree'],f'100644 blob {cls.child_blob}\tchild.cpp\n'.encode()).decode().strip()
        cls.child_commit=cls.command(cls.child,['commit-tree',tree],b'authored child fixture\n').decode().strip()
        ignore=cls.command(cls.root,['hash-object','-w','--stdin'],b'ignored.tmp\n').decode().strip()
        tree=cls.command(cls.root,['mktree'],f'100644 blob {ignore}\t.gitignore\n160000 commit {cls.child_commit}\tchild\n100644 blob {cls.main_blob}\tmain.cpp\n'.encode()).decode().strip()
        cls.root_commit=cls.command(cls.root,['commit-tree',tree],b'authored root fixture\n').decode().strip()
        for repo,commit in ((cls.root,cls.root_commit),(cls.child,cls.child_commit)):
            cls.command(repo,['update-ref','refs/heads/main',commit])
        # Deliberately different physical bytes. Reader must return objects only.
        (cls.root/'main.cpp').write_bytes(b'working text excluded\n')
        (cls.root/'.gitignore').write_bytes(b'ignored.tmp\n')
        (cls.root/'ignored.tmp').write_bytes(b'ignored inert fixture\n')
        (cls.root/'untracked.cpp').write_bytes(b'untracked inert fixture\n')
        (cls.child/'child.cpp').write_bytes(b'working child excluded\n')
        cls.stores=(r.Store('',cls.root_commit,str(cls.root/'.git'),('main.cpp','child')),
                    r.Store('child',cls.child_commit,str(cls.child/'.git'),('child.cpp',)))
        (cls.base/'identities.json').write_text(json.dumps({'root':cls.root_commit,'child':cls.child_commit,
                    'main_blob':cls.main_blob,'child_blob':cls.child_blob},indent=2)+'\n')

    @classmethod
    def command(cls,repo,args,data=None):
        command=[cls.git,'--no-replace-objects','-c','protocol.allow=never']
        if repo:command+=['--git-dir='+str(repo/'.git')]
        result=subprocess.run(command+args,input=data,env=cls.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
        if result.returncode:raise RuntimeError('Authored fixture Git operation failed: '+args[0])
        return result.stdout

    def test_exact_main_and_nested_with_planner(self):
        reader=r.LocalReader(self.git,self.stores)
        pins=tuple(m.Repository(s.mount,s.commit) for s in self.stores)
        request=m.Request(pins,pins,(m.Input('main.cpp','authored',('root',)),
                         m.Input('child/child.cpp','authored',('nested',))),configuration_id='a'*64)
        result=m.describe(request,reader,action='project')
        self.assertEqual(tuple(f.data for f in result.files),(self.main_bytes,self.child_bytes))
        self.assertFalse(result.materialized or result.compile_eligible)

    def test_ignored_and_untracked_are_not_members(self):
        for path in ('ignored.tmp','untracked.cpp'):
            stores=(replace(self.stores[0],paths=(path,)),)
            with self.subTest(path=path),self.assertRaises(ValueError):
                r.LocalReader(self.git,stores).tree('',self.root_commit)

    def test_wrong_revision_not_silently_consumed(self):
        reader=r.LocalReader(self.git,self.stores)
        with self.assertRaises(ValueError):reader.tree('',self.child_commit)
        # Even an available commit in the child store cannot replace its pinned edge.
        stores=(self.stores[0],replace(self.stores[1],commit='f'*40))
        with self.assertRaisesRegex(ValueError,'parent gitlink'):
            r.LocalReader(self.git,stores).tree('child','f'*40)

    def test_arbitrary_blob_and_physical_edits_excluded(self):
        reader=r.LocalReader(self.git,self.stores)
        with self.assertRaises(ValueError):reader.blob('',self.main_blob)
        reader.tree('',self.root_commit)
        self.assertEqual(reader.blob('',self.main_blob),self.main_bytes)
        self.assertNotEqual((self.root/'main.cpp').read_bytes(),self.main_bytes)
        with self.assertRaises(ValueError):reader.blob('',self.child_blob)


if __name__=='__main__':unittest.main()
