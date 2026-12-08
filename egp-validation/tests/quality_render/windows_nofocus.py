#!/usr/bin/env python3
"""Compile extracted Windows NoFocus boundaries with instrumented Win32 stubs.

Run only on the assigned dev-server. This checks actual C++ source control flow;
it does not qualify native Windows focus/maximization or GPU behavior.
Example: windows_nofocus.py --source display_server_windows.cpp --output WORK
Use --expect fail for the frozen predecessor; a failure then proves sensitivity.
Parent quality_render runner owns registration and both-variant invocation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def between(text, start, end):
    assert text.count(start) == 1, start
    return text.split(start, 1)[1].split(end, 1)[0]


def harness(text):
    create = between(text, 'DisplayServerEnums::WindowID DisplayServerWindows::create_sub_window(', '\n\tbool no_redirection_bitmap')
    create = create.split('_THREAD_SAFE_METHOD_', 1)[1]
    ctor = between(text, 'DisplayServerWindows::DisplayServerWindows(', '\n\tKeyMappingWindows::initialize();')
    ctor = ctor.split('{', 1)[1]
    flags = between(text, 'void DisplayServerWindows::window_set_flag(', '\nbool DisplayServerWindows::window_get_flag(')
    flag = between(flags, '\t\tcase DisplayServerEnums::WINDOW_FLAG_NO_FOCUS: {', '\n\t\t} break;')
    show = 'void DisplayServerWindows::show_window(' + between(text, 'void DisplayServerWindows::show_window(', '\nvoid DisplayServerWindows::delete_sub_window(')
    return r'''
#include <iostream>
#include <string>
#include <cstdint>
#define TOOLS_ENABLED
#define ERR_FAIL_COND(x) do { if(x) throw "unexpected invalid window"; } while(0)
namespace DisplayServerEnums {
using WindowID = int;
constexpr int MAIN_WINDOW_ID=0, CONTEXT_EDITOR=1, WINDOW_FLAG_NO_FOCUS_BIT=16;
}
constexpr int SW_SHOWMAXIMIZED=3, SW_SHOWMINIMIZED=2, SW_SHOWNA=8,
 SW_SHOW=5, SW_SHOWMINNOACTIVE=7, HWND_TOPMOST=-1,
 SWP_FRAMECHANGED=32, SWP_NOMOVE=2, SWP_NOSIZE=1, SWP_NOACTIVATE=16;
static int foreground=0,focus=0,last_show=-1,pos_activation=0,failures=0,checks=0;
struct OS {
 std::string env="0";
 static OS *get_singleton() { static OS os; return &os; }
 std::string get_environment(const char *) { return env; }
};
static bool editor_no_focus=false;
struct WindowData { bool initialized=false,maximized=false,minimized=false,
 no_focus=false,is_popup=false,top=false; int hWnd=42; };
struct Windows {
 WindowData wd;
 bool has(int) { return true; }
 WindowData &operator[](int) { return wd; }
};
void ShowWindow(int, int cmd) { last_show=cmd; }
void SetForegroundWindow(int) { ++foreground; }
void SetFocus(int) { ++focus; }
void SetWindowPos(int,int,int,int,int,int,int flags) { pos_activation += !(flags & SWP_NOACTIVATE); }
struct DisplayServerWindows {
 Windows windows;
 void popup_open(int) {}
 void _update_window_style(int) {}
 bool _is_always_on_top_recursive(int) { return windows.wd.top; }
 void show_window(int);
 void init_latch(int p_context, uint32_t p_flags) { editor_no_focus=false; (void)p_context; (void)p_flags;
''' + ctor + r'''
 }
 uint32_t child_flags(uint32_t p_flags) {
''' + create + r'''
 return p_flags;
 }
 void set_no_focus(bool p_enabled, int p_window=0) { WindowData &wd=windows.wd;
''' + flag + r'''
 }
};
''' + show + r'''
void check(bool ok,const std::string &name) {
 ++checks; if(!ok) { ++failures; std::cerr<<"FAIL "<<name<<"\n"; }
}
int main() {
 DisplayServerWindows ds;
 for(int editor=0;editor<2;editor++) for(int flag=0;flag<2;flag++) for(int env=0;env<2;env++) {
  OS::get_singleton()->env=env?"1":"0";
  ds.init_latch(editor?DisplayServerEnums::CONTEXT_EDITOR:0,flag?16:0);
  bool latched=editor && flag && env;
  check(editor_no_focus==latched,"RENDER-PLATFORM-001 latch exact opt-in");
  check(bool(ds.child_flags(0)&16)==latched,"RENDER-PLATFORM-001 child inheritance");
  check(bool(ds.child_flags(16)&16),"explicit child NoFocus control");
  ds.set_no_focus(false);
  check(ds.windows.wd.no_focus==latched,"RENDER-PLATFORM-001 reset protection");
  ds.set_no_focus(true); check(ds.windows.wd.no_focus,"explicit flag control");
 }
 for(int nf=0;nf<2;nf++) for(int max=0;max<2;max++) for(int min=0;min<2;min++)
 for(int popup=0;popup<2;popup++) for(int top=0;top<2;top++) {
  ds.windows.wd={false,bool(max),bool(min),bool(nf),bool(popup),bool(top),42};
  foreground=focus=pos_activation=0; last_show=-1; ds.show_window(1);
  const std::string label="RENDER-PLATFORM-002 nf="+std::to_string(nf)+" max="+std::to_string(max)+" min="+std::to_string(min);
  if(nf) {
   check(foreground==0 && focus==0 && pos_activation==0,label+" no activation");
   check(last_show==(min?SW_SHOWMINNOACTIVE:SW_SHOWNA),label+" show command");
  } else if(max) {
   check(last_show==SW_SHOWMAXIMIZED && foreground==1 && focus==1,"normal maximize control");
  } else if(min) {
   check(last_show==SW_SHOWMINIMIZED,"normal minimize control");
  } else if(popup) {
   check(last_show==SW_SHOWNA && foreground==0 && focus==1,"normal popup control");
  } else {
   check(last_show==SW_SHOW && foreground==1 && focus==1,"normal window control");
  }
  check(ds.windows.wd.initialized,"initialized control");
  check(ds.windows.wd.maximized==bool(max),"maximized state retained in source control");
 }
 std::cout<<"checks="<<checks<<" failures="<<failures<<"\n";
 return failures?1:0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--compiler', default='c++')
    parser.add_argument('--expect', choices=['pass','fail'], default='pass')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    body = args.source.read_bytes()
    code = harness(body.decode().replace('\r\n','\n'))
    cpp = args.output/'windows_nofocus.cpp'
    cpp.write_text(code)
    exe = args.output/'windows_nofocus'
    command = [args.compiler, '-std=c++17', '-Wall', '-Wextra', '-Werror', str(cpp), '-o', str(exe)]
    build = subprocess.run(command, capture_output=True, text=True)
    (args.output/'compile.stdout').write_text(build.stdout)
    (args.output/'compile.stderr').write_text(build.stderr)
    if build.returncode:
        raise RuntimeError('compiler failed: '+build.stderr)
    run = subprocess.run([str(exe.resolve())], capture_output=True, text=True)
    (args.output/'run.stdout').write_text(run.stdout)
    (args.output/'run.stderr').write_text(run.stderr)
    expected = run.returncode == (0 if args.expect=='pass' else 1)
    result = dict(source_sha256=hashlib.sha256(body).hexdigest(), harness_sha256=hashlib.sha256(code.encode()).hexdigest(),
                  command=command, compile_exit=build.returncode, run_exit=run.returncode, expected=args.expect,
                  expectation_met=expected, stdout=run.stdout, stderr=run.stderr,
                  scope='extracted C++ control flow with mocked Win32; native Windows focus/GPU unverified')
    (args.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return 0 if expected else 1

if __name__=='__main__':
    raise SystemExit(main())
