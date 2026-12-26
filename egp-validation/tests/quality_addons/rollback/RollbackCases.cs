using System;
using Gde.JoltLN;
using Godot;

namespace QualityAddons;

public static class RollbackCases
{
    public static void Run(Action<string, bool> check)
    {
        var api = JoltLNRollbackApi.GetInstance() ?? throw new InvalidOperationException("The live Jolt Physics 2D rollback API is required.");
        Rid space = PhysicsServer2D.SpaceCreate(), body = PhysicsServer2D.BodyCreate();
        Rid shape = PhysicsServer2D.CircleShapeCreate();
        try
        {
            PhysicsServer2D.SpaceSetActive(space, false);
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
            PhysicsServer2D.BodySetParam(body, PhysicsServer2D.BodyParameter.GravityScale, 0.0f);
            PhysicsServer2D.ShapeSetData(shape, 1.0f);
            PhysicsServer2D.BodyAddShape(body, shape);
            PhysicsServer2D.BodySetSpace(body, space);
            void Pose(float x) => PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform,
                new Transform2D(0, new Vector2(x, x + 5)));
            Vector2 Position() => PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D().Origin;
            void Capture(JoltLNRollback2D ring, uint tick, float x) { Pose(x); ring.Capture(tick); }
            bool Restores(JoltLNRollback2D ring, uint tick, float x)
            {
                try
                {
                    if (!ring.Restore(tick)) return false;
                    Vector2 point = Position();
                    return float.IsFinite(point.X) && float.IsFinite(point.Y) &&
                        point.DistanceSquaredTo(new Vector2(x, x + 5)) < 0.0001f;
                }
                catch (Exception e) { GD.Print("ROLLBACK_EXPECTATION_EXCEPTION " + e.GetType().Name); return false; }
            }
            var sparse = new JoltLNRollback2D(api, space, 4);
            Pose(10); byte[] native10 = api.SpaceSnapshot(space); sparse.Capture(10);
            Pose(120); byte[] native12 = api.SpaceSnapshot(space); sparse.Capture(12);
            check("native10-control", native10.Length > 0 && api.SpaceRestore(space, native10) && Position().X == 10);
            check("native12-control", native12.Length > 0 && api.SpaceRestore(space, native12) && Position().X == 120);
            check("sparse-count-control", sparse.Count == 2 && sparse.BytesHeld > 0);
            check("sparse-boundaries-control", sparse.TryGetOldestTick(out uint oldest) && oldest == 10 && sparse.TryGetNewestTick(out uint newest) && newest == 12);
            check("sparse-labels-control", sparse.HasTick(10) && sparse.HasTick(12));
            check("hole-absent", !sparse.HasTick(11));
            Pose(230);
            check("hole-restore-rejected", !sparse.Restore(11));
            check("hole-world-unchanged", Position().X == 230);
            check("sparse-newest-image", Restores(sparse, 12, 120));
            check("sparse-oldest-control", Restores(sparse, 10, 10));
            var repeated = new JoltLNRollback2D(api, space, 4);
            Capture(repeated, 1, 1); Capture(repeated, 2, 2); Capture(repeated, 3, 3); Capture(repeated, 3, 330);
            check("recapture-count", repeated.Count == 3);
            check("recapture-image", Restores(repeated, 3, 330));
            check("recapture-old-control", Restores(repeated, 1, 1));
            var order = new JoltLNRollback2D(api, space, 4);
            Capture(order, 12, 12); Capture(order, 10, 10); Capture(order, 11, 11);
            check("out-of-order-bounds", order.TryGetOldestTick(out oldest) && oldest == 10 && order.TryGetNewestTick(out newest) && newest == 12);
            check("out-of-order10", Restores(order, 10, 10));
            check("out-of-order11", Restores(order, 11, 11));
            check("out-of-order12", Restores(order, 12, 12));
            var replay = new JoltLNRollback2D(api, space, 8);
            Capture(replay, 20, 20); Capture(replay, 21, 21); Capture(replay, 22, 22);
            check("replay-completes-control", replay.Resimulate(20, 22, 1.0f / 60, tick => Pose(1000 + tick)));
            check("replay-count", replay.Count == 3);
            check("replay21-new-branch", Restores(replay, 21, 1021));
            check("replay22-new-branch", Restores(replay, 22, 1022));
            check("replay-anchor-control", Restores(replay, 20, 20));
            check("short-replay-control", replay.Resimulate(20, 21, 1.0f / 60, tick => Pose(2000 + tick)));
            check("short-replay-discards-future", replay.Count == 2 && !replay.HasTick(22));
            check("short-replay-image", Restores(replay, 21, 2021));
            Pose(500);
            check("reverse-replay-control", !replay.Resimulate(21, 20, 1.0f / 60, _ => throw new Exception()));
            check("reverse-replay-world-control", Position().X == 500);
            var wrap = new JoltLNRollback2D(api, space, 4);
            for (uint tick = 100; tick < 108; tick++) Capture(wrap, tick, tick);
            check("eviction-control", wrap.Count == 4 && !wrap.HasTick(103) && wrap.TryGetOldestTick(out oldest) && oldest == 104);
            check("wrapped-oldest-control", Restores(wrap, 104, 104));
            check("wrapped-newest-control", Restores(wrap, 107, 107));
            Capture(wrap, 105, 1050);
            check("wrapped-recapture-count", wrap.Count == 4 && wrap.HasTick(104));
            check("wrapped-recapture-image", Restores(wrap, 105, 1050));
            wrap.DropBefore(106);
            check("prune-survivors", wrap.Count == 2 && !wrap.HasTick(105) && Restores(wrap, 106, 106) && Restores(wrap, 107, 107));
            wrap.DropBefore(108);
            check("clear-images-control", wrap.Count == 0 && wrap.BytesHeld == 0);
            sparse.DropBefore(13);
            check("sparse-prune-control", sparse.Count == 0 && sparse.BytesHeld == 0);
        }
        finally
        {
            PhysicsServer2D.FreeRid(body);
            PhysicsServer2D.FreeRid(shape);
            PhysicsServer2D.FreeRid(space);
        }
    }
}
