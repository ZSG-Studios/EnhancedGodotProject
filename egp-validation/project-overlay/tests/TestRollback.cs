#nullable enable

using Gde.JoltLN;
using Godot;

// In-engine check of the Jolt Physics 2D snapshot path. Phase 1 lets the engine step normally for 60 physics
// frames, records where the body ends up, restores the snapshot taken at the start, and lets the
// engine run the same 60 frames again. Phase 2 restores once more and resimulates manually through
// the shim, which must land on the same place. Phase 3 checks that a restore is refused, leaving the
// world as it is, while the space no longer holds the objects the snapshot was taken from.
public partial class TestRollback : Node2D
{
    private const int RunFrames = 60;
    private static float Step => 1f / Engine.PhysicsTicksPerSecond;
    private Rid _space, _body, _ground, _groundShape, _shape;
    private Rid _spawn, _spawnShape, _extraShape, _otherSpace;
    private JoltLNRollbackApi? _api;
    private byte[] _image0 = [], _imageNow = [];
    private Vector2 _start, _afterFirst, _spawnAt = new(400, -80);
    private JoltLNRollback2D _ring = null!;
    private int _phase, _frames, _fails;
    private GodotObject _server = null!;

    public override void _Ready()
    {
        _api = JoltLNRollbackApi.GetInstance();
        if (_api == null || !_api.IsAvailable)
        {
            Fail("rollback API not available (Jolt Physics 2D must run on the main thread)");
            return;
        }
        _server = Engine.GetSingleton("JoltPhysicsServer2D");
        _space = GetWorld2D().Space;

        _ground = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(_ground, PhysicsServer2D.BodyMode.Static);
        _groundShape = PhysicsServer2D.RectangleShapeCreate();
        PhysicsServer2D.ShapeSetData(_groundShape, new Vector2(200, 20));
        PhysicsServer2D.BodyAddShape(_ground, _groundShape);
        PhysicsServer2D.BodySetSpace(_ground, _space);

        _body = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(_body, PhysicsServer2D.BodyMode.Rigid);
        _shape = PhysicsServer2D.RectangleShapeCreate();
        PhysicsServer2D.ShapeSetData(_shape, new Vector2(20, 20));
        PhysicsServer2D.BodyAddShape(_body, _shape);
        PhysicsServer2D.BodySetSpace(_body, _space);
        _start = new Vector2(15, -80);
        PhysicsServer2D.BodySetState(_body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, _start));
        _server.Call("body_set_user_data", _body, "the test body");

        _ring = new JoltLNRollback2D(_api, _space, 8);
    }

    public override void _PhysicsProcess(double delta)
    {
        if (_api == null || _phase >= 9)
        {
            return;
        }
        _frames++;
        switch (_phase)
        {
            case 0: // one engine step so contacts and move events exist, then capture
                _image0 = _api.SpaceSnapshot(_space);
                _ring.Capture(1);
                Check("snapshot is non-empty", _image0.Length > 0);
                GD.Print("[rollback] snapshot bytes: ", _image0.Length, " start ", Pos(), " vel ", Vel());
                Check("ring captured tick 1", _ring.HasTick(1) && _ring.Count == 1);
                _phase = 1; _frames = 0;
                break;
            case 1: // engine steps the world
                if (_frames == RunFrames)
                {
                    _afterFirst = Pos();
                    GD.Print("[rollback] after 60 engine frames: ", _afterFirst, " vel ", Vel());
                    Check("body fell during the first run", _afterFirst.DistanceTo(_start) > 5f);
                    _phase = 2;
                }
                break;
            case 2: // back to the start
                Check("restore returns true", _api.SpaceRestore(_space, _image0));
                Check("body user data is still readable after restore", (string)_server.Call("body_get_user_data", _body) == "the test body");
                _phase = 3; _frames = 0;
                break;
            case 3: // engine runs the same 60 frames again; the first frame shows the body back at the start
                if (_frames == 1)
                {
                    Vector2 firstFrame = Pos();
                    GD.Print("[rollback] first frame after restore: ", firstFrame);
                    Check("body is falling again from the start", firstFrame.DistanceTo(_start) < 5f);
                }
                if (_frames == RunFrames)
                {
                    Vector2 second = Pos();
                    GD.Print("[rollback] after second run: ", second, " diff ", second.DistanceTo(_afterFirst));
                    Check("second run lands where the first did", second.DistanceTo(_afterFirst) < 0.05f);
                    _phase = 4;
                }
                break;
            case 4: // restore, then resimulate the same frames by hand through the shim
                Check("shim restore to tick 1", _ring.Restore(1));
                uint seen = 0;
                Check("shim resimulate runs", _ring.Resimulate(1, 1 + (uint)RunFrames, Step, tick => seen = tick));
                Check("resimulate callback saw the last tick", seen == 1 + (uint)RunFrames);
                Vector2 after = Pos();
                GD.Print("[rollback] after manual resimulate of 60 ticks: ", after, " diff vs first run ", after.DistanceTo(_afterFirst));
                Check("manual resimulation lands in the same place (sub-tick timing may differ slightly)", after.DistanceTo(_afterFirst) < 2f);
                Check("ring holds the newest 8 ticks only", _ring.HasTick(1 + (uint)RunFrames) && _ring.Count == 8 && !_ring.HasTick(30));
                Check("ring bytes held > 0", _ring.BytesHeld > 0);
                _imageNow = _api.SpaceSnapshot(_space);
                _phase = 5;
                break;
            case 5: // the space changes after the snapshot was taken
            {
                Vector2 before = Pos();
                (_spawn, _spawnShape) = MakeBody(_spawnAt);
                Check("restore is refused after a body was spawned", !_api.SpaceRestore(_space, _imageNow));
                Check("the refused restore left the body where it was", Pos().DistanceTo(before) < 1e-6f);
                Check("the spawned body is still there", Pos(_spawn).DistanceTo(_spawnAt) < 1e-6f);
                _extraShape = PhysicsServer2D.RectangleShapeCreate();
                PhysicsServer2D.ShapeSetData(_extraShape, new Vector2(5, 5));
                PhysicsServer2D.BodyAddShape(_body, _extraShape);
                Check("restore is refused after a shape was added", !_api.SpaceRestore(_space, _imageNow));
                PhysicsServer2D.BodyRemoveShape(_body, 1);
                // Body first, then its shape, in the same frame: the usual order. The body is only deleted at
                // the next physics frame, so a shape freed before then must take itself out of the body.
                PhysicsServer2D.FreeRid(_spawn);
                PhysicsServer2D.FreeRid(_spawnShape);
                PhysicsServer2D.FreeRid(_extraShape);
                _phase = 6;
                break;
            }
            case 6: // next frame: the freed objects have left the world, so the space is as it was
                if (_frames < 2)
                {
                    break;
                }
                Check("restore works again once the space holds the same objects", _api.SpaceRestore(_space, _imageNow));
                _otherSpace = PhysicsServer2D.SpaceCreate();
                Check("restore into another space is refused", !_api.SpaceRestore(_otherSpace, _imageNow));
                Check("restore of bytes that are not a snapshot is refused", RejectsMalformedImage(_api));
                Vector2 beforeRebuild = Pos();
                PhysicsServer2D.BodySetShapeTransform(_body, 0, new Transform2D(0, new Vector2(30, 0)));
                Check("rebuilding an existing shape with the same RID refuses the stale image", !_api.SpaceRestore(_space, _imageNow));
                Check("refusing a rebuilt shape leaves its body in place", Pos().DistanceTo(beforeRebuild) < 1e-6f);
                _phase = 9;
                Cleanup();
                GD.Print(_fails == 0 ? "[rollback] ALL PASSED" : "[rollback] " + _fails + " FAILED");
                GetTree().Quit(_fails);
                break;
        }
    }

    private (Rid body, Rid shape) MakeBody(Vector2 at)
    {
        Rid body = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
        Rid shape = PhysicsServer2D.RectangleShapeCreate();
        PhysicsServer2D.ShapeSetData(shape, new Vector2(20, 20));
        PhysicsServer2D.BodyAddShape(body, shape);
        PhysicsServer2D.BodySetSpace(body, _space);
        PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, at));
        return (body, shape);
    }

    private Vector2 Pos() => Pos(_body);

    private static Vector2 Pos(Rid body) => PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D().Origin;
    private Vector2 Vel() => PhysicsServer2D.BodyGetState(_body, PhysicsServer2D.BodyState.LinearVelocity).AsVector2();

    private bool RejectsMalformedImage(JoltLNRollbackApi api)
    {
        // The engine reports malformed bytes as an error. Silence only this deliberate call.
        bool printErrors = Engine.PrintErrorMessages;
        try
        {
            Engine.PrintErrorMessages = false;
            return !api.SpaceRestore(_space, [1, 2, 3, 4, 5, 6, 7, 8]);
        }
        finally
        {
            Engine.PrintErrorMessages = printErrors;
        }
    }

    private void Cleanup()
    {
        PhysicsServer2D.BodySetSpace(_body, new Rid());
        PhysicsServer2D.BodySetSpace(_ground, new Rid());
        PhysicsServer2D.FreeRid(_body);
        PhysicsServer2D.FreeRid(_ground);
        PhysicsServer2D.FreeRid(_shape);
        PhysicsServer2D.FreeRid(_groundShape);
        PhysicsServer2D.FreeRid(_otherSpace);
    }

    private void Check(string name, bool ok)
    {
        if (!ok)
        {
            _fails++;
        }
        GD.Print((ok ? "PASS " : "FAIL ") + name);
    }

    private void Fail(string why)
    {
        GD.Print("FAIL ", why);
        GetTree().Quit(1);
    }
}
