"""In-process inert Lua target doubles only: no xmake, process or file producer."""
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT/'egp-tools/xmake/authoring_storage_batches.lua'
LIBRARY = Path('C:/Program Files/obs-studio/bin/64bit/lua51.dll')
LIBRARY_SHA = '76c1e7f7faaa8fb603bf63bc979c31fb02f3c12b6b335435bfdd77cce61bedf4'
sys.path.insert(0,str(ROOT/'egp-tools/xmake/validation'))
import authoring_storage_objects as capture
spec=importlib.util.spec_from_file_location('wayland_lua_literal',Path(__file__).with_name('test_native_wayland_helper.py'))
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)


def run_inert(source):
    if not LIBRARY.is_file():raise unittest.SkipTest('existing qualified in-process Lua unavailable')
    if hashlib.sha256(LIBRARY.read_bytes()).hexdigest()!=LIBRARY_SHA:
        raise AssertionError('qualified existing Lua identity changed')
    library=ctypes.CDLL(str(LIBRARY))
    api={'luaL_newstate':([],ctypes.c_void_p),'luaL_openlibs':([ctypes.c_void_p],None),
         'luaL_loadstring':([ctypes.c_void_p,ctypes.c_char_p],ctypes.c_int),
         'lua_pcall':([ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int],ctypes.c_int),
         'lua_tolstring':([ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p],ctypes.c_char_p),
         'lua_getfield':([ctypes.c_void_p,ctypes.c_int,ctypes.c_char_p],None),
         'lua_close':([ctypes.c_void_p],None)}
    for name,(args,result) in api.items():
        function=getattr(library,name);function.argtypes=args;function.restype=result
    state=library.luaL_newstate()
    if not state:raise RuntimeError('inert Lua state allocation failed')
    try:
        library.luaL_openlibs(state)
        if library.luaL_loadstring(state,source.encode()) or library.lua_pcall(state,0,0,0):
            error=library.lua_tolstring(state,-1,None)
            raise AssertionError(error.decode() if error else 'Lua control failed')
        library.lua_getfield(state,-10002,b'snapshot')
        value=library.lua_tolstring(state,-1,None)
        return json.loads(value.decode()) if value else None
    finally:library.lua_close(state)


DOUBLES=r'''
local calls=0
os.execute=function()error('no execution')end
os.vrunv=os.execute
io=nil;require=nil
path={is_absolute=function(p)return p:sub(1,1)=='/' or p:match('^%a:/')~=nil end,
      absolute=function(p,root)if p:sub(1,1)=='/' or p:match('^%a:/') then return p end;return root..'/'..p end}
import=function(name)assert(name=='core.project.config');return{get=function(k)assert(k=='mode');return context.mode end}end
local function make(index)
 local row=fixture[index];local h={}
 function h:name()return row.name end
 function h:kind()return row.kind end
 function h:plat()return context.platform end
 function h:arch()return context.arch end
 function h:targetfile()return row.targetfile end
 function h:sourcebatches()calls=calls+1;return row.sourcebatches end
 return h
end
local primary,shared=make(1),make(2)
function primary:dep(name)assert(name=='egp-world');return shared end
local function encode(v)
 if type(v)=='string' then return string.format('%q',v) end
 if type(v)=='boolean' or type(v)=='number' then return tostring(v) end
 assert(type(v)=='table');local result={};local array=#v>0
 if array then for _,value in ipairs(v)do result[#result+1]=encode(value)end
 else local keys={};for k in pairs(v)do keys[#keys+1]=k end;table.sort(keys)
 for _,k in ipairs(keys)do result[#result+1]=encode(k)..':'..encode(v[k])end end
 return (array and '[' or '{')..table.concat(result,',')..(array and ']' or '}')
end
'''


class BatchExportTests(unittest.TestCase):
    def fixture(self,windows=False):
        platform,arch=('windows','x64') if windows else ('linux','x86_64')
        source='D:/synthetic/source' if windows else '/synthetic/source'
        output='D:/synthetic/.egp-data/output' if windows else '/synthetic/.egp-data/output'
        context=dict(enabled=True,platform=platform,arch=arch,mode='debug',configuration_id='a'*64,source_root=source,output_root=output)
        targets=[]
        for name,units in ((capture.TARGET,capture.SOURCES),(capture.SHARED,capture.SHARED_SOURCES)):
            product='bin/storage' if name==capture.TARGET else ('lib/world.lib' if windows else 'lib/world.a')
            targets.append(dict(name=name,kind='binary' if name==capture.TARGET else 'static',targetfile=output+'/'+product,
                sourcebatches={'c++.build':dict(sourcekind='cxx',sourcefiles=list(units),
                objectfiles=[output+'/.objs/'+name+'/'+str(i)+('.obj' if windows else '.o') for i in range(len(units))])}))
        return targets,context

    def run_case(self,action,edit=None,windows=False):
        fixture,context=self.fixture(windows)
        if edit:edit(fixture,context)
        source=HELPER.read_text(encoding='utf-8-sig')+'\ncontext='+common.lua_literal(context)+'\nfixture='+common.lua_literal(fixture)+'\n'+DOUBLES+'\n'+action
        return run_inert(source)

    def test_actual_lua_snapshots_feed_frozen_python_capture_linux_and_windows(self):
        for windows in (False,True):
            exported=self.run_case("local x=create(context,primary,shared);assert(calls==0);x.on_config(shared);x.on_config(primary);assert(calls==2);snapshot=encode(x.collect())",windows=windows)
            _,context=self.fixture(windows);context.pop('enabled')
            result=capture.capture(exported['targets'],**context)
            self.assertEqual(len(result.direct),8);self.assertEqual(len(result.shared),2)
            self.assertFalse(exported['cleanup_authorized']);self.assertFalse(exported['compile_verified'])
            self.assertEqual(exported['retained_shared_target'],'egp-world')
            self.assertFalse(any(r.shared for r in result.direct));self.assertTrue(all(r.shared for r in result.shared))

    def test_early_collect_closes_without_batch_access(self):
        self.run_case("local x=create(context,primary,shared);assert(not pcall(x.collect));assert(calls==0);assert(not pcall(x.on_config,primary))")

    def test_repeated_configured_handle_refuses(self):
        self.run_case("local x=create(context,primary,shared);x.on_config(primary);assert(not pcall(x.on_config,primary));assert(calls==1);assert(not pcall(x.collect))")

    def test_stale_handle_refuses_before_batch_read(self):
        self.run_case("local x=create(context,primary,shared);local other=make(1);assert(not pcall(x.on_config,other));assert(calls==0)")

    def test_disabled_default_and_abi_refuse(self):
        for key,value in (('enabled',False),('arch','arm64'),('mode','unknown'),('configuration_id','bad')):
            self.run_case("assert(not pcall(create,context,primary,shared));assert(calls==0)",lambda f,c:c.update({key:value}))

    def test_dependency_handle_mismatch_refuses(self):
        self.run_case("function primary:dep()return make(2)end;local x=create(context,primary,shared);assert(not pcall(x.on_config,primary));assert(calls==0)")

    def test_unaligned_sparse_and_missing_batches_refuse(self):
        for edit in ('unaligned','sparse','missing','kind'):
            def change(f,c):
                b=f[0]['sourcebatches']['c++.build']
                if edit=='unaligned':b['objectfiles'].pop()
                elif edit=='sparse':b['sourcefiles']={1:b['sourcefiles'][0],3:b['sourcefiles'][2]}
                elif edit=='missing':f[0]['sourcebatches']={}
                else:b['sourcekind']='cc'
            self.run_case("local x=create(context,primary,shared);assert(not pcall(x.on_config,primary));assert(not pcall(x.collect))",change)

    def test_shared_object_collision_refuses(self):
        def change(f,c):f[1]['sourcebatches']['c++.build']['objectfiles'][0]=f[0]['sourcebatches']['c++.build']['objectfiles'][0]
        self.run_case("local x=create(context,primary,shared);x.on_config(primary);assert(not pcall(x.on_config,shared));assert(not pcall(x.collect))",change)

    def test_foreign_source_and_outside_object_refuse(self):
        for field,value in (('sourcefiles','unknown.cpp'),('objectfiles','/outside/a.o')):
            self.run_case("local x=create(context,primary,shared);assert(not pcall(x.on_config,primary))",lambda f,c:f[0]['sourcebatches']['c++.build'][field].__setitem__(0,value))

    def test_incomplete_source_closure_refuses(self):
        def change(f,c):
            b=f[0]['sourcebatches']['c++.build'];b['sourcefiles'].pop();b['objectfiles'].pop()
        self.run_case("local x=create(context,primary,shared);assert(not pcall(x.on_config,primary))",change)

    def test_archive_not_disposable_object(self):
        def change(f,c):f[1]['targetfile']=f[0]['sourcebatches']['c++.build']['objectfiles'][0]
        self.run_case("local x=create(context,primary,shared);x.on_config(primary);assert(not pcall(x.on_config,shared))",change)

    def test_collected_snapshot_is_not_live_batch_alias(self):
        self.run_case("local x=create(context,primary,shared);x.on_config(primary);x.on_config(shared);local r=x.collect();local old=r.targets[1].sourcebatches['c++.build'].objectfiles[1];fixture[1].sourcebatches['c++.build'].objectfiles[1]='CHANGED';assert(r.targets[1].sourcebatches['c++.build'].objectfiles[1]==old);assert(not pcall(x.collect))")

    def test_caught_nested_collect_from_capture_callbacks_poison_outer(self):
        for owner in ('primary','shared'):
            for method in ('sourcebatches','targetfile'):
                with self.subTest(owner=owner,method=method):
                    self.run_case("local x=create(context,primary,shared);local h="+owner+";local original=h."+method+";local nested=false;h."+method+"=function(self) nested=not pcall(x.collect);return original(self)end;assert(not pcall(x.on_config,h));assert(nested);assert(not pcall(x.on_config,primary));assert(not pcall(x.on_config,shared));assert(not pcall(x.collect))")

    def test_caught_nested_config_from_capture_callbacks_poison_outer(self):
        for owner in ('primary','shared'):
            for method in ('sourcebatches','targetfile'):
                with self.subTest(owner=owner,method=method):
                    self.run_case("local x=create(context,primary,shared);local h="+owner+";local original=h."+method+";local nested=false;h."+method+"=function(self) nested=not pcall(x.on_config,primary);return original(self)end;assert(not pcall(x.on_config,h));assert(nested);assert(not pcall(x.collect));assert(not pcall(x.on_config,shared))")

    def test_caught_reentry_during_collect_never_returns_snapshot(self):
        for nested in ('x.collect','function()x.on_config(primary)end'):
            with self.subTest(nested=nested):
                self.run_case("local x=create(context,primary,shared);x.on_config(primary);x.on_config(shared);local original=pairs;local caught=false;local once=false;pairs=function(t)if not once then once=true;caught=not pcall("+nested+")end;return original(t)end;local ok,result=pcall(x.collect);pairs=original;assert(caught and not ok);assert(type(result)~='table');assert(not pcall(x.collect));assert(not pcall(x.on_config,primary))")

    def test_fresh_attempt_succeeds_after_separate_poisoned_attempt(self):
        self.run_case("local x=create(context,primary,shared);local original=primary.sourcebatches;function primary:sourcebatches()pcall(x.collect);return original(self)end;assert(not pcall(x.on_config,primary));primary.sourcebatches=original;local fresh=create(context,primary,shared);fresh.on_config(primary);fresh.on_config(shared);local r=fresh.collect();assert(#r.targets==2 and not r.cleanup_authorized and not r.compile_verified);assert(not pcall(x.collect));assert(not pcall(fresh.collect))")

    def test_no_graph_enrollment_or_io_and_late_read_order(self):
        source=HELPER.read_text(encoding='utf-8-sig')
        self.assertNotIn('target(',source);self.assertNotIn('io.',source);self.assertNotIn('os.',source)
        self.assertNotIn('on_load(',source)
        self.assertLess(source.index('local function on_config'),source.index('target:sourcebatches()'))
        root=(ROOT/'xmake.lua').read_text()
        self.assertNotIn('authoring_storage_batches',root)


if __name__=='__main__':unittest.main()
