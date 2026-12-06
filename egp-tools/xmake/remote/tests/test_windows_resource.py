"""Offline admission/Job API controls; no Windows process is launched."""
import ctypes
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

REMOTE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('resource_wrapper', REMOTE / 'windows_resource.py')
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)

class ResourceTests(unittest.TestCase):
    def state(self):
        return dict(estimates={'compiler':512*r.MIB}, peaks={}, active={}, limit=1638924288)
    def test_host_budget(self):
        self.assertEqual(r.budget(16773222400,3786407936), (2147483648,1638924288))
    def test_ten_percent(self):
        self.assertEqual(r.budget(40*r.GIB,20*r.GIB), (4*r.GIB,16*r.GIB))
    def test_no_room(self):
        self.assertEqual(r.budget(16*r.GIB,r.GIB)[1],0)
    def test_commit_budget(self):
        self.assertEqual(r.budget(16*r.GIB,8*r.GIB,3*r.GIB)[1],r.GIB)
    def test_overhead(self):
        s=self.state(); s['tree_usage']=1100*r.MIB
        self.assertFalse(r.admission(s,2*r.GIB,'compiler')[1])
    def test_pending(self):
        s=self.state();s['active']={'1':dict(reservation=r.GIB,usage=0)}
        self.assertTrue(r.admission(s,2*r.GIB,'compiler')[1])
        s['active']['2']=dict(reservation=512*r.MIB,usage=0)
        self.assertFalse(r.admission(s,2*r.GIB,'compiler')[1])
    def test_peak_increases_estimate(self):
        s=self.state();s['peaks']['compiler']=r.GIB
        self.assertEqual(r.admission(s,2*r.GIB,'compiler')[0],r.GIB*5//4)
    def test_available_recomputed(self):
        self.assertFalse(r.admission(self.state(),128*r.MIB,'compiler')[1])
    def api(self):
        api=object.__new__(r.Windows);api.k=Mock();api.k.GetStdHandle.return_value=123;api.check=lambda value: value if value else (_ for _ in ()).throw(RuntimeError('API failed'))
        return api
    def test_job_readback(self):
        api=self.api();api.k.CreateJobObjectW.return_value=123
        limits=r.LIMIT();limits.BasicLimitInformation.LimitFlags=0x200;limits.JobMemoryLimit=r.GIB
        api.limits=Mock(return_value=limits)
        self.assertEqual(api.job(r.GIB),123)
        api.k.SetInformationJobObject.assert_called_once()
    def test_bad_cap_fails(self):
        api=self.api();api.limits=Mock(return_value=r.LIMIT())
        with self.assertRaisesRegex(RuntimeError,'readback'):api.job(r.GIB)
    def test_assignment_failure_never_resumes(self):
        api=self.api();api.k.AssignProcessToJobObject.return_value=0
        with self.assertRaisesRegex(RuntimeError,'preserved suspended'):api.spawn(123,['cl.exe','a.cpp'])
        api.k.ResumeThread.assert_not_called()
    def test_membership_failure_never_resumes(self):
        api=self.api();api.limits=Mock(return_value=r.LIMIT())
        with self.assertRaisesRegex(RuntimeError,'preserved suspended'):api.spawn(123,['cl.exe'])
        api.k.ResumeThread.assert_not_called()
    def test_verified_resume_and_stdio(self):
        api=self.api();limits=r.LIMIT();limits.BasicLimitInformation.LimitFlags=0x200;limits.JobMemoryLimit=r.GIB
        api.limits=Mock(return_value=limits)
        def membership(proc,job,p):p._obj.value=1;return 1
        api.k.IsProcessInJob.side_effect=membership
        def create(*args):
            si=args[-2]._obj
            self.assertEqual(si.dwFlags,0x100)
            return 1
        api.k.CreateProcessW.side_effect=create
        api.spawn(123,['cl.exe'])
        api.k.ResumeThread.assert_called_once()

if __name__=='__main__':unittest.main()
