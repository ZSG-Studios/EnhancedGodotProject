#nullable enable
using System;
using System.Linq;
using Gde;
using Gde.Tests;
using Godot;
using Dictionary = Godot.Collections.Dictionary;
using Axis = Gde.Box2DNative.MotionLockAxis;

public partial class TestBox2DSolver : Node
{
    private const float Step = 1f / 60;

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "box2d-solver", async context =>
    {
        await context.NextFrame();
        context.Require(ClassDB.ClassExists("Box2DNative") && Box2DRollbackApi.GetInstance()?.IsAvailable == true,
            "installed native Box2D and active Godot Box2D server");
        using var api = new Box2DNative();
        var cases = new SolverCases(api, context);
        cases.Run();
        return $"box2d-solver-v1;assertions={cases.Checks}";
    });

    private sealed class SolverCases(Box2DNative api, EgpTestContext context)
    {
        public int Checks { get; private set; }

        public void Run()
        {
            World(Filter);
            World(Motor);
            World(MoverJoint);
            World(Pogo);
            World(Weld);
            World(MotionLock);
            World(Wheel);
            World(WheelMotorEditRollback);
            World(CompoundMover);
            World(ChainMover);
            ReattachSharedShape();
        }

        private void Check(string name, bool condition)
        {
            Checks++;
            context.Check(name, condition);
        }

        private void World(Action<long> scenario)
        {
            long world = api.WorldCreate();
            context.Require(api.WorldIsValid(world), "raw test world created");
            try
            {
                api.WorldSetGravity(world, Vector2.Zero);
                api.WorldEnableSleeping(world, false);
                scenario(world);
            }
            finally { api.WorldDestroy(world); }
        }

        private void Advance(long world, int ticks)
        {
            for (int i = 0; i < ticks; i++) api.WorldStep(world, Step);
        }

        private long Circle(long world, Vector2 position, bool dynamic = true)
        {
            var bodyDef = api.DefaultBodyDef();
            bodyDef["position"] = position;
            bodyDef["type"] = (int)(dynamic ? Box2DNative.BodyType.Dynamic : Box2DNative.BodyType.Static);
            long body = api.BodyCreate(world, bodyDef);
            var circle = new Dictionary { ["center"] = Vector2.Zero, ["radius"] = 10f };
            context.Require(api.ShapeIsValid(api.ShapeCreateCircle(body, api.DefaultShapeDef(), circle)),
                "circle attaches to the intended world");
            return body;
        }

        private long Joint(long world, Dictionary def, long anchor, long body, Func<long, Dictionary, long> create)
        {
            def["body_id_a"] = anchor;
            def["body_id_b"] = body;
            long joint = create(world, def);
            context.Require(api.JointIsValid(joint), "joint attaches to both fixture bodies");
            return joint;
        }

        private static bool Near(float actual, float expected, float tolerance) =>
            Mathf.Abs(actual - expected) <= tolerance;

        private void Filter(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false);
            long projectile = Circle(world, new Vector2(-80, 0));
            long joint = Joint(world, api.DefaultFilterJointDef(), anchor, projectile, api.FilterJointCreate);
            api.BodySetLinearVelocity(projectile, new Vector2(120, 0));
            Advance(world, 38);
            Check("filter: suppresses contact while the two bodies overlap",
                Mathf.Abs(api.BodyGetPosition(projectile).X) < 12 && api.BodyGetContactData(projectile).Count == 0);
            Advance(world, 20);
            Check("filter: the connected projectile passes through the obstacle", api.BodyGetPosition(projectile).X > 30);

            api.JointDestroy(joint);
            api.BodySetTransform(projectile, new Vector2(-80, 0), 0);
            api.BodySetLinearVelocity(projectile, new Vector2(120, 0));
            Advance(world, 58);
            Check("filter: removing the joint restores collisions between the same bodies",
                Near(api.BodyGetPosition(projectile).X, -20, 2) && api.BodyGetContactData(projectile).Count == 1);
        }

        private void Motor(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, Vector2.Zero);
            long joint = Joint(world, api.DefaultMotorJointDef(), anchor, body, api.MotorJointCreate);
            var target = new Vector2(65, -35);
            api.MotorJointSetLinearVelocity(joint, target);
            api.MotorJointSetAngularVelocity(joint, 3);
            api.MotorJointSetMaxVelocityForce(joint, 0);
            api.MotorJointSetMaxVelocityTorque(joint, 0);
            Advance(world, 12);
            Check("motor: zero force and torque caps prevent actuation",
                api.BodyGetLinearVelocity(body).Length() < 0.01f && Mathf.Abs(api.BodyGetAngularVelocity(body)) < 0.01f);
            api.MotorJointSetMaxVelocityForce(joint, 1_000_000);
            api.MotorJointSetMaxVelocityTorque(joint, 10_000_000);
            Advance(world, 45);
            Check("motor: drives both velocity components and angular velocity",
                api.BodyGetLinearVelocity(body).DistanceTo(target) < 0.5f &&
                Near(api.BodyGetAngularVelocity(body), 3, 0.05f) && api.BodyGetPosition(body).X > 40);
        }

        private void MoverJoint(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, Vector2.Zero);
            long joint = Joint(world, api.DefaultMoverJointDef(), anchor, body, api.MoverJointCreate);
            api.MoverJointSetLinearVelocity(joint, new Vector2(60, 40));
            api.MoverJointSetMaxVelocityForce(joint, new Vector2(1_000_000, 0));
            Advance(world, 40);
            Vector2 velocity = api.BodyGetLinearVelocity(body);
            Check("mover joint: independent linear caps drive X while leaving Y unpowered",
                Near(velocity.X, 60, 0.5f) && Near(velocity.Y, 0, 0.05f));
            api.MoverJointSetMaxVelocityForce(joint, new Vector2(1_000_000, 1_000_000));
            Advance(world, 40);
            Check("mover joint: enabling the Y force reaches the requested diagonal velocity",
                api.BodyGetLinearVelocity(body).DistanceTo(new Vector2(60, 40)) < 0.5f &&
                api.BodyGetPosition(body).Y > 20);
        }

        private void Pogo(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, new Vector2(75, 0));
            var def = api.DefaultPogoJointDef();
            def["normal"] = Vector2.Right;
            def["local_frame_b"] = new Transform2D(-Mathf.Pi / 2, Vector2.Zero);
            def["max_tension_force"] = 100_000_000f;
            def["max_compression_force"] = 100_000_000f;
            long joint = Joint(world, def, anchor, body, api.PogoJointCreate);
            api.PogoJointSetRestLength(joint, 32);
            api.PogoJointSetSpringHertz(joint, 6);
            api.PogoJointSetSpringDampingRatio(joint, 0.9f);
            float initialLength = api.PogoJointGetCurrentLength(joint);
            Advance(world, 5);
            GD.Print($"[box2d-solver] pogo early length={api.PogoJointGetCurrentLength(joint):F3} speed={api.PogoJointGetCurrentSpeed(joint):F3} impulse={api.PogoJointGetImpulse(joint):F3}");
            Check("pogo: the bias moves the stretched spring toward its rest length",
                Near(initialLength, 75, 0.1f) && api.PogoJointGetCurrentLength(joint) < initialLength - 1 &&
                api.PogoJointGetCurrentSpeed(joint) < -1);
            Advance(world, 115);
            GD.Print($"[box2d-solver] pogo settled length={api.PogoJointGetCurrentLength(joint):F3} speed={api.PogoJointGetCurrentSpeed(joint):F3}");
            Check("pogo: damps toward the new length with little residual speed",
                Near(api.PogoJointGetCurrentLength(joint), 32, 1.5f) && Mathf.Abs(api.PogoJointGetCurrentSpeed(joint)) < 2);
            api.PogoJointSetRestLength(joint, 54);
            Advance(world, 90);
            Check("pogo: the compression side extends the spring to a longer rest length",
                Near(api.PogoJointGetCurrentLength(joint), 54, 1.5f) && Mathf.Abs(api.PogoJointGetCurrentSpeed(joint)) < 2);
        }

        private void Weld(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, new Vector2(45, 0));
            var def = api.DefaultWeldJointDef();
            def["local_frame_a"] = new Transform2D(0, new Vector2(45, 0));
            long joint = Joint(world, def, anchor, body, api.WeldJointCreate);
            api.WeldJointSetLinearHertz(joint, 8);
            api.WeldJointSetAngularHertz(joint, 8);
            api.WeldJointSetLinearDampingRatio(joint, 0.85f);
            api.WeldJointSetAngularDampingRatio(joint, 0.85f);
            api.BodySetLinearVelocity(body, new Vector2(50, 75));
            api.BodySetAngularVelocity(body, 9);
            Advance(world, 100);
            Check("weld: restores both anchor separation and relative orientation after a disturbance",
                api.BodyGetPosition(body).DistanceTo(new Vector2(45, 0)) < 0.5f &&
                Mathf.Abs(api.BodyGetRotation(body)) < 0.04f && api.BodyGetLinearVelocity(body).Length() < 1);
            api.JointDestroy(joint);
            api.BodySetLinearVelocity(body, new Vector2(50, 75));
            api.BodySetAngularVelocity(body, 9);
            Advance(world, 15);
            Check("weld: removing the joint releases both translation and rotation",
                api.BodyGetPosition(body).DistanceTo(new Vector2(45, 0)) > 20 && Mathf.Abs(api.BodyGetRotation(body)) > 1);
        }

        private void MotionLock(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, Vector2.Zero);
            long joint = Joint(world, api.DefaultMotionLockJointDef(), anchor, body, api.MotionLockJointCreate);
            api.MotionLockJointEnableLinearLock(joint, Axis.X, true);
            api.MotionLockJointEnableLinearLock(joint, Axis.Y, false);
            api.BodySetLinearVelocity(body, new Vector2(70, 55));
            Advance(world, 30);
            Vector2 position = api.BodyGetPosition(body);
            Check("motion lock: constrains only the locked axis", Near(position.X, 0, 0.5f) && position.Y > 25);
            api.MotionLockJointEnableLinearLock(joint, Axis.X, false);
            api.MotionLockJointEnableLinearLock(joint, Axis.Y, true);
            api.BodySetTransform(body, Vector2.Zero, 0);
            api.BodySetLinearVelocity(body, new Vector2(70, 55));
            Advance(world, 30);
            position = api.BodyGetPosition(body);
            Check("motion lock: changing the locked axis swaps the solver constraint",
                position.X > 31 && Near(position.Y, 0, 0.5f));
        }

        private void Wheel(long world)
        {
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, Vector2.Zero);
            long joint = Joint(world, api.DefaultWheelJointDef(), anchor, body, api.WheelJointCreate);
            api.WheelJointEnableSpring(joint, false);
            api.WheelJointSetLimits(joint, -15, 30);
            api.WheelJointEnableLimit(joint, true);
            api.WheelJointSetTargetMotorSpeed(joint, 5);
            api.WheelJointSetMaxMotorTorque(joint, 10_000_000);
            api.WheelJointEnableMotor(joint, true);
            api.BodySetLinearVelocity(body, new Vector2(120, 70));
            Advance(world, 36);
            Vector2 position = api.BodyGetPosition(body);
            GD.Print($"[box2d-solver] wheel position={position} spin={api.BodyGetAngularVelocity(body):F3}");
            Check("wheel: suspension axis reaches its travel limit while lateral motion stays locked",
                Near(position.X, 30, 1.5f) && Near(position.Y, 0, 0.5f));
            Check("wheel: rotational motor reaches speed independently of the travel limit",
                Near(api.BodyGetAngularVelocity(body), 5, 0.1f));
            api.WheelJointSetSpringHertz(joint, 5);
            api.WheelJointSetSpringDampingRatio(joint, 0.9f);
            api.WheelJointEnableSpring(joint, true);
            Advance(world, 90);
            Check("wheel: enabling the spring recenters suspension travel while motor remains active",
                api.BodyGetPosition(body).Length() < 0.6f && Near(api.BodyGetAngularVelocity(body), 5, 0.1f));

            var snapshot = api.WorldGetSnapshot(world);
            long RunLoad()
            {
                api.BodySetLinearVelocity(body, new Vector2(90, 30));
                Advance(world, 24);
                return api.WorldGetStateHash(world);
            }
            long reference = RunLoad();
            bool restored = api.WorldRestoreFromSnapshot(world, snapshot);
            Check("wheel lifetime: restored snapshot preserves the original joint and exact solver replay",
                snapshot.Length > 0 && restored && api.JointIsValid(joint) && api.JointGetBodyB(joint) == body &&
                reference != 0 && RunLoad() == reference);
        }

        private void WheelMotorEditRollback(long world)
        {
            const float originalTarget = 5;
            const float editedTarget = -3;
            const int branchTicks = 24;
            long anchor = Circle(world, Vector2.Zero, false), body = Circle(world, Vector2.Zero);
            long joint = Joint(world, api.DefaultWheelJointDef(), anchor, body, api.WheelJointCreate);
            api.WheelJointEnableSpring(joint, false);
            api.WheelJointSetLimits(joint, -15, 30);
            api.WheelJointEnableLimit(joint, true);
            api.WheelJointSetMaxMotorTorque(joint, 10_000_000);
            api.WheelJointSetTargetMotorSpeed(joint, originalTarget);
            api.WheelJointEnableMotor(joint, true);
            api.BodySetLinearVelocity(body, new Vector2(120, 0));
            for (int i = 0; i < 48; i++)
                StepUnderLoad();
            context.Require(Near(api.BodyGetPosition(body).X, 30, 1.5f) &&
                Near(api.BodyGetAngularVelocity(body), originalTarget, 0.1f),
                "wheel edit rollback: snapshot is taken with the suspension loaded against the stop and the motor warm");

            byte[] snapshot = api.WorldGetSnapshot(world);
            context.Require(snapshot.Length > 0, "wheel edit rollback: captured the warm snapshot");

            for (int i = 0; i < branchTicks; i++)
                StepUnderLoad();
            float uneditedSpin = api.BodyGetAngularVelocity(body);

            context.Require(api.WorldRestoreFromSnapshot(world, snapshot),
                "wheel edit rollback: restore warm baseline before applying the edit");
            long[] first = ReplayMotorEdit();
            Check("wheel edit rollback: live target reversal changes the loaded motor response",
                Near(uneditedSpin, originalTarget, 0.1f) && Near(api.BodyGetAngularVelocity(body), editedTarget, 0.1f) &&
                Near(api.BodyGetPosition(body).X, 30, 1.5f) &&
                Near(api.WheelJointGetTargetMotorSpeed(joint), editedTarget, 0.001f));

            context.Require(api.WorldRestoreFromSnapshot(world, snapshot),
                "wheel edit rollback: restore the same warm snapshot after the edit");
            context.Require(api.JointIsValid(joint) && api.BodyIsValid(anchor) && api.BodyIsValid(body) &&
                api.JointGetBodyA(joint) == anchor && api.JointGetBodyB(joint) == body,
                "wheel edit rollback: restore preserves the original joint and both body handles");
            Check("wheel edit rollback: restore reinstates the original motor target before replay",
                Near(api.WheelJointGetTargetMotorSpeed(joint), originalTarget, 0.001f) &&
                Near(api.BodyGetAngularVelocity(body), originalTarget, 0.1f));
            long[] replay = ReplayMotorEdit();
            Check("wheel edit rollback: the same timed edit and load reproduce every step hash",
                first.Any(hash => hash != 0) && first.SequenceEqual(replay));

            void StepUnderLoad()
            {
                api.BodyApplyForceToCenter(body, new Vector2(2400, 0));
                api.BodyApplyTorque(body, 2000);
                api.WorldStep(world, Step);
            }

            long[] ReplayMotorEdit()
            {
                var trace = new long[branchTicks];
                for (int i = 0; i < trace.Length; i++)
                {
                    if (i == 6)
                        api.WheelJointSetTargetMotorSpeed(joint, editedTarget);
                    StepUnderLoad();
                    trace[i] = api.WorldGetStateHash(world);
                }
                return trace;
            }
        }

        private void CompoundMover(long world)
        {
            long corner = api.BodyCreate(world, api.DefaultBodyDef());
            var wallDef = api.DefaultShapeDef();
            wallDef["filter"] = new Dictionary { ["category_bits"] = 2L, ["mask_bits"] = -1L };
            var floorDef = api.DefaultShapeDef();
            floorDef["filter"] = new Dictionary { ["category_bits"] = 4L, ["mask_bits"] = -1L };
            long wall = api.ShapeCreatePolygon(corner, wallDef, api.MakeOffsetBox(10, 100, new Vector2(100, 0), 0));
            long floor = api.ShapeCreatePolygon(corner, floorDef, api.MakeOffsetBox(100, 10, new Vector2(0, 100), 0));
            context.Require(api.ShapeIsValid(wall) && api.ShapeIsValid(floor), "compound corner has two shape children");
            var capsule = new Dictionary { ["center1"] = new Vector2(0, -6), ["center2"] = new Vector2(0, 6), ["radius"] = 10f };
            var wallOnly = new Dictionary { ["category_bits"] = 1L, ["mask_bits"] = 2L };
            var floorOnly = new Dictionary { ["category_bits"] = 1L, ["mask_bits"] = 4L };
            var both = new Dictionary { ["category_bits"] = 1L, ["mask_bits"] = 6L };
            var horizon = new Vector2(125, 0);
            float fraction = api.WorldCastMover(world, Vector2.Zero, capsule, horizon, wallOnly);
            Check("compound mover: horizontal cast hits the wall child at the geometric boundary",
                Near(fraction, 80f / 125, 0.03f) && Near(api.WorldCastMover(world, Vector2.Zero, capsule, horizon, floorOnly), 1, 0.001f));

            var origin = new Vector2(85, 79);
            var planes = api.WorldCollideMover(world, origin, capsule, both);
            Check("compound mover: corner reports independent blocker IDs and normals from one body",
                planes.Count == 2 && HasPlane(planes, wall, Vector2.Left) && HasPlane(planes, floor, Vector2.Up));
            var masked = api.WorldCollideMover(world, origin, capsule, floorOnly);
            var capped = api.WorldCollideMover(world, origin, capsule, both, 1);
            Check("compound mover: mask picks a specific child and plane cap stops after one",
                masked.Count == 1 && HasPlane(masked, floor, Vector2.Up) && capped.Count == 1);

            var requested = new Vector2(12, 12);
            var solved = api.SolvePlanes(requested, planes);
            Vector2 delta = solved["delta"].AsVector2();
            Vector2 clipped = api.ClipVector(requested, solved["planes"].AsGodotArray());
            Vector2 escape = api.ClipVector(new Vector2(-8, -6), solved["planes"].AsGodotArray());
            GD.Print($"[box2d-solver] corner correction={delta} clipped={clipped} escape={escape}");
            Check("compound mover: solving both planes removes inward velocity while preserving escape velocity",
                delta.X < 0 && delta.Y < 0 && clipped.Length() < 0.01f && escape.DistanceTo(new Vector2(-8, -6)) < 0.01f);
        }

        private static bool HasPlane(Godot.Collections.Array planes, long shape, Vector2 normal)
        {
            foreach (var value in planes)
            {
                var plane = value.AsGodotDictionary();
                if (plane["hit"].AsBool() && plane["shape_id"].AsInt64() == shape &&
                    plane["normal"].AsVector2().Dot(normal) > 0.99f) return true;
            }
            return false;
        }

        private void ChainMover(long world)
        {
            long body = api.BodyCreate(world, api.DefaultBodyDef());
            var chainDef = api.DefaultChainDef();
            chainDef["points"] = new[] { new Vector2(-100, 0), Vector2.Zero, new Vector2(100, 0) };
            chainDef["ghost1"] = new Vector2(-150, 0);
            chainDef["ghost2"] = new Vector2(150, 0);
            long chain = api.ChainCreate(body, chainDef);
            context.Require(api.ChainIsValid(chain) && api.ChainGetSegmentCount(chain) == 2,
                "open chain has two physical seam-adjacent segments");
            var capsule = new Dictionary { ["center1"] = new Vector2(-7, 0), ["center2"] = new Vector2(7, 0), ["radius"] = 8f };
            float front = api.WorldCastMover(world, new Vector2(0, -50), capsule, new Vector2(0, 100));
            float back = api.WorldCastMover(world, new Vector2(0, 50), capsule, new Vector2(0, -100));
            var contacts = api.WorldCollideMover(world, new Vector2(0, -5), capsule);
            GD.Print($"[box2d-solver] chain front={front:F3} back={back:F3} planes={contacts.Count}");
            Check("chain mover: front-side seam blocks a cast while the back side stays clear",
                Near(front, 0.42f, 0.02f) && Near(back, 1, 0.001f));
            Check("chain mover: seam planes clip inward movement and preserve tangential travel",
                contacts.Count > 0 && api.ClipVector(new Vector2(10, 3),
                    api.SolvePlanes(new Vector2(10, 3), contacts)["planes"].AsGodotArray()).DistanceTo(new Vector2(10, 0)) < 0.05f);
            long[] segments = api.ChainGetSegments(chain);
            api.ChainDestroy(chain);
            Check("chain lifetime: destroying the parent invalidates both segment handles and clears the cast",
                segments.Length == 2 && segments.All(id => !api.ShapeIsValid(id)) &&
                Near(api.WorldCastMover(world, new Vector2(0, -50), capsule, new Vector2(0, 100)), 1, 0.001f));

            chainDef["points"] = new[] { new Vector2(-100, 90), new Vector2(90, 90), new Vector2(90, -100) };
            chainDef["ghost1"] = new Vector2(-150, 90);
            chainDef["ghost2"] = new Vector2(90, -150);
            long concave = api.ChainCreate(body, chainDef);
            var cornerPlanes = api.WorldCollideMover(world, new Vector2(80, 85), capsule);
            var cornerSegments = api.ChainGetSegments(concave);
            Check("chain mover: a concave corner returns both constraint planes from its two child segments",
                cornerSegments.Length == 2 && cornerPlanes.Count == 2 &&
                cornerSegments.All(id => api.ShapeGetParentChain(id) == concave) &&
                cornerSegments.Any(id => HasPlane(cornerPlanes, id, Vector2.Up)) &&
                cornerSegments.Any(id => HasPlane(cornerPlanes, id, Vector2.Left)));
        }

        private void ReattachSharedShape()
        {
            Rid source = PhysicsServer2D.SpaceCreate(), destination = PhysicsServer2D.SpaceCreate();
            Rid migrant = PhysicsServer2D.BodyCreate(), survivor = PhysicsServer2D.BodyCreate();
            Rid shared = PhysicsServer2D.CircleShapeCreate(), independent = PhysicsServer2D.CircleShapeCreate();
            try
            {
                PhysicsServer2D.ShapeSetData(shared, 10f);
                PhysicsServer2D.ShapeSetData(independent, 6f);
                PhysicsServer2D.BodyAddShape(migrant, shared, new Transform2D(0, new Vector2(-20, 0)));
                PhysicsServer2D.BodyAddShape(migrant, shared, new Transform2D(0, new Vector2(20, 0)));
                PhysicsServer2D.BodyAddShape(survivor, independent);
                PhysicsServer2D.BodySetSpace(migrant, source);
                PhysicsServer2D.BodySetSpace(survivor, source);
                long[] original = api.BodyShapeIds(migrant);
                long survivorShape = api.ShapeId(survivor);
                context.Require(original.Length == 2 && original.All(api.ShapeIsValid) && api.ShapeIsValid(survivorShape),
                    "each compound attachment owns a live native ID");
                long disabled = original.Single(id => api.ShapeGetCircle(id)["center"].AsVector2().X < 0);
                long sibling = original.Single(id => id != disabled);
                PhysicsServer2D.BodySetShapeDisabled(migrant, 0, true);
                Check("lifetime: disabling one instance preserves the sibling's native shape",
                    !api.ShapeIsValid(disabled) && api.ShapeIsValid(sibling) && api.ShapeIsValid(survivorShape));

                PhysicsServer2D.BodySetSpace(migrant, destination);
                long[] migrated = api.BodyShapeIds(migrant);
                Check("lifetime: moving a body releases the old world ID and rebuilds only its enabled shape",
                    !api.ShapeIsValid(sibling) && migrated.Length == 1 && migrated.All(api.ShapeIsValid) &&
                    api.BodyWorldId(migrant) == api.WorldId(destination) && api.ShapeIsValid(survivorShape));
                PhysicsServer2D.FreeRid(shared);
                shared = default;
                Check("lifetime: freeing a shared resource removes both attachments and preserves unrelated shapes",
                    PhysicsServer2D.BodyGetShapeCount(migrant) == 0 && migrated.All(id => !api.ShapeIsValid(id)) &&
                    api.ShapeIsValid(survivorShape));
            }
            finally
            {
                PhysicsServer2D.FreeRid(migrant);
                PhysicsServer2D.FreeRid(survivor);
                if (shared.IsValid) PhysicsServer2D.FreeRid(shared);
                PhysicsServer2D.FreeRid(independent);
                PhysicsServer2D.FreeRid(source);
                PhysicsServer2D.FreeRid(destination);
            }
        }
    }
}
