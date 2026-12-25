#!/usr/bin/env python3
"""Server-only native boundary check; extracts the actual complete two methods.
Stubs replace event transport/render/layout only. This is not an engine product test.
"""
import argparse, hashlib, json, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import native_compile

STUBS = r'''
#include <cmath>
#include <iostream>
#include <string>
#include <memory>
#define ERR_FAIL_COND(c) if(c) return
#define SNAME(s) s
typedef float real_t; // The engine's default (single precision) build; the extracted methods cast to it.
struct Vector2 {
 double x=0,y=0; Vector2()=default; Vector2(double a,double b):x(a),y(b){}
 Vector2 operator-()const{return {-x,-y};}
 Vector2 operator+(Vector2 b)const{return{x+b.x,y+b.y};}
 Vector2& operator-=(Vector2 b){x-=b.x;y-=b.y;return *this;}
 bool operator==(Vector2 b)const{return x==b.x&&y==b.y;}
};
struct Math { static double abs(double x){return std::abs(x);} };
enum class MouseButton { WHEEL_UP,WHEEL_DOWN,WHEEL_LEFT,WHEEL_RIGHT,LEFT };
struct InputEvent {static constexpr int DEVICE_ID_EMULATION=-1;int device=0;virtual ~InputEvent()=default;int get_device()const{return device;}};
struct InputEventMouseButton:InputEvent {bool pressed=true;MouseButton button=MouseButton::WHEEL_DOWN;bool is_pressed()const{return pressed;}bool is_shift_pressed()const{return false;}MouseButton get_button_index()const{return button;}double get_factor()const{return 1;}};
struct InputEventScreenTouch:InputEvent {bool pressed=true,canceled=false;bool is_pressed()const{return pressed;}bool is_canceled()const{return canceled;}};
struct InputEventScreenDrag:InputEvent {Vector2 relative={0,-24};Vector2 get_relative()const{return relative;}};
struct InputEventPanGesture:InputEvent {Vector2 get_delta()const{return {};}};
template<class T>struct Ref {std::shared_ptr<T> p;Ref()=default;Ref(std::shared_ptr<T>q):p(q){}template<class U>Ref(const Ref<U>&o):p(std::dynamic_pointer_cast<T>(o.p)){}bool is_valid()const{return bool(p);}bool is_null()const{return !p;}T*operator->()const{return p.get();}};
struct ScrollBar {static constexpr double PAGE_DIVISOR=8;double value=200,page=100;double get_value()const{return value;}double get_page()const{return page;}bool is_visible()const{return true;}void scroll(double d){scroll_to(value+d);}void scroll_to(double d){value=std::fmax(0,std::fmin(900,d));}};
class ScrollContainer {
public:
 enum{SCROLL_MODE_DISABLED,SCROLL_MODE_SHOW_NEVER,SCROLL_MODE_AUTO};
 enum{NOTIFICATION_SCROLL_BEGIN,NOTIFICATION_SCROLL_END};
 ScrollBar h,v;ScrollBar*h_scroll=&h,*v_scroll=&v;
 int horizontal_scroll_mode=SCROLL_MODE_AUTO,vertical_scroll_mode=SCROLL_MODE_AUTO;
 bool scroll_horizontal_by_default=false,drag_touching=false,drag_touching_deaccel=false,beyond_deadzone=false;
 Vector2 drag_speed,drag_accum,last_drag_accum,drag_from;double time_since_motion=0;int deadzone=8,started=0,ended=0,accepted=0;
 void set_process_internal(bool){} void propagate_notification(int){} void accept_event(){accepted++;}
 void emit_signal(const char*s){if(std::string(s)=="scroll_started")started++;else if(std::string(s)=="scroll_ended")ended++;}
 void _cancel_drag();void gui_input(const Ref<InputEvent>&);
};
'''
DRIVER = r'''
int main(){int failures=0;
 for(int device:{0,-1}){
  ScrollContainer c;
  auto p=std::make_shared<InputEventScreenTouch>();p->device=device;c.gui_input(Ref<InputEventScreenTouch>(p));
  auto d=std::make_shared<InputEventScreenDrag>();d->device=device;c.gui_input(Ref<InputEventScreenDrag>(d));
  p->pressed=false;p->canceled=true;c.gui_input(Ref<InputEventScreenTouch>(p));
  bool pass=c.v.value==224&&c.h.value==200&&c.started==1&&c.ended==1&&!c.drag_touching;
  std::cout<<"device="<<device<<" scroll="<<c.v.value<<" started="<<c.started<<" ended="<<c.ended<<" pass="<<pass<<"\n";
  failures+=!pass;
 }
 {ScrollContainer c;auto w=std::make_shared<InputEventMouseButton>();w->device=-1;c.gui_input(Ref<InputEventMouseButton>(w));bool ignored=c.v.value==200;w->device=0;c.gui_input(Ref<InputEventMouseButton>(w));bool pass=ignored&&c.v.value>200&&c.started==0;std::cout<<"wheel-control pass="<<pass<<"\n";failures+=!pass;}
 return failures?1:0;
}
'''
def method(text, signature):
    start=text.index(signature)
    brace=text.index('{',start)
    depth=1; end=brace+1
    while depth:
        if text[end]=='{': depth+=1
        elif text[end]=='}': depth-=1
        end+=1
    return text[start:end]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=pathlib.Path,required=True)
    p.add_argument('--work',type=pathlib.Path,required=True)
    p.add_argument('--compiler',required=True,help='C++17 compiler; no default')
    p.add_argument('--compiler-style',choices=['auto','gcc','msvc'],default='auto')
    p.add_argument('--expect',choices=['pass','fail'],required=True)
    a=p.parse_args();data=a.source.read_bytes();text=data.decode()
    # Complete original methods are compiled unchanged; reject ambiguous anchors.
    signatures=['void ScrollContainer::gui_input(const Ref<InputEvent> &p_gui_input)', 'void ScrollContainer::_cancel_drag()']
    for sig in signatures: assert text.count(sig)==1,sig
    a.work.mkdir(parents=True,exist_ok=False)
    cpp=a.work/'boundary.cpp';exe=native_compile.executable(a.work/'boundary')
    cpp.write_text(STUBS+'\n'+'\n'.join(method(text,sig) for sig in signatures)+'\n'+DRIVER)
    compile_command,built=native_compile.compile_cxx17(a.compiler,cpp,exe,style=a.compiler_style)
    (a.work/'compile.stdout').write_text(built.stdout);(a.work/'compile.stderr').write_text(built.stderr)
    result={'source':str(a.source.resolve()),'source_sha256':hashlib.sha256(data).hexdigest(),'extracted_sha256':hashlib.sha256(cpp.read_bytes()).hexdigest(),'compile_command':compile_command,'compile_exit':built.returncode,'expect':a.expect}
    if built.returncode==0:
        run=subprocess.run([str(exe.resolve())],capture_output=True,text=True)
        (a.work/'run.stdout').write_text(run.stdout);(a.work/'run.stderr').write_text(run.stderr)
        expected_exit = 0 if a.expect == 'pass' else 1
        expected_observations = [
            'device=0 scroll=224 started=1 ended=1 pass=1',
            ('device=-1 scroll=224 started=1 ended=1 pass=1' if a.expect == 'pass'
             else 'device=-1 scroll=200 started=0 ended=0 pass=0'),
            'wheel-control pass=1',
        ]
        # Exit 1 alone could hide any failed control. Require precisely the
        # intended emulation failure and working native-touch/wheel controls.
        observations_match = run.stdout.splitlines() == expected_observations
        run_exit_match = run.returncode == expected_exit
        stderr_empty = run.stderr == ''
        result.update(run_exit=run.returncode, observations=run.stdout,
                      expected_run_exit=expected_exit,
                      expected_observations=expected_observations,
                      observations_match=observations_match,
                      run_exit_match=run_exit_match, run_stderr_empty=stderr_empty,
                      success=run_exit_match and observations_match and stderr_empty)
    else:result['success']=False
    (a.work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
    return 0 if result['success'] else 1
if __name__=='__main__':raise SystemExit(main())
