#!/usr/bin/env python3
"""Compile extracted, frozen Vulkan driver boundaries against deterministic fake Vulkan.

Run on the build host only. No GPU/engine startup. Example:
python3 vulkan_driver_regression.py --source rendering_device_driver_vulkan.cpp \
  --work-dir /owned/scratch --expect fixed --output result.json
The actual method bodies are extracted unchanged; mocks supply queue/device facts.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_compile


def method(source, signature):
    start = source.index(signature)
    opening = source.index('{', start)
    depth = 1
    pos = opening + 1
    while depth:
        depth += (source[pos] == '{') - (source[pos] == '}')
        pos += 1
    return source[start:pos]


PRELUDE = r'''
#include <cstdint>
#include <cstdlib>
#include <climits>
#include <cstring>
#include <string>
#include <vector>
#include <iostream>
using String=std::string;
String itos(int n) { return std::to_string(n); }
#define WARN_PRINT(x) do {} while(0)
void print_verbose(const String&) {}
#define DEV_ASSERT(x) do { if(!(x)) std::abort(); } while(0)
using VkQueueFlags=uint32_t;
constexpr uint32_t VK_QUEUE_GRAPHICS_BIT=1, VK_QUEUE_COMPUTE_BIT=2, VK_QUEUE_TRANSFER_BIT=4;
constexpr uint32_t VK_QUEUE_FLAG_BITS_MAX_ENUM=0x7fffffff;
constexpr int VK_SUCCESS=0, VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO=17;
constexpr int VK_OBJECT_TYPE_PIPELINE_CACHE=16, VK_UUID_SIZE=16, VK_PIPELINE_CACHE_HEADER_VERSION_ONE=1;
constexpr uintptr_t VK_NULL_HANDLE=0;
using VkResult=int;
using VkPipelineCache=uintptr_t;
struct VkExtent3D {uint32_t width=1,height=1,depth=1;};
struct Property {VkQueueFlags queueFlags=0; VkExtent3D minImageTransferGranularity;};
struct Slot {bool is_empty()const{return false;}};
template<class T> class Vector: public std::vector<T> {
public: bool is_empty()const{return this->empty();}
const T* ptr()const{return this->data();} T* ptrw(){return this->data();}
};
template<class T> struct BitField {
uint32_t value=0; BitField(uint32_t n=0):value(n){}
explicit operator uint32_t()const{return value;}
BitField get_shared(uint32_t n)const{return value & n;}
bool operator==(BitField n)const{return value==n.value;}
};
struct RDD { enum CommandQueueFamilyBits {COMMAND_QUEUE_FAMILY_GRAPHICS_BIT=1,COMMAND_QUEUE_FAMILY_COMPUTE_BIT=2,COMMAND_QUEUE_FAMILY_TRANSFER_BIT=4};
struct CommandQueueFamilyID {uint32_t id;CommandQueueFamilyID(uint32_t n=0):id(n){} explicit operator bool()const{return id!=0;}};};
struct RenderingContextDriver {using SurfaceID=uintptr_t;};
struct FakeContext {std::vector<bool> present;bool queue_family_supports_present(int,uint32_t i,uintptr_t){return present.at(i);}};
struct VkPipelineCacheCreateInfo {int sType;size_t initialDataSize;const void* pInitialData;};
struct VKC {static void* get_allocation_callbacks(int){return nullptr;}};
int create_result=0, create_calls=0, destroy_calls=0;
VkResult vkCreatePipelineCache(int,const VkPipelineCacheCreateInfo*,void*,VkPipelineCache* out){++create_calls;if(create_result==0)*out=123;return create_result;}
void vkDestroyPipelineCache(int,VkPipelineCache,void*){++destroy_calls;}
uint32_t hash_murmur3_buffer(const uint8_t*,uint32_t){return 0;}
struct RenderingDeviceDriverVulkan:RDD {
Vector<Property> queue_family_properties;Vector<Slot> queue_families;
FakeContext* context_driver=nullptr;int physical_device=1,vk_device=2;
struct PipelineCacheHeader {uint32_t magic=869,data_hash=0,data_size=0,vendor_id=0,device_id=0,driver_version=0;uint8_t uuid[16]={};uint32_t driver_abi=0;};
struct {size_t current_size=0;Vector<uint8_t> buffer;VkPipelineCache vk_cache=0;} pipelines_cache;
static int caching_instance_count;
CommandQueueFamilyID command_queue_family_get(BitField<CommandQueueFamilyBits>,uintptr_t p_surface=0);
bool pipeline_cache_create(const Vector<uint8_t>&);
void pipeline_cache_free();
};
int RenderingDeviceDriverVulkan::caching_instance_count=0;
'''
TESTS = r'''
int failures=0;
void check(const char* name,bool ok){std::cout<<(ok?"PASS ":"FAIL ")<<name<<"\n";if(!ok)++failures;}
void queues(const char* name,std::vector<uint32_t> flags,std::vector<bool> present,uintptr_t surface){
RenderingDeviceDriverVulkan d;FakeContext ctx;ctx.present=present;d.context_driver=&ctx;
for(auto f:flags){Property p;p.queueFlags=f;d.queue_family_properties.push_back(p);d.queue_families.push_back(Slot{});}
auto main=d.command_queue_family_get(3,surface);auto transfer=d.command_queue_family_get(4);
if(!transfer)transfer=main;
check(name,main.id!=0 && transfer.id==main.id);
}
int main(){
queues("dedicated-transfer-ownership",{7,4},{true,true},1);
queues("present-constrained-main",{3,7,4},{false,true,true},1);
queues("single-family-control",{7},{true},1);
queues("implicit-transfer-control",{3},{true},1);
Vector<uint8_t> empty;
RenderingDeviceDriverVulkan d;create_result=-1;
bool failed=d.pipeline_cache_create(empty);
check("failed-create-rolls-back",!failed && RenderingDeviceDriverVulkan::caching_instance_count==0);
create_result=0;bool retried=d.pipeline_cache_create(empty);
check("retry-after-failure",retried && RenderingDeviceDriverVulkan::caching_instance_count==1);
if(retried)d.pipeline_cache_free();
RenderingDeviceDriverVulkan::caching_instance_count=0;
RenderingDeviceDriverVulkan a,b;int before=create_calls;
bool admitted=a.pipeline_cache_create(empty);bool blocked=b.pipeline_cache_create(empty);
check("single-instance-control",admitted && !blocked && create_calls==before+1 && RenderingDeviceDriverVulkan::caching_instance_count==1);
if(admitted)a.pipeline_cache_free();
check("successful-free-control",RenderingDeviceDriverVulkan::caching_instance_count==0 && destroy_calls>=1);
return failures?1:0;
}
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--work-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--expect',choices=['predecessor','fixed'],required=True)
    p.add_argument('--compiler',required=True,help='C++17 compiler; no default')
    p.add_argument('--compiler-style',choices=['auto','gcc','msvc'],default='auto')
    args=p.parse_args()
    # Parent's existing broker supplies remote host/custody enforcement.
    data=args.source.read_bytes();source=data.decode()
    bodies='\n'.join(method(source,s)for s in [
      'RDD::CommandQueueFamilyID RenderingDeviceDriverVulkan::command_queue_family_get(',
      'bool RenderingDeviceDriverVulkan::pipeline_cache_create(',
      'void RenderingDeviceDriverVulkan::pipeline_cache_free('])
    args.work_dir.mkdir(parents=True,exist_ok=True)
    cpp=args.work_dir/'vulkan_driver_extracted.cpp';exe=native_compile.executable(args.work_dir/'vulkan_driver_extracted')
    cpp.write_text(PRELUDE+bodies+TESTS)
    command,compile_result=native_compile.compile_cxx17(args.compiler,cpp,exe,optimise=True,warnings=True,style=args.compiler_style)
    run=subprocess.run([str(exe)],text=True,capture_output=True)if compile_result.returncode==0 else None
    failed=[s.removeprefix('FAIL ')for s in run.stdout.splitlines()if s.startswith('FAIL ')]if run else []
    expected=['dedicated-transfer-ownership','present-constrained-main','failed-create-rolls-back','retry-after-failure']if args.expect=='predecessor' else []
    ok=compile_result.returncode==0 and run is not None and failed==expected and (run.returncode==1 if expected else run.returncode==0)
    result={'source_sha256':hashlib.sha256(data).hexdigest(),'expected':args.expect,'compile_command':command,'compile_exit':compile_result.returncode,'compile_stdout':compile_result.stdout,'compile_stderr':compile_result.stderr,'runtime_exit':run.returncode if run else None,'stdout':run.stdout if run else None,'stderr':run.stderr if run else None,'failed_cases':failed,'expected_failed_cases':expected,'passed':ok,'boundary':'Unchanged extracted driver method bodies with fake Vulkan; not full native engine/GPU qualification.'}
    args.output.write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2))
    return 0 if ok else 1

if __name__=='__main__':raise SystemExit(main())
