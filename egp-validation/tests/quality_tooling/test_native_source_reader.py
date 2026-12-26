"""Synthetic Git command responses only; no production object-store read."""
from pathlib import Path
import hashlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "egp-tools/xmake"))
import native_source_reader as r


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.data=b"// inert tracked source\n"
        self.oid=hashlib.sha1(b"blob "+str(len(self.data)).encode()+b"\0"+self.data).hexdigest()
        self.stores=(r.Store("","1"*40,str(Path.cwd()/"inert-root.git"),("child",)),
                     r.Store("child","2"*40,str(Path.cwd()/"inert-child.git"),("source.cpp",)))
        self.reader=r.LocalReader(str(Path.cwd()/"inert-git.exe"),self.stores)
        self.calls=[]
    def command(self,row,args):
        self.calls.append((row.mount,args))
        if args[:2]==["cat-file","-t"]:return b"commit\n" if args[2] in {"1"*40,"2"*40} else b"blob\n"
        if args[0]=="ls-tree":
            if row.mount=="":return b"160000 commit "+b"2"*40+b"\tchild\0"
            return b"100644 blob "+self.oid.encode()+b"\tsource.cpp\0"
        return self.data
    def test_selected_source_and_parent_membership(self):
        with patch.object(self.reader,"_run",side_effect=self.command):
            entries=self.reader.tree("child","2"*40)
            self.assertEqual(entries[0].oid,self.oid)
            self.assertEqual(self.reader.blob("child",self.oid),self.data)
            self.assertEqual(self.calls[0][0],"")
            self.assertTrue(all("show" not in a for _,a in self.calls))
    def test_blob_before_selection_and_unassigned_commit_refused(self):
        with self.assertRaises(ValueError):self.reader.blob("child",self.oid)
        with self.assertRaises(ValueError):self.reader.tree("child","3"*40)
    def test_missing_parent_gitlink_refused(self):
        with patch.object(self.reader,"_run",return_value=b"commit\n"):
            with self.assertRaises(ValueError):self.reader.tree("child","2"*40)
    def test_wrong_name_mode_and_type_refused(self):
        for raw in (b"100644 blob "+self.oid.encode()+b"\tother.cpp\0",
                    b"120000 blob "+self.oid.encode()+b"\tsource.cpp\0",b""):
            reader=r.LocalReader(str(Path.cwd()/"git.exe"),(r.Store("","1"*40,str(Path.cwd()/"x.git"),("source.cpp",)),))
            def run(row,args):return b"commit\n" if args[0]=="cat-file" else raw
            with patch.object(reader,"_run",side_effect=run),self.assertRaises(ValueError):reader.tree("","1"*40)
    def test_changed_blob_and_type_refused(self):
        with patch.object(self.reader,"_run",side_effect=self.command):self.reader.tree("child","2"*40)
        with patch.object(self.reader,"_run",return_value=b"tree\n"),self.assertRaises(ValueError):self.reader.blob("child",self.oid)
        def run(row,args):return b"blob\n" if args[1]=="-t" else b"changed"
        with patch.object(self.reader,"_run",side_effect=run),self.assertRaises(ValueError):self.reader.blob("child",self.oid)
    def test_selection_paths_required(self):
        for paths in ((),("../x",),("x","x")):
            with self.assertRaises(ValueError):r.LocalReader(str(Path.cwd()/"git.exe"),(r.Store("","1"*40,str(Path.cwd()/"x.git"),paths),))
    def test_subprocess_is_read_only_and_has_no_inherited_environment(self):
        from types import SimpleNamespace
        with patch.object(r.Path,"is_dir",return_value=True),patch.object(r.Path,"is_symlink",return_value=False),patch.object(r.Path,"exists",return_value=False),patch.object(r.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout=b"blob\n")) as run:
            self.reader._run(self.stores[0],["cat-file","-t",self.oid])
            args,kw=run.call_args
            self.assertIn("protocol.allow=never",args[0])
            self.assertEqual(kw['env']['GIT_NO_LAZY_FETCH'],'1')
            self.assertEqual(kw['env']['GIT_NO_REPLACE_OBJECTS'],'1')
            self.assertNotIn('PATH',kw['env'])
            self.assertEqual(kw['timeout'],15)


if __name__=="__main__":unittest.main()
