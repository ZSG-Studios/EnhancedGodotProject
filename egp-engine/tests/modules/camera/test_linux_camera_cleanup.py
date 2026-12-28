#!/usr/bin/env python3
"""Device-free Linux fault regression using complete, unchanged production .cpps.

Run on the configured Linux build host (see EGP_VALIDATION_WSL_DISTRO below). Engine headers are replaced
only in the isolated harness by narrow interface stubs; all camera lifecycle
implementation is included verbatim. Linker --wrap intercepts every camera
syscall, so no /dev scan, device open/ioctl/mmap, or real camera thread occurs.
The parent owns integration/registration and the native engine build.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

SUPPORT = r'''
#pragma once
#include <algorithm>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>
#include <linux/videodev2.h>
extern int arrays_live, threads_live, decoders_live;
struct String {
 std::string value;
 String() = default; String(const char *s):value(s) {}
 String(const std::string &s):value(s) {}
 struct Ascii { const std::string &s; const char *get_data() const { return s.c_str(); } };
 Ascii ascii() const { return {value}; }
 bool operator==(const String &s) const { return value==s.value; }
 bool operator==(const char *s) const { return value==s; }
 String operator+(const String &s) const { return String(value+s.value); }
};
template<class... A> String vformat(const char *s, A...) { return String(s); }
inline void print_error(const String &) {} inline void print_verbose(const String &) {}
#define ERR_FAIL_MSG(message) do { return; } while(false)
#define ERR_FAIL_V_MSG(value,message) do { return value; } while(false)
#define ERR_FAIL_COND_MSG(condition,message) do { if(condition) return; } while(false)
#define ERR_FAIL_COND_V_MSG(condition,value,message) do { if(condition) return value; } while(false)
#define ERR_FAIL_INDEX_V_MSG(index,size,value,message) do { if((index)<0 || (index)>=(int)(size)) return value; } while(false)
#define SNAME(s) s
#define memnew(t) new t
#define memdelete(p) delete p
struct Dictionary {
 struct Value { template<class T> Value &operator=(const T &) { return *this; } operator String() const { return String(""); } };
 Value operator[](const char *) const { return {}; }
 Dictionary duplicate() const { return {}; }
};
struct Array { void push_back(const Dictionary &) {} };
struct RID {};
struct SafeFlag { bool value=false; bool is_set() const { return value; } void set() {value=true;} void clear(){value=false;} };
struct Thread { bool started=false; Thread(){++threads_live;} ~Thread(){--threads_live;} int start(void(*)(void*),void*){started=true;return 0;} bool is_started()const{return started;} void wait_to_finish(){} };
struct Mutex { int depth=0; }; struct MutexLock { Mutex &m; explicit MutexLock(Mutex&p):m(p){++m.depth;} ~MutexLock(){--m.depth;} };
extern int locked_mutations, unlocked_mutations;
template<class T> struct Ref { T *ptr=nullptr; Ref()=default; Ref(T*p):ptr(p){} bool is_null()const{return !ptr;} T *operator->()const{return ptr;} };
class CameraFeedLinux;
struct CameraServer {
 static constexpr int FEED_IMAGES=2;
 static constexpr const char *feeds_updated_signal_name="feeds_updated";
 std::vector<Ref<CameraFeedLinux>> feeds;
 Mutex feeds_mutex;
 void note_mutation(){ if(feeds_mutex.depth>0) ++locked_mutations; else ++unlocked_mutations; }
 bool monitoring_feeds=false;
 virtual void set_monitoring_feeds(bool b){monitoring_feeds=b;}
 void remove_feed(Ref<CameraFeedLinux>){note_mutation();} void add_feed(Ref<CameraFeedLinux>){note_mutation();}
 template<class... A> void call_deferred(A...){}
};
struct CameraFeed {
 struct FeedFormat { int width=0,height=0; String format; int frame_numerator=0,frame_denominator=0; uint32_t pixel_format=V4L2_PIX_FMT_RGB24; };
 bool active=false; int selected_format=-1; std::vector<FeedFormat> formats;
 Dictionary parameters; String name; RID texture[CameraServer::FEED_IMAGES]; int base_width=0,base_height=0;
 virtual ~CameraFeed()=default; bool is_active()const{return active;}
 void emit_signal(const char*){}
};
struct StreamingBuffer { void *start=nullptr; size_t length=0; };
struct BufferDecoder { explicit BufferDecoder(CameraFeed*){++decoders_live;} virtual ~BufferDecoder(){--decoders_live;} void decode(StreamingBuffer){} };
struct JpegBufferDecoder:BufferDecoder {using BufferDecoder::BufferDecoder;};
struct SeparateYuyvBufferDecoder:BufferDecoder {using BufferDecoder::BufferDecoder;};
struct YuyvToGrayscaleBufferDecoder:BufferDecoder {using BufferDecoder::BufferDecoder;};
struct YuyvToRgbBufferDecoder:BufferDecoder {using BufferDecoder::BufferDecoder;};
struct CopyBufferDecoder:BufferDecoder {CopyBufferDecoder(CameraFeed*p,bool):BufferDecoder(p){}};
class CameraFeedLinux:public CameraFeed {
public:
 SafeFlag exit_flag; Thread *thread=nullptr; String device_name; int file_descriptor=-1;
 StreamingBuffer *buffers=nullptr; unsigned int buffer_count=0; BufferDecoder *buffer_decoder=nullptr;
 static void update_buffer_thread_func(void*); void _update_buffer(); void _query_device(const String&);
 void _add_format(v4l2_fmtdesc,v4l2_frmsize_discrete,int,int); bool _request_buffers(); bool _start_capturing();
 void _read_frame(); void _stop_capturing(); void _unmap_buffers(unsigned int); BufferDecoder *_create_buffer_decoder(); void _start_thread();
 String get_device_name()const; bool activate_feed(); void deactivate_feed(); Array get_formats()const;
 FeedFormat get_format()const; bool set_format(int,const Dictionary&);
 CameraFeedLinux(const String&); ~CameraFeedLinux();
};
class CameraLinux:public CameraServer {
public:
 SafeFlag exit_flag; Thread camera_thread;
 static void camera_thread_func(void*); void _update_devices(); bool _has_device(const String&);
 void _add_device(const String&); int _open_device(const String&); bool _is_active(const String&);
 bool _is_video_capture_device(int); bool _can_query_format(int,int); void set_monitoring_feeds(bool); ~CameraLinux();
};
struct RenderingServer {static RenderingServer *get_singleton(){static RenderingServer r;return &r;} RID texture_2d_placeholder_create(){return {};} void texture_replace(RID,RID){} };
'''
HARNESS = r'''
#include "support.h"
#include <dirent.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
int arrays_live=0,threads_live=0,decoders_live=0;
int locked_mutations=0,unlocked_mutations=0;
extern "C" void __real_free(void*);
void *operator new[](size_t n) {++arrays_live;return std::malloc(n);}
void operator delete[](void*p) noexcept {if(p){--arrays_live;__real_free(p);}}
void operator delete[](void*p,size_t) noexcept {operator delete[](p);}
static std::set<int> fds;
static std::map<void*,size_t> mappings;
static std::set<void*> scan_allocations;
static std::string fault;
static int invalid_free=0,invalid_unmap=0,invalid_close=0,invalid_ioctl=0,next_fd=100;
static CameraLinux *monitor=nullptr;
extern "C" int __wrap_open(const char*,int,...) {if(fault=="open"){errno=EIO;return -1;}int fd=next_fd++;fds.insert(fd);return fd;}
extern "C" int __wrap_close(int fd) {if(!fds.erase(fd)){++invalid_close;errno=EBADF;return -1;}return 0;}
extern "C" int __wrap_ioctl(int fd,unsigned long request,...) {
 if(!fds.count(fd)){++invalid_ioctl;errno=EBADF;return -1;}
 va_list args;va_start(args,request);void *arg=va_arg(args,void*);va_end(args);
 if(request==VIDIOC_QUERYCAP){if(fault=="querycap"){errno=EIO;return -1;}std::memset(arg,0,sizeof(v4l2_capability));return 0;}
 if(request==VIDIOC_ENUM_FMT){errno=EINVAL;return -1;}
 if(request==VIDIOC_REQBUFS){if(fault=="request"){errno=EIO;return -1;}auto*r=(v4l2_requestbuffers*)arg;r->count=fault=="short"?1:3;return 0;}
 if(request==VIDIOC_QUERYBUF){auto*b=(v4l2_buffer*)arg;if(fault=="query"+std::to_string(b->index)){errno=EIO;return -1;}b->length=4096;b->m.offset=b->index*4096;return 0;}
 if(request==VIDIOC_QBUF){auto*b=(v4l2_buffer*)arg;if(fault=="queue"+std::to_string(b->index)){errno=EIO;return -1;}return 0;}
 if(request==VIDIOC_STREAMON){if(fault=="stream"){errno=EIO;return -1;}return 0;}
 if(request==VIDIOC_STREAMOFF)return 0;
 std::fprintf(stderr,"Unexpected ioctl %lu\n",request);std::abort();
}
extern "C" void *__wrap_mmap(void*,size_t n,int,int,int fd,off_t offset){
 if(!fds.count(fd)){errno=EBADF;return MAP_FAILED;}
 if(fault=="map"+std::to_string(offset/4096)){errno=ENOMEM;return MAP_FAILED;}
 void*p=std::malloc(n);mappings[p]=n;return p;
}
extern "C" int __wrap_munmap(void*p,size_t n){auto i=mappings.find(p);if(i==mappings.end()||i->second!=n){++invalid_unmap;return -1;}mappings.erase(i);__real_free(p);return 0;}
extern "C" void __wrap_free(void*p){if(!p)return;if(!scan_allocations.erase(p)){++invalid_free;return;}__real_free(p);}
extern "C" int __wrap_scandir(const char*,dirent***out,int(*)(const dirent*),int(*)(const dirent**,const dirent**)){
 if(fault=="scan"){errno=ENOMEM;return -1;} // Deliberately leave output pointer untouched.
 int n=fault=="scan-empty"?0:2;auto **v=(dirent**)std::malloc(sizeof(dirent*)*(n?n:1));scan_allocations.insert(v);
 for(int i=0;i<n;++i){v[i]=(dirent*)std::calloc(1,sizeof(dirent));std::strcpy(v[i]->d_name,"not-a-camera");scan_allocations.insert(v[i]);}*out=v;return n;
}
extern "C" int __wrap_usleep(useconds_t){if(monitor)monitor->exit_flag.set();return 0;}
#include "camera_linux.cpp"
#include "camera_feed_linux.cpp"
static bool clean(){return fds.empty()&&mappings.empty()&&arrays_live==0&&decoders_live==0&&invalid_free==0&&invalid_unmap==0&&invalid_ioctl==0;}
int main(int argc,char**argv){
 if(argc!=2)return 2;std::string which=argv[1];bool ok=true;
 if(which.rfind("scan",0)==0){CameraLinux camera;monitor=&camera;fault=which=="scan-failure"?"scan":which;camera._update_devices();monitor=nullptr;ok=scan_allocations.empty()&&invalid_free==0;}
 else if(which=="locked-removal"){
  // A feed whose device has gone is removed by the worker; the removal must happen
  // while the server's shared feed mutex is held, and the mutex must be released after.
  CameraLinux camera;CameraFeedLinux *gone=new CameraFeedLinux("synthetic-gone-camera");camera.feeds.push_back(Ref<CameraFeedLinux>(gone));
  monitor=&camera;fault="scan-empty";camera._update_devices();monitor=nullptr;fault="";
  ok=locked_mutations==1&&unlocked_mutations==0&&camera.feeds_mutex.depth==0&&scan_allocations.empty()&&invalid_free==0;delete gone;
 }
 else if(which=="querycap"){
  fault="querycap";for(int i=0;i<32;++i){CameraFeedLinux feed("synthetic-camera");}ok=clean();
 }else{
  CameraFeedLinux feed("synthetic-camera");feed.formats.push_back({});feed.selected_format=0;
  if(which=="success"){
   bool activated=feed.activate_feed();ok=activated;feed.active=activated;if(activated){feed.deactivate_feed();feed.active=false;}ok=ok&&clean();
  }else{
   fault=which;for(int i=0;i<16;++i){bool activated=feed.activate_feed();ok=ok&&!activated&&clean()&&feed.file_descriptor==-1&&feed.buffers==nullptr&&feed.buffer_count==0;}
   // A healthy retry after all injected failures must still activate and drain.
   fault="";bool activated=feed.activate_feed();ok=ok&&activated;feed.active=activated;if(activated){feed.deactivate_feed();feed.active=false;}ok=ok&&clean();
  }
 }
 ok=ok&&clean()&&threads_live==0;
 std::printf("{\"case\":\"%s\",\"pass\":%s,\"fds\":%zu,\"maps\":%zu,\"arrays\":%d,\"threads\":%d,\"invalid_free\":%d,\"invalid_unmap\":%d,\"invalid_ioctl\":%d}\n",which.c_str(),ok?"true":"false",fds.size(),mappings.size(),arrays_live,threads_live,invalid_free,invalid_unmap,invalid_ioctl);
 return ok?0:1;
}
'''
CASES = ('scan-failure', 'scan-empty', 'scan-success', 'locked-removal', 'querycap', 'open',
         'request', 'short', 'query0', 'query1', 'map0', 'map1',
         'queue0', 'queue1', 'stream', 'success')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera-source', type=Path, required=True,
                        help='Directory containing the two exact production .cpp inputs')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cxx', default='g++')
    args = parser.parse_args()
    # EGP_VALIDATION_WSL_DISTRO names the WSL distribution this must run in. The default is
    # the maintainers' build host; set it to an empty value to run on native Linux.
    distro = os.environ.get('EGP_VALIDATION_WSL_DISTRO', 'DevBuild-Fedora-45')
    if os.name != 'posix' or (distro and os.environ.get('WSL_DISTRO_NAME') != distro):
        parser.error('Run on Linux in the configured build-host distribution '
                     '(EGP_VALIDATION_WSL_DISTRO; empty admits native Linux)')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    inputs = {}
    for name in ('camera_linux.cpp', 'camera_feed_linux.cpp'):
        data = (args.camera_source / name).read_bytes()
        inputs[name] = hashlib.sha256(data).hexdigest()
        (out / name).write_bytes(data)
    (out / 'support.h').write_text(SUPPORT)
    for name in ('camera_linux.h', 'camera_feed_linux.h'):
        (out / name).write_text('#include "support.h"\n')
    include = out / 'servers/rendering'
    include.mkdir(parents=True)
    (include / 'rendering_server.h').write_text('#include "support.h"\n')
    (out / 'harness.cpp').write_text('#include <cstdarg>\n' + HARNESS)
    executable = out / 'camera-cleanup'
    wraps = ('open', 'close', 'ioctl', 'mmap', 'munmap', 'scandir', 'free', 'usleep')
    command = [args.cxx, '-std=c++17', '-O0', '-g', '-ftrivial-auto-var-init=pattern',
               '-I', str(out), str(out / 'harness.cpp'),
               *['-Wl,--wrap=' + name for name in wraps], '-o', str(executable)]
    # The harness stubs the base server, so check its real source directly: every
    # accessor of the feed list must take the shared mutex the Linux worker holds.
    server_source = args.camera_source.resolve().parents[1] / 'servers/camera/camera_server.cpp'
    server_text = server_source.read_text()
    unlocked = []
    for method in ('get_free_id', 'get_feed_index', 'get_feed_by_id', 'add_feed', 'remove_feed',
                   'get_feed', 'get_feed_count', 'get_feeds'):
        start = server_text.index('CameraServer::' + method + '(')
        body = server_text[start:server_text.index('\n}\n', start)]
        if 'MutexLock lock(feeds_mutex);' not in body:
            unlocked.append(method)
    inputs['camera_server.cpp'] = hashlib.sha256(server_source.read_bytes()).hexdigest()
    receipt = {'schema': 1, 'inputs': inputs, 'compile': command, 'unlocked_feed_accessors': unlocked,
               'seam': 'full production cpp inclusion; interface-only engine stubs; real linker syscall wraps',
               'device_access': False, 'cases': []}
    with (out / 'compile.log').open('wb') as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        receipt['compiler_pid'] = process.pid
        receipt['compile_exit'] = process.wait()
    if receipt['compile_exit'] == 0:
        for case in CASES:
            process = subprocess.Popen([str(executable), case], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate(timeout=20)
            row = {'case': case, 'pid': process.pid, 'exit': process.returncode,
                   'stdout': stdout.decode(), 'stderr': stderr.decode()}
            receipt['cases'].append(row)
    receipt['state'] = ('PASS' if receipt['compile_exit'] == 0 and not unlocked and
                        all(row['exit'] == 0 for row in receipt['cases']) else 'FAIL')
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt))
    return 0 if receipt['state'] == 'PASS' else 1

if __name__ == '__main__':
    raise SystemExit(main())
