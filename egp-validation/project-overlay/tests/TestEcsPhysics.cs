using Friflo.Engine.ECS;
using Gde.JoltLN;
using Godot;

public struct ReadinessMotion2D : IComponent
{
    public Vector2 Velocity;
    public Vector2 Position;
    public bool HitWall;
}

public struct ReadinessMotion3D : IComponent
{
    public Vector3 Velocity;
    public Vector3 Position;
    public bool HitWall;
}

public partial class TestEcsPhysics : Node
{
    private readonly EntityStore _store = new();
    private CharacterBody2D _body2D = null!;
    private CharacterBody3D _body3D = null!;
    private Entity _entity2D;
    private Entity _entity3D;
    private int _tick;
    private int _checks;
    private int _failures;
    private float _contactX2D;
    private float _contactX3D;

    public override void _Ready()
    {
        SetPhysicsProcess(false);
        Check("Jolt 2D is active", Engine.HasSingleton("JoltPhysicsServer2D"));
        Check("Jolt 3D is active", Engine.HasSingleton("JoltPhysicsServer3D"));
        if (_failures > 0)
        {
            Finish();
            return;
        }

        JoltLNEcsSimulationChecks.Run2D(Check);
        JoltLNEcsSimulationChecks.Run3D(Check);

        var wall2D = new StaticBody2D { Position = new Vector2(60, 0) };
        wall2D.AddChild(new CollisionShape2D { Shape = new RectangleShape2D { Size = new Vector2(10, 100) } });
        AddChild(wall2D);
        _body2D = new CharacterBody2D();
        _body2D.AddChild(new CollisionShape2D { Shape = new RectangleShape2D { Size = new Vector2(20, 20) } });
        AddChild(_body2D);

        var wall3D = new StaticBody3D { Position = new Vector3(3, 0, 0) };
        wall3D.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = new Vector3(0.5f, 5, 5) } });
        AddChild(wall3D);
        _body3D = new CharacterBody3D();
        _body3D.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = Vector3.One * 0.5f } });
        AddChild(_body3D);

        _entity2D = _store.CreateEntity(new ReadinessMotion2D { Velocity = new Vector2(120, 0) });
        _entity3D = _store.CreateEntity(new ReadinessMotion3D { Velocity = new Vector3(6, 0, 0) });
        SetPhysicsProcess(true);
    }

    public override void _PhysicsProcess(double delta)
    {
        ref ReadinessMotion2D motion2D = ref _entity2D.GetComponent<ReadinessMotion2D>();
        ref ReadinessMotion3D motion3D = ref _entity3D.GetComponent<ReadinessMotion3D>();
        using var hit2D = _body2D.MoveAndCollide(motion2D.Velocity * (float)delta);
        using var hit3D = _body3D.MoveAndCollide(motion3D.Velocity * (float)delta);
        motion2D.Position = _body2D.GlobalPosition;
        motion3D.Position = _body3D.GlobalPosition;
        motion2D.HitWall |= hit2D != null && hit2D.GetCollider() is StaticBody2D;
        motion3D.HitWall |= hit3D != null && hit3D.GetCollider() is StaticBody3D;

        _tick++;
        if (_tick == 40)
        {
            _contactX2D = motion2D.Position.X;
            _contactX3D = motion3D.Position.X;
            Check("Jolt 2D collision stopped ECS-driven motion at the wall",
                motion2D.HitWall && _contactX2D is >= 43 and <= 45);
            Check("Jolt 3D collision stopped ECS-driven motion at the wall",
                motion3D.HitWall && _contactX3D is >= 2.4f and <= 2.5f);
            motion2D.Velocity = new Vector2(-120, 0);
            motion3D.Velocity = new Vector3(-6, 0, 0);
        }
        else if (_tick == 55)
        {
            float elapsed = 15 * (float)delta;
            Check("Jolt 2D moved away and wrote the new position into ECS",
                Mathf.Abs(motion2D.Position.X - (_contactX2D - 120 * elapsed)) < 0.1f);
            Check("Jolt 3D moved away and wrote the new position into ECS",
                Mathf.Abs(motion3D.Position.X - (_contactX3D - 6 * elapsed)) < 0.01f);
            Finish();
        }
    }

    private void Check(string description, bool passed)
    {
        _checks++;
        if (!passed)
        {
            _failures++;
        }
        GD.Print((passed ? "PASS " : "FAIL ") + description);
    }

    private void Finish()
    {
        SetPhysicsProcess(false);
        GD.Print($"[ecs-physics] {_checks - _failures}/{_checks} passed");
        GetTree().Quit(_failures == 0 ? 0 : 1);
    }
}
