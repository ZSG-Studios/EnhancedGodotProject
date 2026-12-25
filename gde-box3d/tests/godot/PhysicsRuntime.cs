// Maintained opt-in fixture: project.godot -> physics_runtime.tscn -> PhysicsRuntime.
// Stage this directory under an owned .egp-data/tests copy with the qualified
// Box2D/Box3D addon payload and matching SDK11/editor. Build/import on dev-server;
// run with --headless --rendering-method dummy --rendering-driver dummy --verbose.
// Default: snapshot/RID regression; -- --softbody: unsupported-handle lifecycle.
// -- --joints: applied joint force and torque of a 2 kg body at rest (Box3D only).
// -- --invalid-rid is a separate expected-diagnostic probe, never a clean pass gate.
// Preserve native result markers and zero exit alongside strict lifecycle evidence.
using Godot;
using System;
public partial class PhysicsRuntime : Node {
 int checks;
 const double Dt=1.0/60;
 void Check(bool ok,string name){if(!ok)throw new Exception(name);checks++;GD.Print("NATIVE_CASE_PASS "+name);}
 public override void _Ready(){
  try{
   if(Array.Exists(OS.GetCmdlineUserArgs(),x=>x=="--softbody")){
    SoftBodyHandles();
    GD.Print($"SOFTBODY_LIFECYCLE_PASS checks={checks} unsupported_feature=1");GetTree().Quit(0);return;
   }
   if(Array.Exists(OS.GetCmdlineUserArgs(),x=>x=="--invalid-rid")){
    PhysicsServer3D.BodyAttachObjectInstanceId(default,1);PhysicsServer3D.FreeRid(default);
    GD.Print("INVALID_RID_DIAGNOSTICS_EXERCISED");GetTree().Quit(0);return;
   }
   if(Array.Exists(OS.GetCmdlineUserArgs(),x=>x=="--joints")){
    JointForces();
    GD.Print($"JOINT_FORCES_PASS checks={checks}");GetTree().Quit(0);return;
   }
   TwoD();ThreeD();
   GD.Print($"NATIVE_PHYSICS_PASS checks={checks}");GetTree().Quit(0);
  }catch(Exception e){GD.PushError("NATIVE_PHYSICS_FAIL "+e);GetTree().Quit(1);}
 }
 // A 2 kg body held still against 10 m/s2: the joint must carry 20 N, and 20 N*m at 1 m lever arm.
 const float Weight=20f;
 void Near(float got,float want,string name){
  GD.Print($"JOINT_VALUE {name} got={got} want={want}");
  Check(Mathf.Abs(got-want)<=(want==0?1f:want*0.1f),name);
 }
 void Hold(string label,Vector3 bodyAt,Action<Rid,Rid,Transform3D,Transform3D> make,Basis basis,Vector3 anchor,Func<Rid,float> force,float wantForce,Func<Rid,float> torque,float wantTorque){
  var server=Engine.GetSingleton("Box3DPhysicsServer3D");
  Rid space=PhysicsServer3D.SpaceCreate(),shape=PhysicsServer3D.SphereShapeCreate(),body=PhysicsServer3D.BodyCreate(),joint=PhysicsServer3D.JointCreate();
  try{
   PhysicsServer3D.SpaceSetActive(space,false);
   PhysicsServer3D.AreaSetParam(space,PhysicsServer3D.AreaParameter.Gravity,10f);
   PhysicsServer3D.AreaSetParam(space,PhysicsServer3D.AreaParameter.GravityVector,Vector3.Down);
   PhysicsServer3D.ShapeSetData(shape,0.25f);PhysicsServer3D.BodySetMode(body,PhysicsServer3D.BodyMode.Rigid);
   PhysicsServer3D.BodyAddShape(body,shape);PhysicsServer3D.BodySetParam(body,PhysicsServer3D.BodyParameter.Mass,2f);
   PhysicsServer3D.BodySetState(body,PhysicsServer3D.BodyState.CanSleep,false);
   PhysicsServer3D.BodySetState(body,PhysicsServer3D.BodyState.Transform,new Transform3D(Basis.Identity,bodyAt));
   PhysicsServer3D.BodySetSpace(body,space);
   // Body B is the world, so its frame is in world coordinates.
   make(joint,body,new Transform3D(basis,anchor-bodyAt),new Transform3D(basis,anchor));
   Near(force(joint),0,label+" force before the first step");
   for(int i=0;i<180;i++)server.Call("space_step",space,Dt).Dispose();
   Near(force(joint),wantForce,label+" force");
   if(torque!=null)Near(torque(joint),wantTorque,label+" torque");
   PhysicsServer3D.BodySetSpace(body,default);
   Near(force(joint),0,label+" force with its body out of the space");
  }finally{
   PhysicsServer3D.FreeRid(joint);PhysicsServer3D.FreeRid(body);PhysicsServer3D.FreeRid(shape);PhysicsServer3D.FreeRid(space);
  }
 }
 void JointForces(){
  var side=new Vector3(1,5,0);var pivot=new Vector3(0,5,0);
  // Turns the joint's local Z onto world Y, so gravity bends the hinge across its axis.
  var upright=new Basis(Vector3.Right,-Mathf.Pi/2);
  Hold("pin",new Vector3(0,4,0),(j,b,a,w)=>PhysicsServer3D.JointMakePin(j,b,a.Origin,default,w.Origin),Basis.Identity,pivot,
   PhysicsServer3D.PinJointGetAppliedForce,Weight,null,0);
  Hold("hinge across axis",side,(j,b,a,w)=>PhysicsServer3D.JointMakeHinge(j,b,a,default,w),upright,pivot,
   PhysicsServer3D.HingeJointGetAppliedForce,Weight,PhysicsServer3D.HingeJointGetAppliedTorque,Weight);
  // Held about its own axis by limits with no travel, so the whole torque counts.
  Hold("hinge fixed",side,(j,b,a,w)=>{PhysicsServer3D.JointMakeHinge(j,b,a,default,w);
    PhysicsServer3D.HingeJointSetParam(j,PhysicsServer3D.HingeJointParam.LimitLower,0);
    PhysicsServer3D.HingeJointSetParam(j,PhysicsServer3D.HingeJointParam.LimitUpper,0);
    PhysicsServer3D.HingeJointSetFlag(j,PhysicsServer3D.HingeJointFlag.UseLimit,true);},Basis.Identity,pivot,
   PhysicsServer3D.HingeJointGetAppliedForce,Weight,PhysicsServer3D.HingeJointGetAppliedTorque,Weight);
  // Held about its own axis by a motor: Jolt leaves that out of the hinge torque.
  Hold("hinge motor",side,(j,b,a,w)=>{PhysicsServer3D.JointMakeHinge(j,b,a,default,w);
    PhysicsServer3D.HingeJointSetParam(j,PhysicsServer3D.HingeJointParam.MotorTargetVelocity,0);
    PhysicsServer3D.HingeJointSetParam(j,PhysicsServer3D.HingeJointParam.MotorMaxImpulse,10);
    PhysicsServer3D.HingeJointSetFlag(j,PhysicsServer3D.HingeJointFlag.EnableMotor,true);},Basis.Identity,pivot,
   PhysicsServer3D.HingeJointGetAppliedForce,Weight,PhysicsServer3D.HingeJointGetAppliedTorque,0);
  // The slider runs along X; its anchor is 1 m to the side of the body.
  Hold("slider",pivot,(j,b,a,w)=>PhysicsServer3D.JointMakeSlider(j,b,a,default,w),Basis.Identity,new Vector3(0,5,-1),
   PhysicsServer3D.SliderJointGetAppliedForce,Weight,PhysicsServer3D.SliderJointGetAppliedTorque,Weight);
  Hold("cone twist",side,(j,b,a,w)=>{PhysicsServer3D.JointMakeConeTwist(j,b,a,default,w);
    PhysicsServer3D.ConeTwistJointSetParam(j,PhysicsServer3D.ConeTwistJointParam.SwingSpan,0);
    PhysicsServer3D.ConeTwistJointSetParam(j,PhysicsServer3D.ConeTwistJointParam.TwistSpan,0);},Basis.Identity,pivot,
   PhysicsServer3D.ConeTwistJointGetAppliedForce,Weight,PhysicsServer3D.ConeTwistJointGetAppliedTorque,Weight);
  Hold("6dof locked",side,(j,b,a,w)=>PhysicsServer3D.JointMakeGeneric6Dof(j,b,a,default,w),Basis.Identity,pivot,
   PhysicsServer3D.Generic6DofJointGetAppliedForce,Weight,PhysicsServer3D.Generic6DofJointGetAppliedTorque,Weight);
 }
 void SoftBodyHandles(){
  bool attached=true,distinct=true;Rid last=default;
  for(int i=0;i<32;i++){
   var soft=new SoftBody3D();Rid rid=soft.GetPhysicsRid();
   attached&=rid.IsValid&&PhysicsServer3D.BodyGetObjectInstanceId(rid)==soft.GetInstanceId();
   distinct&=!last.IsValid||last!=rid;last=rid;soft.Free();
  }
  Check(attached,"unsupported SoftBody construction retains instance identity for 32 nodes");
  Check(distinct,"unsupported SoftBody free/recreate uses distinct RID generations");
  Rid token=PhysicsServer3D.SoftBodyCreate(),space=PhysicsServer3D.SpaceCreate();
  try{
   PhysicsServer3D.SpaceSetActive(space,false);
   Check(PhysicsServer3D.BodyGetObjectInstanceId(token)==0,"unsupported handle has no initial attached object");
   PhysicsServer3D.BodyAttachObjectInstanceId(token,GetInstanceId());
   Check(PhysicsServer3D.BodyGetObjectInstanceId(token)==GetInstanceId(),"unsupported handle attachment round trips");
   PhysicsServer3D.SoftBodySetSpace(token,space);
   Check(!PhysicsServer3D.SoftBodyGetSpace(token).IsValid,"unsupported handle does not acquire physics-space support");
  }finally{PhysicsServer3D.FreeRid(token);PhysicsServer3D.FreeRid(space);}
 }
 void TwoD(){
  var server=Engine.GetSingleton("Box2DPhysicsServer2D");
  Rid space=PhysicsServer2D.SpaceCreate(),other=PhysicsServer2D.SpaceCreate(),shape=PhysicsServer2D.CircleShapeCreate(),body=PhysicsServer2D.BodyCreate(),added=default;
  try{
   PhysicsServer2D.SpaceSetActive(space,false);PhysicsServer2D.SpaceSetActive(other,false);
   PhysicsServer2D.ShapeSetData(shape,0.5f);PhysicsServer2D.BodySetMode(body,PhysicsServer2D.BodyMode.Rigid);
   PhysicsServer2D.BodyAddShape(body,shape);PhysicsServer2D.BodySetSpace(body,space);
   PhysicsServer2D.BodyAttachObjectInstanceId(body,GetInstanceId());
   PhysicsServer2D.BodySetState(body,PhysicsServer2D.BodyState.Transform,new Transform2D(0,new Vector2(0,5)));
   PhysicsServer2D.BodySetState(body,PhysicsServer2D.BodyState.LinearVelocity,new Vector2(4,0));
   Check(PhysicsServer2D.BodyGetSpace(body)==space&&PhysicsServer2D.BodyGetObjectInstanceId(body)==GetInstanceId(),"2d valid body/RID attachment");
   server.Call("body_set_user_data",body,1234).Dispose();
   server.Call("space_step",space,Dt).Dispose();
   var before=PhysicsServer2D.BodyGetState(body,PhysicsServer2D.BodyState.Transform).AsTransform2D();
   var image=server.Call("space_snapshot",space).AsByteArray();Check(image.Length>0,"2d snapshot captures populated world");
   for(int i=0;i<12;i++)server.Call("space_step",space,Dt).Dispose();
   var target=PhysicsServer2D.BodyGetState(body,PhysicsServer2D.BodyState.Transform).AsTransform2D();
   Check(target.Origin.DistanceTo(before.Origin)>0.1f,"2d manual physics advances body");
   Check(!server.Call("space_restore",other,image).AsBool(),"2d rejects other-space checkpoint");
   Check(server.Call("space_restore",space,image).AsBool(),"2d restores live checkpoint");
   Check(PhysicsServer2D.BodyGetSpace(body)==space&&PhysicsServer2D.BodyGetState(body,PhysicsServer2D.BodyState.Transform).AsTransform2D().IsEqualApprox(before),"2d restore retains RID association and cached transform");
   Check(server.Call("body_get_user_data",body).AsInt32()==1234,"2d rollback preserves body user data");
   for(int i=0;i<12;i++)server.Call("space_step",space,Dt).Dispose();
   Check(PhysicsServer2D.BodyGetState(body,PhysicsServer2D.BodyState.Transform).AsTransform2D().IsEqualApprox(target),"2d deterministic replay");
   added=PhysicsServer2D.BodyCreate();PhysicsServer2D.BodySetMode(added,PhysicsServer2D.BodyMode.Rigid);PhysicsServer2D.BodyAddShape(added,shape);PhysicsServer2D.BodySetSpace(added,space);
   Check(!server.Call("space_restore",space,image).AsBool()&&PhysicsServer2D.BodyGetState(body,PhysicsServer2D.BodyState.Transform).AsTransform2D().IsEqualApprox(target),"2d rejects topology change without mutating live pose");
   PhysicsServer2D.FreeRid(added);added=default;
   var retired=body;PhysicsServer2D.FreeRid(body);body=default;body=PhysicsServer2D.BodyCreate();PhysicsServer2D.BodySetSpace(body,space);
   Check(body!=retired&&PhysicsServer2D.BodyGetSpace(body)==space,"2d freed/recreated RID generation is distinct");
  }finally{
   if(added.IsValid)PhysicsServer2D.FreeRid(added);if(body.IsValid)PhysicsServer2D.FreeRid(body);
   PhysicsServer2D.FreeRid(shape);PhysicsServer2D.FreeRid(other);PhysicsServer2D.FreeRid(space);
  }
 }
 void ThreeD(){
  var rigidProbe=new RigidBody3D();
  Check(rigidProbe.GetRid().IsValid,"3d engine rigid-body constructor returns a valid RID");
  rigidProbe.Free();
  var server=Engine.GetSingleton("Box3DPhysicsServer3D");
  Rid space=PhysicsServer3D.SpaceCreate(),other=PhysicsServer3D.SpaceCreate(),shape=PhysicsServer3D.SphereShapeCreate(),body=PhysicsServer3D.BodyCreate(),added=default;
  try{
   PhysicsServer3D.SpaceSetActive(space,false);PhysicsServer3D.SpaceSetActive(other,false);
   PhysicsServer3D.ShapeSetData(shape,0.5f);PhysicsServer3D.BodySetMode(body,PhysicsServer3D.BodyMode.Rigid);
   PhysicsServer3D.BodyAddShape(body,shape);PhysicsServer3D.BodySetSpace(body,space);PhysicsServer3D.BodyAttachObjectInstanceId(body,GetInstanceId());
   PhysicsServer3D.BodySetState(body,PhysicsServer3D.BodyState.Transform,new Transform3D(Basis.Identity,new Vector3(0,5,0)));
   PhysicsServer3D.BodySetState(body,PhysicsServer3D.BodyState.LinearVelocity,new Vector3(4,0,0));
   Check(PhysicsServer3D.BodyGetSpace(body)==space&&PhysicsServer3D.BodyGetObjectInstanceId(body)==GetInstanceId(),"3d valid body/RID attachment");
   server.Call("space_step",space,Dt).Dispose();var before=PhysicsServer3D.BodyGetState(body,PhysicsServer3D.BodyState.Transform).AsTransform3D();
   using var image=server.Call("space_snapshot",space);Check(image.AsGodotObject()!=null,"3d snapshot captures live world");
   for(int i=0;i<12;i++)server.Call("space_step",space,Dt).Dispose();
   var target=PhysicsServer3D.BodyGetState(body,PhysicsServer3D.BodyState.Transform).AsTransform3D();
   Check(target.Origin.DistanceTo(before.Origin)>0.1f,"3d manual physics advances body");
   Check(!server.Call("space_restore",other,image).AsBool(),"3d rejects other-space checkpoint");
   Check(server.Call("space_restore",space,image).AsBool(),"3d restores live checkpoint");
   Check(PhysicsServer3D.BodyGetSpace(body)==space&&PhysicsServer3D.BodyGetState(body,PhysicsServer3D.BodyState.Transform).AsTransform3D().IsEqualApprox(before),"3d rollback preserves RID and cached transform");
   for(int i=0;i<12;i++)server.Call("space_step",space,Dt).Dispose();
   Check(PhysicsServer3D.BodyGetState(body,PhysicsServer3D.BodyState.Transform).AsTransform3D().IsEqualApprox(target),"3d deterministic replay");
   added=PhysicsServer3D.BodyCreate();PhysicsServer3D.BodySetMode(added,PhysicsServer3D.BodyMode.Rigid);PhysicsServer3D.BodyAddShape(added,shape);PhysicsServer3D.BodySetSpace(added,space);
   Check(!server.Call("space_restore",space,image).AsBool()&&PhysicsServer3D.BodyGetState(body,PhysicsServer3D.BodyState.Transform).AsTransform3D().IsEqualApprox(target),"3d rejects topology change without mutating live pose");
   PhysicsServer3D.FreeRid(added);added=default;var retired=body;PhysicsServer3D.FreeRid(body);body=default;
   body=PhysicsServer3D.BodyCreate();PhysicsServer3D.BodySetSpace(body,space);
   Check(body!=retired&&PhysicsServer3D.BodyGetSpace(body)==space,"3d freed/recreated RID generation is distinct");
  }finally{
   if(added.IsValid)PhysicsServer3D.FreeRid(added);if(body.IsValid)PhysicsServer3D.FreeRid(body);
   PhysicsServer3D.FreeRid(shape);PhysicsServer3D.FreeRid(other);PhysicsServer3D.FreeRid(space);
  }
 }
}
