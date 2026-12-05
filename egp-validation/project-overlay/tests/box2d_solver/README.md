# Box2D solver and lifetime fixture

The existing Box2D level checks distance, prismatic and revolute solver behavior. It also exercises a single-wall capsule mover, native handle invalidation and Godot rollback. This companion scene adds behavioral assertions for the seven other supported joint families, multi-shape and chain mover queries, and ownership across two live Godot spaces.

Open `res://tests/box2d_solver/test_box2d_solver.tscn` in an EGP project with the Box2D and LiteNet addons installed. From the workspace root, run the registered scene through the project matrix.

```powershell
./egp-tools/run-test-matrix.ps1 -Case box2d-solver -Mode local,listen,dedicated
```

## Member-to-assertion map

| Fixture | Members exercised | Expected behavior |
| --- | --- | --- |
| [Filter](TestBox2DSolver.cs#L91) | `FilterJointCreate`, `JointDestroy`, `BodyGetContactData`, `BodyGetPosition` | The connected projectile crosses a static circle with no contact. Removing the joint restores contact and stops the same projectile at the boundary. |
| [Motor](TestBox2DSolver.cs#L111) | `MotorJointCreate`, `MotorJointSetLinearVelocity`, `MotorJointSetAngularVelocity`, `MotorJointSetMaxVelocityForce`, `MotorJointSetMaxVelocityTorque`, `BodyGetLinearVelocity`, `BodyGetAngularVelocity`, `BodyGetPosition` | Zero caps prevent movement. Raising both caps reaches the requested two-axis velocity and angular speed. |
| [Mover joint](TestBox2DSolver.cs#L131) | `MoverJointCreate`, `MoverJointSetLinearVelocity`, `MoverJointSetMaxVelocityForce`, `BodyGetLinearVelocity` | The X-only force cap drives X while Y remains still. Enabling Y reaches the requested diagonal velocity. |
| [Pogo](TestBox2DSolver.cs#L148) | `PogoJointCreate`, `PogoJointSetRestLength`, `PogoJointSetSpringHertz`, `PogoJointSetSpringDampingRatio`, `PogoJointGetCurrentLength`, `PogoJointGetCurrentSpeed` | A stretched spring shortens and settles at 32 px. Increasing the rest length extends it to 54 px and damps the remaining motion. The impulse is logged as diagnostic data. |
| [Weld](TestBox2DSolver.cs#L176) | `WeldJointCreate`, `WeldJointSetLinearHertz`, `WeldJointSetAngularHertz`, `WeldJointSetLinearDampingRatio`, `WeldJointSetAngularDampingRatio`, `JointDestroy`, `BodyGetPosition`, `BodyGetRotation`, `BodyGetLinearVelocity` | Translation and rotation return to the original anchor and angle after a disturbance. The same disturbance translates and rotates the free body when the joint is removed. |
| [MotionLock](TestBox2DSolver.cs#L200) | `MotionLockJointCreate`, `MotionLockJointEnableLinearLock`, `BodyGetPosition` | Locking X permits only Y travel. Switching the lock permits only X travel. |
| [Wheel](TestBox2DSolver.cs#L220) | `WheelJointCreate`, `WheelJointSetLimits`, `WheelJointEnableLimit`, `WheelJointSetTargetMotorSpeed`, `WheelJointSetMaxMotorTorque`, `WheelJointEnableMotor`, `WheelJointSetSpringHertz`, `WheelJointSetSpringDampingRatio`, `WheelJointEnableSpring` | Suspension travel reaches its 30 px limit, lateral motion stays locked and the motor reaches 5 rad/s. The spring recenters suspension travel while the motor remains active. |
| [Wheel snapshot](TestBox2DSolver.cs#L245) | `WorldGetSnapshot`, `WorldRestoreFromSnapshot`, `WorldGetStateHash`, `JointIsValid`, `JointGetBodyB` | Restore preserves the original joint and body handles. A second application of the same load reproduces the exact final native state hash. |
| [Compound mover](TestBox2DSolver.cs#L259) | `ShapeCreatePolygon`, `MakeOffsetBox`, `WorldCastMover`, `WorldCollideMover`, `SolvePlanes`, `ClipVector` | Each child of one compound body contributes its own ID and normal. The category mask selects one child, the cap limits results, and clipping removes inward velocity while retaining escape motion. |
| [Chain mover](TestBox2DSolver.cs#L308) | `ChainCreate`, `ChainGetSegmentCount`, `ChainGetSegments`, `ShapeGetParentChain`, `ChainDestroy`, `WorldCastMover`, `WorldCollideMover`, `SolvePlanes`, `ClipVector` | The front side blocks a seam cast and the back side stays clear. The seam preserves tangential velocity. A concave corner returns both child planes. Destroying the parent invalidates the children and clears the cast. |
| [Shared shape lifetime](TestBox2DSolver.cs#L347) | Godot `BodyAddShape`, `BodySetShapeDisabled`, `BodySetSpace`, `FreeRid`, `BodyGetShapeCount`; native `BodyShapeIds`, `ShapeGetCircle`, `ShapeIsValid`, `BodyWorldId`, `WorldId` | Disabling one attachment keeps the sibling ID valid. Moving across live spaces retires the source ID and rebuilds only the enabled attachment. Freeing the shared RID removes both attachments and preserves an unrelated body in the source space. |

## Remaining coverage

These tests use fixed geometry, a fixed physics step and the installed Windows x64 addon. They leave multithreaded and long-running solver behavior, broader mass-ratio and timestep sweeps, spring force saturation, joint break thresholds, live joint edits during active network prediction, and other platforms for separate fixtures.
