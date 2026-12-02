#nullable enable
using System;
using System.IO;
using Gde;
using Gde.Tests;
using Godot;
using Dictionary = Godot.Collections.Dictionary;

internal static partial class Box3DLevelFixtures
{
    public static void CheckLoadedJointsAndMeshMaterials(EgpTestContext context)
    {
        using var native = new Box3DNative();
        using var definition = native.DefaultWorldDef();
        long world = native.CreateWorld(definition);
        context.Require(native.WorldIsValid(world), "Box3D loaded-joint and mesh fixture allocates its world");
        try
        {
            native.WorldSetGravity(world, Vector3.Down * 10);
            native.WorldEnableSleeping(world, false);
            using var shape = native.DefaultShapeDef();
            CheckLoadedWeld(context, native, world, shape);
            CheckLoadedWheel(context, native, world, shape);
            CheckPerFaceMeshMaterials(context, native, world, shape);
        }
        finally
        {
            native.DestroyWorld(world);
        }
    }

    private static void CheckLoadedWeld(EgpTestContext context, Box3DNative native, long world, Dictionary shape)
    {
        Vector3 start = new(12, 3, 0);
        long anchor = NewNativeBody(native, world, start, false);
        long body = NewNativeBody(native, world, start);
        context.Require(native.ShapeIsValid(AddSphere(native, body, shape)), "weld has a dynamic load with positive mass");
        using var def = native.DefaultWeldJointDef();
        def["body_id_a"] = anchor;
        def["body_id_b"] = body;
        long joint = native.CreateWeldJoint(world, def);
        context.Require(native.JointIsValid(joint), "managed weld joint allocates");
        native.WeldJointSetLinearHertz(joint, 8f);
        native.WeldJointSetAngularHertz(joint, 8f);
        native.WeldJointSetLinearDampingRatio(joint, 0.8f);
        native.WeldJointSetAngularDampingRatio(joint, 0.8f);
        context.Check("weld round-trips linear and angular tuning",
            Near(native.WeldJointGetLinearHertz(joint), 8f) && Near(native.WeldJointGetAngularHertz(joint), 8f) &&
            Near(native.WeldJointGetLinearDampingRatio(joint), 0.8f) && Near(native.WeldJointGetAngularDampingRatio(joint), 0.8f));
        native.BodyApplyLinearImpulseToCenter(body, Vector3.Right * 0.5f, true);
        native.BodyApplyAngularImpulse(body, Vector3.Up * 0.1f, true);
        for (int frame = 0; frame < 90; frame++)
            native.WorldStep(world, Step, 4);
        float distance = native.BodyGetPosition(body).DistanceTo(start);
        float angle = native.BodyGetRotation(body).AngleTo(Quaternion.Identity);
        float supportingForce = native.JointGetConstraintForce(joint).Length();
        context.Check($"weld holds position and rotation against impulses and gravity ({distance:F3}, {angle:F3}, {supportingForce:F3})",
            distance < 0.08f && angle < 0.08f && float.IsFinite(supportingForce) && supportingForce > 0.1f);
    }

    private static void CheckLoadedWheel(EgpTestContext context, Box3DNative native, long world, Dictionary shape)
    {
        Vector3 anchorPosition = new(18, 3, 0);
        Vector3 axis = Vector3.Right;
        long anchor = NewNativeBody(native, world, anchorPosition, false);
        long body = NewNativeBody(native, world, anchorPosition + axis * 0.4f);
        context.Require(native.ShapeIsValid(AddSphere(native, body, shape)), "wheel has a dynamic load with positive mass");
        using var def = native.DefaultWheelJointDef();
        def["body_id_a"] = anchor;
        def["body_id_b"] = body;
        def["local_frame_a"] = Transform3D.Identity;
        def["local_frame_b"] = Transform3D.Identity;
        long joint = native.CreateWheelJoint(world, def);
        context.Require(native.JointIsValid(joint), "managed wheel joint allocates");
        native.WheelJointEnableSuspension(joint, true);
        native.WheelJointSetSuspensionHertz(joint, 4f);
        native.WheelJointSetSuspensionDampingRatio(joint, 0.7f);
        native.WheelJointSetSuspensionLimits(joint, -0.25f, 0.25f);
        native.WheelJointEnableSuspensionLimit(joint, true);

        float preload = (native.BodyGetPosition(body) - anchorPosition).Dot(axis);
        for (int frame = 0; frame < 90; frame++)
            native.WorldStep(world, Step, 4);
        Vector3 settled = native.BodyGetPosition(body) - anchorPosition;
        float travel = settled.Dot(axis);
        context.Check($"wheel suspension returns an explicit axial preload inside its limits ({preload:F3}, {travel:F3}, vertical {settled.Y:F3})",
            preload > 0.3f && Math.Abs(travel) <= 0.27f && preload - travel > 0.08f && Math.Abs(settled.Y) < 0.08f);

        native.WheelJointEnableSpinMotor(joint, true);
        native.WheelJointSetSpinMotorSpeed(joint, 5f);
        native.WheelJointSetMaxSpinTorque(joint, 12f);
        context.Check("wheel round-trips suspension bounds, damping and spin motor tuning",
            native.WheelJointIsSuspensionEnabled(joint) && native.WheelJointIsSuspensionLimitEnabled(joint) &&
            Near(native.WheelJointGetSuspensionHertz(joint), 4f) && Near(native.WheelJointGetSuspensionDampingRatio(joint), 0.7f) &&
            Near(native.WheelJointGetLowerSuspensionLimit(joint), -0.25f) && Near(native.WheelJointGetUpperSuspensionLimit(joint), 0.25f) &&
            native.WheelJointIsSpinMotorEnabled(joint) && Near(native.WheelJointGetSpinMotorSpeed(joint), 5f) &&
            Near(native.WheelJointGetMaxSpinTorque(joint), 12f));

        float maxTorque = 0f;
        for (int frame = 0; frame < 90; frame++)
        {
            native.BodyApplyTorque(body, Vector3.Forward * 0.25f, true);
            native.WorldStep(world, Step, 4);
            maxTorque = Math.Max(maxTorque, Math.Abs(native.WheelJointGetSpinTorque(joint)));
        }
        float speed = native.WheelJointGetSpinSpeed(joint);
        context.Check($"wheel drives positive spin against opposing torque within its torque cap ({speed:F3}, {maxTorque:F3})",
            speed is > 0.05f and < 5.5f && maxTorque is > 0.01f and < 12.5f);
    }

    private static void CheckPerFaceMeshMaterials(EgpTestContext context, Box3DNative native, long world, Dictionary shape)
    {
        long mesh = native.CreateGridMesh(2, 1, 1f, 2, false);
        context.Require(mesh != 0, "two-cell mesh allocates with two per-face material slots");
        long body = NewNativeBody(native, world, Vector3.Zero, false);
        try
        {
            using var meshDefinition = shape.Duplicate();
            using var firstSlot = native.DefaultSurfaceMaterial();
            using var secondSlot = native.DefaultSurfaceMaterial();
            using var slots = new Godot.Collections.Array { firstSlot, secondSlot };
            // The mesh indexes the slot array supplied at shape creation.
            meshDefinition["materials"] = slots;
            long meshShape = native.CreateMeshShape(body, meshDefinition, mesh, Vector3.One);
            context.Require(native.ShapeIsValid(meshShape) && native.ShapeGetMeshMaterialCount(meshShape) == 2,
                "attached mesh exposes both per-face material slots");
            using var material = native.DefaultSurfaceMaterial();
            material["friction"] = 0.2f;
            material["user_material_id"] = 101L;
            native.ShapeSetMeshMaterial(meshShape, material, 0);
            material["friction"] = 0.8f;
            material["user_material_id"] = 202L;
            native.ShapeSetMeshMaterial(meshShape, material, 1);
            using var first = native.ShapeGetMeshSurfaceMaterial(meshShape, 0);
            using var second = native.ShapeGetMeshSurfaceMaterial(meshShape, 1);
            context.Check("per-face material slots keep independent friction and IDs",
                Near(first["friction"].AsSingle(), 0.2f) && Near(second["friction"].AsSingle(), 0.8f) &&
                first["user_material_id"].AsInt64() == 101 && second["user_material_id"].AsInt64() == 202);

            using var filter = native.DefaultQueryFilter();
            Vector3 leftOrigin = new(-0.65f, 3, -0.25f), rightOrigin = new(0.35f, 3, -0.25f);
            Vector3 down = Vector3.Down * 6;
            using var left = native.WorldCastRayClosest(world, leftOrigin, down, filter);
            using var right = native.WorldCastRayClosest(world, rightOrigin, down, filter);
            int leftFace = left["triangle_index"].AsInt32(), rightFace = right["triangle_index"].AsInt32();
            context.Check("rays on different mesh faces return distinct triangle and material IDs",
                MeshHitMatches(left, meshShape, 101) && MeshHitMatches(right, meshShape, 202) &&
                leftFace >= 0 && rightFace >= 0 && leftFace != rightFace);
            material["user_material_id"] = 303L;
            native.ShapeSetMeshMaterial(meshShape, material, 1);
            using var leftAfter = native.WorldCastRayClosest(world, leftOrigin, down, filter);
            using var rightAfter = native.WorldCastRayClosest(world, rightOrigin, down, filter);
            context.Check("editing one material slot changes only its face payload and keeps triangle identity",
                MeshHitMatches(leftAfter, meshShape, 101) && MeshHitMatches(rightAfter, meshShape, 303) &&
                leftAfter["triangle_index"].AsInt32() == leftFace && rightAfter["triangle_index"].AsInt32() == rightFace);
        }
        finally
        {
            native.DestroyBody(body);
            native.DestroyMesh(mesh);
        }
    }

    private static bool MeshHitMatches(Dictionary hit, long shape, long material) =>
        hit["hit"].AsBool() && hit["shape_id"].AsInt64() == shape && hit["user_material_id"].AsInt64() == material;

    public static void CheckMoverExclusions(EgpTestContext context, PhysicsDirectSpaceState3D space, Rid floor)
    {
        Vector3 high = new(5, 3, 2);
        Vector3 overlapping = new(5, -0.2f, 2);
        Vector3 first = Vector3.Up * 0.5f, second = Vector3.Up * 1.5f;
        var exclude = new Godot.Collections.Array<Rid> { floor };
        float withFloor = Box3DPhysics.CastMover(space, high, first, second, 0.4f, Vector3.Down * 6);
        float withoutFloor = Box3DPhysics.CastMover(space, high, first, second, 0.4f, Vector3.Down * 6, exclude: exclude);
        context.Check("mover sweep hits the floor and becomes unobstructed with its RID excluded",
            withFloor is > 0.1f and < 0.9f && Near(withoutFloor, 1f));

        var planes = Box3DPhysics.CollideMover(space, overlapping, first, second, 0.4f, maxPlanes: 1);
        var excluded = Box3DPhysics.CollideMover(space, overlapping, first, second, 0.4f, exclude: exclude);
        context.Check("mover excludes the floor from overlap planes", excluded.Count == 0);
        context.Require(planes.Count == 1, "mover returns one overlap plane under the requested cap");
        using var plane = planes[0];
        Vector3 normal = plane["normal"].AsVector3();
        float offset = plane["offset"].AsSingle();
        context.Check("overlap plane carries the floor RID and a finite upward normal",
            plane["rid"].AsRid() == floor && normal.IsFinite() && normal.Dot(Vector3.Up) > 0.98f && float.IsFinite(offset));
        using var solved = Box3DPhysics.SolveMoverPlanes(space, new Vector3(1, -1, 0), planes);
        Vector3 delta = solved["delta"].AsVector3(), clipped = solved["clipped_delta"].AsVector3();
        context.Check("mover solve satisfies the reported plane and preserves tangent motion",
            delta.IsFinite() && delta.Dot(normal) >= offset - 0.02f && Near(delta.X, 1f) &&
            clipped.IsFinite() && clipped.Dot(normal) >= -0.02f && Near(clipped.X, 1f));

        using var wall = new Dictionary { ["normal"] = Vector3.Right, ["offset"] = 0.2f, ["clip_velocity"] = true };
        planes.Add(wall);
        using var corner = Box3DPhysics.SolveMoverPlanes(space, new Vector3(-1, -1, 1), planes);
        Vector3 cornerDelta = corner["delta"].AsVector3(), cornerVelocity = corner["clipped_delta"].AsVector3();
        context.Check("two-plane mover solve resolves both constraints and preserves motion along the corner",
            cornerDelta.IsFinite() && cornerDelta.X >= 0.18f && cornerDelta.Dot(normal) >= offset - 0.02f &&
            cornerVelocity.IsFinite() && cornerVelocity.X >= -0.02f && cornerVelocity.Dot(normal) >= -0.02f &&
            Near(cornerDelta.Z, 1f) && Near(cornerVelocity.Z, 1f));
    }

    private static void CheckMalformedCompound(EgpTestContext context, Box3DNative native, byte[] original)
    {
        context.Require(original.Length > 8, "baked compound bytes include a complete header");
        long shortHandle = native.CompoundFromBytes(original[..8]);
        long invalidHeader = native.ValidateCompound(new byte[original.Length]);
        context.Check("compound loaders reject a short and a zeroed header", shortHandle == 0 && invalidHeader == 0);
        if (shortHandle != 0) native.DestroyCompound(shortHandle);
        if (invalidHeader != 0) native.DestroyCompound(invalidHeader);
    }

    private static void CheckMalformedTree(EgpTestContext context, Box3DDynamicTree tree, int proxy, string validPath)
    {
        string badPath = validPath + ".invalid";
        Aabb previous = tree.GetRootBounds();
        try
        {
            File.WriteAllBytes(badPath, [0, 1, 2, 3]);
            context.Check("tree loading rejects missing and truncated files without losing live state",
                !tree.Load(badPath + ".missing") && !tree.Load(badPath) &&
                tree.Validate() && tree.GetRootBounds() == previous && tree.GetUserData(proxy) == 22);
        }
        finally
        {
            File.Delete(badPath);
        }
    }

    private static void CheckMalformedReplay(EgpTestContext context, Box3DNative native, byte[] original, string validPath)
    {
        context.Require(original.Length > 8, "replay bytes include a complete header");
        byte[] shortHeader = original[..8];
        byte[] wrongMagic = (byte[])original.Clone();
        wrongMagic[0] ^= 0xff;
        context.Check("replay validation rejects a truncated header and wrong magic",
            !native.ValidateReplay(shortHeader) && !native.ValidateReplay(wrongMagic));
        using var player = new Box3DReplayPlayer();
        context.Check("replay player stays invalid after a malformed create",
            !player.Create(wrongMagic) && !player.IsValid);
        try
        {
            context.Check("the same player accepts and advances a valid recording after rejection",
                player.Create(original) && player.IsValid && player.StepFrame() && player.GetFrame() == 1);
        }
        finally
        {
            player.Destroy();
        }

        string badPath = validPath + ".invalid";
        long invalid = 0, missing = 0;
        try
        {
            File.WriteAllBytes(badPath, wrongMagic);
            invalid = native.LoadRecordingFromFile(badPath);
            missing = native.LoadRecordingFromFile(badPath + ".missing");
            context.Check("recording file loader rejects wrong magic and missing files", invalid == 0 && missing == 0);
        }
        finally
        {
            if (invalid != 0) native.DestroyRecording(invalid);
            if (missing != 0) native.DestroyRecording(missing);
            File.Delete(badPath);
        }
    }
}
