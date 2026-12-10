using System;
using System.Text.Json;
using Godot;

public partial class ShapeOrder : Node
{
    private const int ShapeCount = 128;
    private const float Spacing = 40.0f;
    private const int RemoveIndex = 63;
    private Rid space, body, shape;
    private int passed, failed, frames;
    private string phase = "setup";
    private bool finished;

    private void Check(string label, bool condition, object? detail = null)
    {
        if (condition) passed++; else failed++;
        GD.Print("SHAPE_ORDER_CHECK " + JsonSerializer.Serialize(new { label, passed = condition, detail }));
    }

    public override void _Ready()
    {
        try
        {
            // Which physics servers are active: the checks below prove Box2D's behaviour only when it is Box2D's server that answers.
            GD.Print("SHAPE_ORDER_SERVER " + JsonSerializer.Serialize(new { physics2d = PhysicsServer2D.Singleton.GetClass(), physics3d = PhysicsServer3D.Singleton.GetClass() }));
            space = PhysicsServer2D.SpaceCreate();
            PhysicsServer2D.SpaceSetActive(space, true);
            body = PhysicsServer2D.BodyCreate();
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Static);
            PhysicsServer2D.BodySetSpace(body, space);
            shape = PhysicsServer2D.CircleShapeCreate();
            PhysicsServer2D.ShapeSetData(shape, 5.0f);
            PhysicsServer2D.BodyAddShape(body, shape, Transform2D.Identity);
            GD.Print("SHAPE_ORDER_PHASE initial-attached");
        }
        catch (Exception error) { Unexpected(error); }
    }

    private void Hit(int position, int expectedIndex, string label)
    {
        var direct = PhysicsServer2D.SpaceGetDirectState(space);
        if (direct is null) { Check(label, false, "direct-space-state-unavailable"); return; }
        using var query = new PhysicsPointQueryParameters2D
        {
            Position = new Vector2(position * Spacing, 0),
            CollideWithBodies = true,
            CollideWithAreas = false,
        };
        var results = direct.IntersectPoint(query, 4);
        if (expectedIndex < 0) { Check(label, results.Count == 0, new { hits = results.Count }); return; }
        int actual = results.Count == 1 ? results[0]["shape"].AsInt32() : -1;
        bool sameBody = results.Count == 1 && results[0]["rid"].AsRid() == body;
        Check(label, results.Count == 1 && sameBody && actual == expectedIndex,
            new { hits = results.Count, expectedIndex, actualIndex = actual, bodyMatches = sameBody });
    }

    public override void _PhysicsProcess(double delta)
    {
        if (finished || ++frames < 3) return;
        frames = 0;
        try
        {
            switch (phase)
            {
                case "setup":
                    Check("initial-body-space", PhysicsServer2D.BodyGetSpace(body) == space);
                    Check("initial-shape-count", PhysicsServer2D.BodyGetShapeCount(body) == 1);
                    Hit(0, 0, "initial-centre");
                    for (int index = 1; index < ShapeCount; index++)
                        PhysicsServer2D.BodyAddShape(body, shape, new Transform2D(0, new Vector2(index * Spacing, 0)));
                    phase = "growth";
                    GD.Print("SHAPE_ORDER_PHASE grown-attached");
                    break;
                case "growth":
                    Check("grown-shape-count", PhysicsServer2D.BodyGetShapeCount(body) == ShapeCount);
                    for (int index = 0; index < ShapeCount; index++) Hit(index, index, $"growth-centre-{index:D3}");
                    PhysicsServer2D.BodyRemoveShape(body, RemoveIndex);
                    phase = "removal";
                    GD.Print("SHAPE_ORDER_PHASE middle-removed");
                    break;
                case "removal":
                    Check("removed-shape-count", PhysicsServer2D.BodyGetShapeCount(body) == ShapeCount - 1);
                    for (int index = 0; index < ShapeCount; index++)
                    {
                        int expected = index < RemoveIndex ? index : index - 1;
                        if (index == RemoveIndex) expected = -1;
                        Hit(index, expected, $"remove-centre-{index:D3}");
                    }
                    Check("body-remains-attached", PhysicsServer2D.BodyGetSpace(body) == space);
                    Cleanup();
                    phase = "cleanup";
                    GD.Print("SHAPE_ORDER_PHASE freed-body-shape-space");
                    break;
                case "cleanup": Finish(); break;
            }
        }
        catch (Exception error) { Unexpected(error); }
    }

    private void Cleanup()
    {
        if (body.IsValid) { PhysicsServer2D.FreeRid(body); body = default; }
        if (shape.IsValid) { PhysicsServer2D.FreeRid(shape); shape = default; }
        if (space.IsValid) { PhysicsServer2D.FreeRid(space); space = default; }
    }

    private void Unexpected(Exception error)
    {
        Check("unexpected-managed-exception", false, error.ToString());
        Cleanup();
        Finish();
    }

    private void Finish()
    {
        finished = true;
        GD.Print("SHAPE_ORDER_RESULT " + JsonSerializer.Serialize(new { passed, failed, total = passed + failed, physicsFramesAfterFree = phase == "cleanup" ? 3 : 0 }));
        GetTree().Quit(failed == 0 ? 0 : 1);
    }
}
