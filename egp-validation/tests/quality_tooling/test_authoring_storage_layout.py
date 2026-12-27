"""Inactive per-target objectdir controls; all target/reservation APIs are inert."""
import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[3]
HELPER=ROOT/'egp-tools/xmake/authoring_storage_layout.lua'
spec=importlib.util.spec_from_file_location('layout_inert_lua',Path(__file__).with_name('test_authoring_storage_batches.py'))
lua=importlib.util.module_from_spec(spec);spec.loader.exec_module(lua)

DOUBLES=r'''
context={enabled=true,job_root='/synthetic/.egp-data/job',generation=string.rep('a',32),configuration_id=string.rep('b',64),platform='linux',arch='x86_64',mode='debug'}
local claims,sets=0,0
local route='1'
os.getenv=function(name)assert(name=='EGP_NATIVE_WORLD_ONLY');return route end
os.execute=function()error('no process')end;io=nil;require=nil
path={is_absolute=function(p)return p:sub(1,1)=='/' or p:match('^%a:/')~=nil end,
 join=function(...)return table.concat({...},'/')end,absolute=function(p)return p end}
import=function(name)assert(name=='core.project.config');return{get=function(k)assert(k=='mode');return context.mode end}end
local function target(name)
 local t={name_value=name,dir='unchanged-objects',properties={},targetdir='retained-binary',dependir='retained-deps'}
 function t:name()return self.name_value end
 function t:kind()return self.name_value=='egp-world' and 'static' or 'binary' end
 function t:plat()return context.platform end
 function t:arch()return context.arch end
 function t:set(k,v)assert(k=='objectdir','only direct objectdir may be changed');sets=sets+1;self.dir=v end
 function t:objectdir()return self.dir end
 function t:data(k)return self.properties[k]end
 function t:data_set(k,v)self.properties[k]=v end
 function t:sourcebatches()error('layout must never query batches')end
 return t
end
local primary,shared=target('egp-world-authoring-storage'),target('egp-world')
local reservation={claim=function(request)
 claims=claims+1
 local receipt={state='RESERVED',proof_id=string.rep('c',64)}
 for k,v in pairs(request)do receipt[k]=v end
 return receipt
end}
'''

class LayoutTests(unittest.TestCase):
    def run_case(self,body):
        return lua.run_inert(HELPER.read_text(encoding='utf-8-sig')+'\n'+DOUBLES+'\n'+body)

    def test_fresh_primary_only_setter_and_late_observation(self):
        self.run_case("local x=create(context,reservation);assert(sets==0 and claims==0);x.on_load(primary);assert(sets==1 and claims==1);assert(shared.dir=='unchanged-objects');local r=x.on_config(primary);assert(r.objectdir==context.job_root..'/intermediates/'..context.generation..'/egp-world-authoring-storage');assert(not r.cleanup_authorized and not r.compile_verified);assert(primary.targetdir=='retained-binary' and primary.dependir=='retained-deps')")

    def test_mode_arch_generation_and_reserved_scope_isolation(self):
        for platform,arch,mode,generation in [('linux','x86_64','release','d'*32),('windows','x64','debug','e'*32)]:
            body="context.platform='%s';context.arch='%s';context.mode='%s';context.generation='%s';"%(platform,arch,mode,generation)
            if platform=='windows':body+="context.job_root='D:/synthetic/.egp-data/job';"
            self.run_case(body+"local x=create(context,reservation);x.on_load(primary);local r=x.on_config(primary);assert(r.objectdir:find(context.generation,1,true));assert(shared.dir=='unchanged-objects')")

    def test_unreserved_claim_refuses_before_setter(self):
        self.run_case("reservation.claim=function()return nil end;local x=create(context,reservation);assert(not pcall(x.on_load,primary));assert(sets==0);assert(not pcall(x.on_load,primary))")

    def test_wrong_reservation_identity_refuses(self):
        for key,value in [('generation',"string.rep('0',32)"),('objectdir',"'/outside'"),('configuration_id',"string.rep('0',64)"),('target',"'egp-world'"),('proof_id',"'bad'")]:
            self.run_case("local claim=reservation.claim;reservation.claim=function(q)local r=claim(q);r.%s=%s;return r end;local x=create(context,reservation);assert(not pcall(x.on_load,primary));assert(sets==0)"%(key,value))

    def test_default_or_wrong_route_has_no_setter(self):
        self.run_case("context.enabled=false;assert(not pcall(create,context,reservation));assert(sets==0)")
        self.run_case("route='0';local x=create(context,reservation);assert(not pcall(x.on_load,primary));assert(claims==0 and sets==0)")

    def test_shared_or_foreign_target_refused(self):
        self.run_case("local x=create(context,reservation);assert(not pcall(x.on_load,shared));assert(sets==0 and claims==0)")
        self.run_case("local x=create(context,reservation);assert(not pcall(x.on_load,target('other')));assert(sets==0)")

    def test_repeated_application_or_other_helper_refuses(self):
        self.run_case("local x=create(context,reservation);x.on_load(primary);assert(not pcall(x.on_load,primary));assert(sets==1 and claims==1)")
        self.run_case("local x=create(context,reservation);x.on_load(primary);local y=create(context,reservation);assert(not pcall(y.on_load,primary));assert(sets==1 and claims==1)")

    def test_early_or_stale_observation_refuses(self):
        self.run_case("local x=create(context,reservation);assert(not pcall(x.on_config,primary));assert(sets==0)")
        self.run_case("local x=create(context,reservation);x.on_load(primary);assert(not pcall(x.on_config,target('egp-world-authoring-storage')))")

    def test_after_load_relocation_outside_reserved_scope_refuses(self):
        self.run_case("local x=create(context,reservation);x.on_load(primary);primary.dir='/synthetic/.egp-data/build/o/hash';assert(not pcall(x.on_config,primary));assert(shared.dir=='unchanged-objects')")

    def test_xmake_appended_target_profile_suffix_stays_inside(self):
        self.run_case("local x=create(context,reservation);x.on_load(primary);primary.dir=primary.dir..'/egp-world-authoring-storage/linux/x86_64/debug';local r=x.on_config(primary);assert(r.observed_objectdir~=r.objectdir)")

    def test_changed_marker_and_mode_refuse(self):
        self.run_case("local x=create(context,reservation);x.on_load(primary);primary.properties['egp.storage.authoring.layout'].generation='changed';assert(not pcall(x.on_config,primary))")
        self.run_case("local x=create(context,reservation);x.on_load(primary);context.mode='release';assert(not pcall(x.on_config,primary))")

    def test_invalid_paths_or_missing_reservation_refuse(self):
        for value in ('/synthetic/user','/synthetic/.egp-data/../job','/synthetic/.egp-data//job','/synthetic/.egp-data/job/'):
            self.run_case("context.job_root=%s;assert(not pcall(create,context,reservation));assert(sets==0)"%lua.common.lua_literal(value))
        self.run_case("assert(not pcall(create,context,{}));assert(sets==0)")

    def test_caught_reservation_reentry_has_zero_setters_and_closed_attempt(self):
        for nested in ('x.on_load(primary)','x.on_config(primary)'):
            with self.subTest(nested=nested):
                self.run_case("local x=create(context,reservation);local claim=reservation.claim;local caught=false;reservation.claim=function(q)caught=not pcall(function()"+nested+"end);return claim(q)end;assert(not pcall(x.on_load,primary));assert(caught and sets==0 and claims==1);assert(primary.dir=='unchanged-objects' and shared.dir=='unchanged-objects');assert(next(primary.properties)==nil);assert(not pcall(x.on_load,primary));assert(not pcall(x.on_config,primary));assert(sets==0)")

    def test_caught_pre_set_access_reentry_has_no_claim_or_setter(self):
        for method in ('name','kind','plat','arch','data'):
            for nested in ('x.on_load(primary)','x.on_config(primary)'):
                with self.subTest(method=method,nested=nested):
                    self.run_case("local x=create(context,reservation);local original=primary."+method+";local caught=false;primary."+method+"=function(self,...)caught=not pcall(function()"+nested+"end);return original(self,...)end;assert(not pcall(x.on_load,primary));assert(caught and sets==0 and claims==0);assert(primary.dir=='unchanged-objects' and shared.dir=='unchanged-objects');assert(not pcall(x.on_config,primary));assert(not pcall(x.on_load,primary))")

    def test_caught_setter_reentry_never_commits_marker_or_observation(self):
        for nested in ('x.on_load(primary)','x.on_config(primary)'):
            with self.subTest(nested=nested):
                self.run_case("local x=create(context,reservation);local original=primary.set;local caught=false;function primary:set(k,v)original(self,k,v);caught=not pcall(function()"+nested+"end)end;assert(not pcall(x.on_load,primary));assert(caught and sets==1);assert(next(primary.properties)==nil);assert(shared.dir=='unchanged-objects');local applied=primary.dir;assert(not pcall(x.on_config,primary));assert(not pcall(x.on_load,primary));assert(primary.dir==applied and sets==1)")

    def test_caught_marker_write_reentry_never_yields_positive_observation(self):
        for nested in ('x.on_load(primary)','x.on_config(primary)'):
            with self.subTest(nested=nested):
                self.run_case("local x=create(context,reservation);local original=primary.data_set;local caught=false;function primary:data_set(k,v)original(self,k,v);caught=not pcall(function()"+nested+"end)end;assert(not pcall(x.on_load,primary));assert(caught and sets==1);assert(shared.dir=='unchanged-objects');assert(not pcall(x.on_config,primary));assert(not pcall(x.on_load,primary));assert(sets==1)")

    def test_caught_post_set_access_reentry_cannot_observe_or_retry(self):
        for method in ('name','kind','plat','arch','data','objectdir'):
            for nested in ('x.on_load(primary)','x.on_config(primary)'):
                with self.subTest(method=method,nested=nested):
                    self.run_case("local x=create(context,reservation);x.on_load(primary);local applied=primary.dir;local original=primary."+method+";local caught=false;primary."+method+"=function(self,...)caught=not pcall(function()"+nested+"end);return original(self,...)end;local ok,result=pcall(x.on_config,primary);assert(caught and not ok and type(result)~='table');assert(not pcall(x.on_load,primary));assert(not pcall(x.on_config,primary));assert(primary.dir==applied and shared.dir=='unchanged-objects' and sets==1)")

    def test_fresh_valid_nonreentrant_target_unaffected_after_separate_poison(self):
        self.run_case("local x=create(context,reservation);local claim=reservation.claim;reservation.claim=function(q)pcall(x.on_config,primary);return claim(q)end;assert(not pcall(x.on_load,primary));assert(sets==0);reservation.claim=claim;local y=create(context,reservation);y.on_load(primary);local r=y.on_config(primary);assert(r.target=='egp-world-authoring-storage' and not r.cleanup_authorized and not r.compile_verified);assert(shared.dir=='unchanged-objects' and sets==1);assert(not pcall(x.on_config,primary));assert(not pcall(y.on_config,primary))")

    def test_supported_setter_and_standalone_route_source(self):
        source=HELPER.read_text(encoding='utf-8-sig')
        self.assertIn('target:set("objectdir", objectdir)',source)
        self.assertNotIn('sourcebatches()',source);self.assertNotIn('os.rename',source);self.assertNotIn('io.',source)
        actual=(ROOT/'egp-tools/fbx2gltf/build.lua').read_text()
        self.assertIn('target:set("objectdir",',actual)
        root=(ROOT/'xmake.lua').read_text()
        self.assertNotIn('authoring_storage_layout',root)
        standalone=root[root.index('includes("egp-tools/xmake/native_world.lua")'):root.index('add_rules("egp.pathmap")')]
        self.assertIn('    return',standalone)
        self.assertNotIn('platforms/options.lua',standalone.split('-- egp.pathmap')[0])

if __name__=='__main__':unittest.main()
