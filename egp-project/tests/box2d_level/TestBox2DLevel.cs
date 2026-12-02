#nullable enable
using Godot;
using Gde;
using Gde.Tests;
using System;
using System.Collections.Generic;

public partial class TestBox2DLevel : Node2D
{
    private const float Unit = Box2DLevelCases.ArenaUnit;
    private Box2DNative? _arena;
    private long _world;
    private byte[] _initial = System.Array.Empty<byte>();
    private readonly List<(long Body, bool Circle)> _bodies = new();
    private Label? _status;
    private bool _paused;

    public override void _Ready()
    {
        if (DisplayServer.GetName() != "headless")
        {
            _status = new Label { Position = new Vector2(22, 18), Text = "Box2D test level\nRunning assertions…" };
            _status.AddThemeFontSizeOverride("font_size", 20);
            AddChild(_status);
        }

        EgpTestHarness.RunReplicated(this, "box2d-level", async context =>
        {
            await context.NextFrame();
            context.Require(ClassDB.ClassExists("Box2DNative") && Box2DRollbackApi.GetInstance()?.IsAvailable == true,
                "the native bindings and the active Box2D physics server must be installed");
            int failed = 0, checks = 0;
            void Record(string label, bool passed)
            {
                checks++;
                if (!passed) failed++;
                if (_status != null && !passed) _status.Text = $"Box2D failure\n{label}";
                context.Check(label, passed);
            }

            var tests = new Box2DLevelCases(Record);
            ulong trace = tests.Run(context.Seed);
            GD.Print($"[box2d-level] seed={context.Seed} stress={trace:x16}");
            if (_status != null && failed == 0)
            {
                OpenArena();
                _status.Text = $"Box2D test level  ·  {checks}/{checks} assertions passed\nSpace pause  ·  R restore snapshot  ·  Click apply impulse";
            }
            return $"box2d-v1;checks={checks};failed={failed};stress={trace:x16}";
        });
    }

    private void OpenArena()
    {
        _arena = new Box2DNative();
        _world = _arena.WorldCreate();
        if (!_arena.WorldIsValid(_world)) return;
        _arena.WorldSetGravity(_world, new Vector2(0, 8) * Unit);
        Box2DLevelCases.PolygonBody(_arena, _world, new Vector2(0, 7) * Unit, new Vector2(10, 0.35f) * Unit, false);
        foreach (float wall in new[] { -10f, 10f })
            Box2DLevelCases.PolygonBody(_arena, _world, new Vector2(wall, 3) * Unit, new Vector2(0.3f, 4f) * Unit, false);
        for (int i = 0; i < 28; i++)
        {
            Vector2 at = new Vector2(-8.5f + i % 14 * 1.3f, 1 + i / 14 * 1.4f) * Unit;
            bool circle = (i & 1) != 0;
            long body = circle ? Box2DLevelCases.CircleBody(_arena, _world, at, 0.45f * Unit).Body
                : Box2DLevelCases.PolygonBody(_arena, _world, at, new Vector2(0.4f, 0.4f) * Unit, true).Body;
            _bodies.Add((body, circle));
        }
        _initial = _arena.WorldGetSnapshot(_world);
    }

    public override void _PhysicsProcess(double delta)
    {
        if (_arena == null || _world == 0) return;
        if (!_paused) _arena.WorldStep(_world, Box2DLevelCases.Step);
        QueueRedraw();
    }

    public override void _UnhandledInput(InputEvent input)
    {
        if (_arena == null || _world == 0) return;
        if (input is InputEventKey { Pressed: true, Echo: false } key)
        {
            if (key.Keycode == Key.Space) _paused = !_paused;
            if (key.Keycode == Key.R && !_arena.WorldRestoreFromSnapshot(_world, _initial))
                GD.PushError("The interactive Box2D arena could not restore its initial snapshot.");
        }
        if (input is InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left } mouse)
        {
            Vector2 worldPoint = (mouse.Position - ArenaOrigin) / ArenaScale;
            long nearest = 0;
            float distance = 2.5f;
            foreach ((long body, _) in _bodies)
            {
                float candidate = (_arena.BodyGetPosition(body) / Unit).DistanceTo(worldPoint);
                if (candidate >= distance) continue;
                distance = candidate;
                nearest = body;
            }
            if (nearest != 0)
                _arena.BodyApplyLinearImpulseToCenter(nearest, Vector2.Up * (4 * Unit * _arena.BodyGetMass(nearest)));
        }
    }

    private float ArenaScale => MathF.Min(GetViewportRect().Size.X / 24, GetViewportRect().Size.Y / 11);
    private Vector2 ArenaOrigin => new(GetViewportRect().Size.X / 2, GetViewportRect().Size.Y * 0.25f);

    public override void _Draw()
    {
        if (_arena == null || _world == 0) return;
        float scale = ArenaScale;
        Vector2 origin = ArenaOrigin;
        DrawRect(GetViewportRect(), new Color("#111a27"));
        DrawLine(origin + new Vector2(-10, 6.65f) * scale, origin + new Vector2(10, 6.65f) * scale,
            new Color("#91a6c2"), 5, true);
        DrawLine(origin + new Vector2(-10, 0) * scale, origin + new Vector2(-10, 7) * scale,
            new Color("#5a728f"), 3, true);
        DrawLine(origin + new Vector2(10, 0) * scale, origin + new Vector2(10, 7) * scale,
            new Color("#5a728f"), 3, true);
        foreach ((long body, bool circle) in _bodies)
        {
            Vector2 center = origin + _arena.BodyGetPosition(body) / Unit * scale;
            float angle = _arena.BodyGetRotation(body);
            if (circle)
            {
                DrawCircle(center, 0.45f * scale, new Color("#59ccbd"), true, -1, true);
                DrawLine(center, center + Vector2.Right.Rotated(angle) * (0.4f * scale), new Color("#223b46"), 2, true);
            }
            else
            {
                DrawSetTransform(center, angle);
                DrawRect(new Rect2(-0.4f * scale, -0.4f * scale, 0.8f * scale, 0.8f * scale), new Color("#e9ad66"));
                DrawSetTransform(Vector2.Zero);
            }
        }
    }

    public override void _ExitTree()
    {
        if (_arena == null) return;
        if (_world != 0) _arena.WorldDestroy(_world);
        _arena.Dispose();
        _arena = null;
    }
}
