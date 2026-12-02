#nullable enable
using Godot;

namespace Egp.Demo;

public partial class EgpDemo
{
    private static readonly Color Ink = new("101d23");
    private static readonly Color DeepTeal = new("263d43");
    private static readonly Color Concrete = new("4d6162");
    private static readonly Color Amber = new("ffbf5e");
    private static readonly Color Mint = new("79edba");
    private static readonly Color Pale = new("e4f3ed");

    private readonly MeshInstance3D[] _relayLights = new MeshInstance3D[RelayCount];
    private readonly MeshInstance3D[] _relayRings = new MeshInstance3D[RelayCount];
    private MeshInstance3D _padRing = null!;
    private StandardMaterial3D _activeLight = null!;
    private StandardMaterial3D _readyLight = null!;
    private StandardMaterial3D _idleLight = null!;
    private static readonly Vector3 ViewOffset = new(0, 11.5f, 15.5f);

    private void BuildWorld()
    {
        var environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Color,
            BackgroundColor = new Color("17252c"),
            AmbientLightSource = Godot.Environment.AmbientSource.Color,
            AmbientLightColor = new Color("abc8cb"),
            AmbientLightEnergy = 0.7f,
            FogEnabled = true,
            FogLightColor = new Color("244049"),
            FogDensity = 0.0075f,
        };
        AddChild(new WorldEnvironment { Environment = environment });
        AddChild(new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-51, -30, 0),
            LightColor = new Color("ffdab6"),
            LightEnergy = 1.9f,
            ShadowEnabled = true,
        });

        _activeLight = Material(Amber, true);
        _readyLight = Material(Mint, true);
        _idleLight = Material(new Color("52797c"));
        var asphalt = Material(DeepTeal);
        var edging = Material(Concrete);
        var dark = Material(Ink);
        var metal = Material(new Color("365257"));
        var guide = Material(new Color("b5b593"));

        Block(Vector3Size(66, 1, 66), new Vector3(0, -0.5f, 0), asphalt);
        Block(Vector3Size(66, 1.1f, 0.55f), new Vector3(0, 0.55f, -32), edging);
        Block(Vector3Size(66, 1.1f, 0.55f), new Vector3(0, 0.55f, 32), edging);
        Block(Vector3Size(0.55f, 1.1f, 65), new Vector3(-32, 0.55f, 0), edging);
        Block(Vector3Size(0.55f, 1.1f, 65), new Vector3(32, 0.55f, 0), edging);
        for (int index = -30; index <= 30; index += 5)
        {
            Box(this, Vector3Size(0.018f, 0.011f, 63), new Vector3(index, 0.006f, 0), dark);
            Box(this, Vector3Size(63, 0.011f, 0.018f), new Vector3(0, 0.006f, index), dark);
            Box(this, Vector3Size(0.14f, 0.015f, 0.66f), new Vector3(index, 0.015f, 30.7f), guide);
            Box(this, Vector3Size(0.14f, 0.015f, 0.66f), new Vector3(index, 0.015f, -30.7f), guide);
        }

        _padRing = Ring(Pad, 3.2f, _idleLight);
        for (int i = -2; i <= 2; i++)
            Box(this, Vector3Size(0.25f, 0.016f, 1.1f), Pad + new Vector3(i * 0.55f, 0.03f, 2.05f), guide);
        WorldLabel("LANDING PAD", Pad + new Vector3(0, 0.17f, 4.3f), Pale, 47);
        Block(Vector3Size(1.4f, 1.4f, 3.0f), Pad + new Vector3(4.4f, 0.7f, 0), metal);
        Box(this, Vector3Size(1.44f, 0.11f, 3.05f), Pad + new Vector3(4.4f, 1.32f, 0), _activeLight);

        for (int i = 0; i < RelayCount; i++)
        {
            Vector3 site = RelaySites[i];
            _relayRings[i] = Ring(site, ContactRange, _idleLight);
            Vector3 mast = site + new Vector3(0, 0, -2.65f);
            Block(Vector3Size(1.55f, 0.48f, 1.2f), mast + Vector3.Up * 0.24f, metal);
            Box(this, Vector3Size(0.4f, 3.0f, 0.4f), mast + Vector3.Up * 1.65f, metal);
            Box(this, Vector3Size(1.75f, 0.19f, 0.7f), mast + Vector3.Up * 2.89f, edging);
            _relayLights[i] = Box(this, Vector3Size(0.65f, 0.43f, 0.55f), mast + Vector3.Up * 3.38f, _idleLight);
            WorldLabel($"0{i + 1}  {RelayNames[i].ToUpperInvariant()}", mast + Vector3.Up * 4.15f, Pale, 48);
        }

        Vector3[] shelters = [new(-24, 0, -5), new(25, 0, 11), new(8, 0, -25), new(-25, 0, 23)];
        for (int i = 0; i < shelters.Length; i++)
        {
            Vector3 site = shelters[i];
            Block(Vector3Size(4.2f, 2.8f, 5.5f), site + Vector3.Up * 1.4f, metal);
            Box(this, Vector3Size(4.6f, 0.2f, 5.8f), site + Vector3.Up * 2.9f, edging);
            Box(this, Vector3Size(2.95f, 0.09f, 0.22f), site + new Vector3(0, 1.78f, 2.81f), _idleLight);
        }

        _rover = new CharacterBody3D { Name = "Rover", FloorSnapLength = 0.32f };
        _rover.AddChild(new CollisionShape3D
        {
            Position = Vector3.Up * 0.66f,
            Shape = new CapsuleShape3D { Radius = 0.61f, Height = 1.28f },
        });
        AddChild(_rover);
        _roverModel = new Node3D { Name = "RoverModel" };
        _rover.AddChild(_roverModel);
        BuildRover(_roverModel, dark, metal);
        _camera = new Camera3D { Name = "SurveyCamera", Current = true, Fov = 54, Far = 175 };
        AddChild(_camera);
    }

    private void BuildRover(Node3D root, Material rubber, Material metal)
    {
        var body = Material(new Color("d69b49"));
        var glass = Material(new Color("3f6268"));
        Box(root, Vector3Size(1.35f, 0.35f, 2.15f), new Vector3(0, 0.49f, 0), metal);
        Box(root, Vector3Size(1.18f, 0.5f, 1.67f), new Vector3(0, 0.78f, -0.12f), body);
        Box(root, Vector3Size(0.9f, 0.3f, 0.84f), new Vector3(0, 1.15f, -0.27f), glass);
        Box(root, Vector3Size(0.72f, 0.22f, 0.74f), new Vector3(0, 0.82f, 0.73f), metal);
        Box(root, Vector3Size(0.065f, 0.53f, 0.065f), new Vector3(0.36f, 1.42f, 0.61f), metal);
        Box(root, Vector3Size(0.15f, 0.12f, 0.15f), new Vector3(0.36f, 1.74f, 0.61f), _readyLight);
        foreach (float side in new[] { -1f, 1f })
        {
            Box(root, Vector3Size(0.24f, 0.16f, 0.12f), new Vector3(side * 0.43f, 0.74f, -1), _activeLight);
            foreach (float depth in new[] { -0.63f, 0.65f })
            {
                var wheel = new MeshInstance3D
                {
                    Mesh = new CylinderMesh { TopRadius = 0.35f, BottomRadius = 0.35f, Height = 0.29f, RadialSegments = 12 },
                    Position = new Vector3(side * 0.7f, 0.35f, depth),
                    RotationDegrees = new Vector3(0, 0, 90),
                    MaterialOverride = rubber,
                };
                root.AddChild(wheel);
            }
        }
    }

    private void UpdateWorldMarkers()
    {
        for (int i = 0; i < RelayCount; i++)
        {
            Material status = _relays[i].GetComponent<Relay>().Recovered ? _readyLight : i == Run.Recovered ? _activeLight : _idleLight;
            _relayLights[i].MaterialOverride = status;
            _relayRings[i].MaterialOverride = status;
        }
        _padRing.MaterialOverride = Run.Complete ? _readyLight : Run.Recovered == RelayCount ? _activeLight : _idleLight;
    }

    private void SnapCamera()
    {
        _camera.Position = _rover.Position + ViewOffset;
        _camera.LookAt(_rover.Position + new Vector3(0, 0.15f, -4));
    }

    private void TrackRover(float delta)
    {
        _camera.Position = _camera.Position.Lerp(_rover.Position + ViewOffset, 1f - Mathf.Exp(-5f * delta));
        _camera.LookAt(_camera.Position - ViewOffset + new Vector3(0, 0.15f, -4));
    }

    private void Block(Vector3 size, Vector3 at, Material material)
    {
        var body = new StaticBody3D { Position = at };
        body.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
        Box(body, size, Vector3.Zero, material);
        AddChild(body);
    }

    private static MeshInstance3D Box(Node3D parent, Vector3 size, Vector3 at, Material material)
    {
        var mesh = new MeshInstance3D { Mesh = new BoxMesh { Size = size }, Position = at, MaterialOverride = material };
        parent.AddChild(mesh);
        return mesh;
    }

    private MeshInstance3D Ring(Vector3 site, float radius, Material material)
    {
        var ring = new MeshInstance3D
        {
            Mesh = new TorusMesh { InnerRadius = radius - 0.055f, OuterRadius = radius, Rings = 30, RingSegments = 8 },
            Position = site + Vector3.Up * 0.045f,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(ring);
        return ring;
    }

    private void WorldLabel(string text, Vector3 at, Color color, int size)
    {
        AddChild(new Label3D
        {
            Text = text,
            Position = at,
            Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
            Modulate = color,
            OutlineModulate = Ink,
            OutlineSize = 10,
            FontSize = size,
            PixelSize = 0.009f,
            NoDepthTest = true,
        });
    }

    private static StandardMaterial3D Material(Color color, bool luminous = false) => new()
    {
        AlbedoColor = color,
        Roughness = 0.85f,
        EmissionEnabled = luminous,
        Emission = color,
        EmissionEnergyMultiplier = 0.4f,
    };

    private static Vector3 Vector3Size(float x, float y, float z) => new(x, y, z);
}
