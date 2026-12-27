"""Inert supplied-metadata fixtures, not real xmake or compiler observations."""
import copy
import unittest
from pathlib import Path
import authoring_storage_objects as objects


class CaptureTests(unittest.TestCase):
    def fixture(self, windows=False):
        platform,arch=('windows','x64') if windows else ('linux','x86_64')
        source='D:/synthetic/source' if windows else '/synthetic/source'
        output='D:/synthetic/.egp-data/job/build' if windows else '/synthetic/.egp-data/job/build'
        targets=[]
        for name, expected in ((objects.TARGET,objects.SOURCES),(objects.SHARED,objects.SHARED_SOURCES)):
            suffix='.obj' if windows else '.o'
            targetfile=('bin/storage.exe' if windows else 'bin/storage') if name==objects.TARGET else ('lib/world.lib' if windows else 'lib/world.a')
            targets.append(dict(name=name,kind='binary' if name==objects.TARGET else 'static',
                configuration_id='a'*64,platform=platform,arch=arch,mode='debug',targetfile=output+'/'+targetfile,
                sourcebatches={'c++.build':dict(sourcekind='cxx',sourcefiles=[source+'/'+s for s in expected],
                    objectfiles=[output+'/.objs/'+name+'/unit'+str(i)+suffix for i in range(len(expected))])}))
        context=dict(platform=platform,arch=arch,mode='debug',configuration_id='a'*64,source_root=source,output_root=output)
        return targets,context

    def test_linux_exact_membership_keeps_shared_separate(self):
        targets,context=self.fixture();r=objects.capture(targets,**context)
        self.assertEqual([x.source for x in r.direct],list(objects.SOURCES))
        self.assertEqual([x.source for x in r.shared],list(objects.SHARED_SOURCES))
        self.assertFalse(any(x.shared for x in r.direct));self.assertTrue(all(x.shared for x in r.shared))
        self.assertEqual(r.archive,'lib/world.a');self.assertFalse(r.cleanup_authorized);self.assertFalse(r.compile_verified)
        self.assertEqual(len(set(x.object for x in r.direct+r.shared)),10)

    def test_windows_absolute_batches(self):
        targets,context=self.fixture(True)
        for target in targets:
            b=target['sourcebatches']['c++.build']
            b['sourcefiles']=[s.replace('/','\\') for s in b['sourcefiles']]
            b['objectfiles']=[s.replace('/','\\') for s in b['objectfiles']]
        self.assertEqual(len(objects.capture(targets,**context).direct),8)

    def test_batch_and_target_iteration_order_not_source_identity(self):
        targets,context=self.fixture();b=targets[0]['sourcebatches'].pop('c++.build')
        targets[0]['sourcebatches']={str(n):dict(sourcekind='cxx',sourcefiles=[s],objectfiles=[o]) for n,(s,o) in reversed(list(enumerate(zip(b['sourcefiles'],b['objectfiles']))))}
        targets.reverse();self.assertEqual([r.source for r in objects.capture(targets,**context).direct],list(objects.SOURCES))

    def test_missing_partial_sparse_malformed_batches(self):
        for edit in ('missing','partial','sparse','kind','empty'):
            targets,c=self.fixture();b=targets[0]['sourcebatches']['c++.build']
            if edit=='missing':b.pop('objectfiles')
            if edit=='partial':b['objectfiles'].pop()
            if edit=='sparse':b['sourcefiles']={0:b['sourcefiles'][0]}
            if edit=='kind':b['sourcekind']='cc'
            if edit=='empty':targets[0]['sourcebatches']={}
            with self.subTest(edit=edit),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_duplicate_object_within_and_across_owners(self):
        for cross in (False,True):
            targets,c=self.fixture();direct=targets[0]['sourcebatches']['c++.build'];other=targets[1 if cross else 0]['sourcebatches']['c++.build']
            other['objectfiles'][1]=direct['objectfiles'][0]
            with self.subTest(cross=cross),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_missing_or_foreign_sources(self):
        targets,c=self.fixture();targets[0]['sourcebatches']['c++.build']['sourcefiles'][0]=c['source_root']+'/other.cpp'
        with self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_duplicate_source(self):
        targets,c=self.fixture();b=targets[0]['sourcebatches']['c++.build'];b['sourcefiles'][1]=b['sourcefiles'][0]
        with self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_missing_unknown_duplicate_owner(self):
        for edit in ('missing','unknown','duplicate'):
            targets,c=self.fixture()
            if edit=='missing':targets.pop()
            if edit=='unknown':targets[1]['name']='product'
            if edit=='duplicate':targets[1]['name']=objects.TARGET
            with self.subTest(edit=edit),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_configuration_arch_mode_and_kind(self):
        for field,value in (('configuration_id','b'*64),('platform','windows'),('arch','arm64'),('mode','release'),('kind','object')):
            targets,c=self.fixture();targets[0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_paths_no_escape_relative_or_guess(self):
        for value in ('relative.o','/outside/a.o','/synthetic/.egp-data/job/build/.objs/../a.o','/synthetic/.egp-data/job/build//.objs/a.o'):
            targets,c=self.fixture();targets[0]['sourcebatches']['c++.build']['objectfiles'][0]=value
            with self.subTest(value=value),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_source_and_output_scope_separated(self):
        targets,c=self.fixture();c['output_root']=c['source_root']+'/.egp-data/build'
        with self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_shared_source_never_admitted_as_direct(self):
        targets,c=self.fixture();targets[0]['sourcebatches']['c++.build']['sourcefiles'][0]=c['source_root']+'/'+objects.SHARED_SOURCES[0]
        with self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_product_not_object_and_archive_exact(self):
        for edit in ('mixed','archive'):
            targets,c=self.fixture()
            if edit=='mixed':targets[0]['targetfile']=targets[0]['sourcebatches']['c++.build']['objectfiles'][0]
            else:targets[1]['targetfile']=c['output_root']+'/lib/world.so'
            with self.subTest(edit=edit),self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_windows_case_collisions(self):
        targets,c=self.fixture(True);b=targets[0]['sourcebatches']['c++.build'];b['objectfiles'][1]=b['objectfiles'][0].upper()
        with self.assertRaises(ValueError):objects.capture(targets,**c)

    def test_metadata_is_not_compiler_or_authority_evidence(self):
        targets,c=self.fixture();r=objects.capture(targets,**c)
        self.assertFalse(hasattr(r.direct[0],'sha256'));self.assertFalse(hasattr(r.direct[0],'exit'))
        with self.assertRaises(AttributeError):r.cleanup_authorized=True

    def test_existing_project_batch_alignment_contract(self):
        root=Path(__file__).resolve().parents[3]
        source=(root/'egp-engine/xmake/native_object_observations.lua').read_text()
        self.assertIn('array_size(batch.objectfiles) == count',source)
        self.assertIn('batch.sourcefiles[index]',source)
        self.assertIn('batch.objectfiles[index]',source)
        self.assertIn('Repeated native object output',source)


if __name__=='__main__':unittest.main()
