"""Inert producer-shaped table fixtures only; no reader, host or writer."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'egp-tools/xmake'))
import native_inventory_projection as c
import native_source_mirror as m
import native_source_projection as a


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.profile=c.Profile('native_editor','debug','linux','a'*64,'2'*40)
        flags=dict(name='native_editor',mode='debug',platform='linux',core_configuration_id='a'*64,
                   enabled=False,product_enabled=False,compile_eligible=False,header_closure_known=False)
        self.row=dict(workspace_path='egp-engine/a.h',repository='egp-engine',commit='2'*40,relative='a.h',blob='3'*40,mode='100644',roles={'header':True,'vendor:jpeg-8':True,'vendor:jpeg-12':True})
        self.inv=dict(flags,engine_commit='2'*40,tracked=[self.row],generated=[dict(relative='a.gen.h',roles={'core':True,'header':True})],staged=[dict(relative='compression/a.gen.h',output='a.gen.h')],unresolved=[],missing_generated=[],compression_inventory_missing=False)
        self.headers=dict(flags,headers=[dict(relative='a.h',generated=False,repository='egp-engine',commit='2'*40,blob='3'*40,roles={'include':True}),dict(relative='a.gen.h',generated=True,roles={'core':True},sha256='b'*64,staged='compression/a.gen.h')],issues=[],groups_without_headers=['harfbuzz'],roots=[dict(relative='',declarations=[dict(role='engine',index=1)])])
        receipt=dict(status='complete',produced_outputs=['a.gen.h'],output_sha256={'a.gen.h':'b'*64},missing_outputs=[])
        self.receipts=(c.BoundReceipt(self.profile,'core',receipt),c.BoundReceipt(self.profile,'compression',deepcopy(receipt)))
        self.pins=(m.Repository('','1'*40),m.Repository('egp-engine','2'*40))
        self.host=(a.Identity('egp-engine/a.h','egp-engine','2'*40,'a.h','3'*40,'100644',('header',)),)
    def call(self):return c.convert(self.profile,self.inv,self.headers,self.receipts,self.pins,self.pins,self.host)
    def test_exact_join_and_separate_diagnostics(self):
        before=deepcopy((self.inv,self.headers,self.receipts))
        result=self.call()
        self.assertEqual(result.inventory.outputs[0].staged_relative,'compression/a.gen.h')
        self.assertIn('vendor:jpeg-12',result.inventory.tracked[0].roles)
        self.assertIn('roots',dict(result.header_diagnostics))
        self.assertFalse(result.handoff.admitted or result.handoff.compile_eligible)
        self.assertIn('vendor-headers:harfbuzz',result.handoff.prerequisites)
        self.assertEqual(before,(self.inv,self.headers,self.receipts))
    def test_profile_and_binding_drift_refused(self):
        for key,value in [('mode','release'),('core_configuration_id','f'*64),('product_enabled',True)]:
            original=self.headers[key];self.headers[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.call()
            self.headers[key]=original
        self.receipts=(replace(self.receipts[0],profile=replace(self.profile,mode='release')),)
        with self.assertRaises(ValueError):self.call()
    def test_partial_authored_and_host_rows_refused(self):
        del self.row['mode']
        with self.assertRaises(KeyError):self.call()
        self.row['mode']='100644';self.headers['headers'][0]['blob']='4'*40
        with self.assertRaises(ValueError):self.call()
        self.headers['headers'][0]['blob']='3'*40;self.host=()
        with self.assertRaises(ValueError):self.call()
    def test_missing_ambiguous_and_partial_receipts_refused(self):
        original=self.receipts
        for receipts in ((),original+(c.BoundReceipt(self.profile,'vendor',deepcopy(original[0].table)),),
                         (c.BoundReceipt(self.profile,'core',dict(original[0].table,output_sha256={})),)):
            self.receipts=receipts
            with self.subTest(receipts=receipts),self.assertRaises(ValueError):self.call()
    def test_digest_stage_and_role_drift_refused(self):
        self.headers['headers'][1]['sha256']='c'*64
        with self.assertRaises(ValueError):self.call()
        self.headers['headers'][1]['sha256']='b'*64
        self.inv['staged'][0]['relative']='other/a.gen.h'
        with self.assertRaises(ValueError):self.call()
        self.inv['staged'][0]['relative']='compression/a.gen.h'
        self.inv['generated'][0]['roles']={'protocol':True}
        with self.assertRaises(ValueError):self.call()
    def test_diagnostics_and_missing_flags_not_counts(self):
        self.inv['unresolved']=[dict(reason='missing_tracked_identity',workspace_path='egp-engine/missing.h')]
        self.inv['missing_generated']=['missing.gen.h'];self.headers['issues']=[dict(reason='missing_module_digest',input='module.gen.h')]
        result=self.call()
        self.assertTrue(result.handoff.request.unresolved)
        self.assertIn('missing-generated:missing.gen.h',result.handoff.prerequisites)
        self.assertFalse(result.handoff.admitted)


    def test_platform_and_system_receipts_keep_distinct_origins(self):
        self.inv['generated']=[dict(relative='platform/p.h',roles={'protocol':True}),dict(relative='core/script_encryption_key.gen.cpp',roles={'firstparty':True})]
        self.inv['staged']=[];self.headers['headers']=self.headers['headers'][:1]
        self.receipts=tuple(c.BoundReceipt(self.profile,origin,dict(status='complete',produced_outputs=[rel],output_sha256={rel:'c'*64})) for origin,rel in [('platform','platform/p.h'),('system','core/script_encryption_key.gen.cpp')])
        result=self.call()
        self.assertEqual([o.origin for o in result.inventory.outputs],['platform','system'])
        self.assertFalse(result.handoff.admitted)
if __name__=='__main__':unittest.main()

