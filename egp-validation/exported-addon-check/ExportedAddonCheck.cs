// Exported-game check of the eight EGP addons. The eight addon rows ran on candidate r1 (Linux and Windows,
// debug and release: 8 of 8; control 0 of 8). The opt-in loopback case for the two bridges ("-- --loopback")
// is NOT YET COMPILED OR RUN. See README.md.
//
// Exported-game check of the eight EGP addons. Every addon call below is copied from an existing
// fixture; the comment above each block names the file and lines (paths under
// egp-validation/project-overlay/tests unless another root is given), so a compile error can be traced.
// The namespaces follow tests/gameplay_libraries/GameplayLibraries.cs lines 1-7: the generated classes
// (Gde.Generated) are used for FastNoise2, Glaze and LimboAI, and Gde.* names are written in full where
// a hand-written wrapper of the same name exists.
//
// No socket is opened anywhere, and nothing needs a rendering device: no mesh, material, camera,
// viewport texture or shader is created, so the game runs with --headless.
#nullable enable
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.BoxLN;
using Gde.Friflo;
using Gde.FrifloLN;
using Gde.Generated;
using Gde.LimboAI;
using Godot;
using GodotLiteNet;
using LiteEntitySystem;
using Codec = Gde.OpusCodec;
using Dictionary = Godot.Collections.Dictionary;

public struct ExportCheckCounter : IComponent
{
    public long Count;
}

public partial class ExportedAddonCheck : Node3D
{
    private const float Step = 1f / 60;
    private const int Seed = 1337;

    private enum ProbeId { Pose = 1 }

    // tests/socket_free_network_contracts/SocketFreeNetworkContracts.cs lines 18-22.
    private sealed class PoseProbe(EntityParams parameters) : EntityLogic(parameters)
    {
        public SyncVar<Transform3D> Pose;
    }

    private string _mode = "debug";
    private string _platform = "linux";
    private int _passed;
    private int _agentCalls;

    public override async void _Ready()
    {
        _mode = OS.HasFeature("release") ? "release" : "debug";
        _platform = OS.HasFeature("windows") ? "windows" : "linux";
        GD.Print($"ADDON-CHECK start mode={_mode} platform={_platform}");

        // Watchdog: a hung row must not hang the gate.
        GetTree().CreateTimer(60).Timeout += () =>
        {
            GD.Print($"EXPORTED ADDON CHECK: {_passed} of 8 mode={_mode} timeout=60s");
            GetTree().Quit(1);
        };

        try
        {
            await Row("box2d", "Box2DPhysicsServer2D", () => Task.FromResult(Box2D()));
            await Row("box3d", "Box3DPhysicsServer3D", Box3D);
            await Row("fastnoise2", "FastNoise2Generator", () => Task.FromResult(FastNoise2()));
            await Row("friflo_ecs", "FrifloEcsHost", FrifloEcs);
            await Row("glaze", "GlazeJSON", () => Task.FromResult(Glaze()));
            await Row("limboai", "LimboHSM", () => Task.FromResult(LimboAI()));
            await Row("litenet", "LiteNetTransportBridge", LiteNet);
            await Row("opus", "OpusCodec", () => Task.FromResult(Opus()));

            // The two bridges. BoxLN is C# source compiled into this game; Friflo-LiteNet is an assembly.
            // A BoxLN or Friflo-LiteNet session binds UDP, so by default these lines prove presence only.
            GD.Print($"BRIDGE boxln_compat COMPILED {typeof(BoxLNSession).FullName}");
            GD.Print($"BRIDGE friflo_ln_compat LOADED {typeof(FrifloNetSession).Assembly.GetName().Version}");

            // Opt-in: "-- --loopback" also runs each bridge as a host and a client in this one process,
            // bound to the loopback addresses only, on a port the system picks.
            bool loopback = OS.GetCmdlineUserArgs().Contains("--loopback");
            int bridges = 0;
            if (loopback)
            {
                if (await Bridge("boxln_compat", BoxLNLoopback)) bridges++;
                if (await Bridge("friflo_ln_compat", FrifloLiteNetLoopback)) bridges++;
            }

            string bridgePart = loopback ? $" bridges {bridges} of 2" : "";
            GD.Print($"EXPORTED ADDON CHECK: {_passed} of 8{bridgePart} mode={_mode}");
            GetTree().Quit(_passed == 8 && (!loopback || bridges == 2) ? 0 : 1);
        }
        catch (Exception error)
        {
            GD.Print($"EXPORTED ADDON CHECK: {_passed} of 8 mode={_mode} exception={error.GetType().Name}");
            GD.PrintErr(error.ToString());
            GetTree().Quit(1);
        }
    }

    /// One addon: the load proof, then the behaviour. Prints exactly one ADDON line and never throws.
    private async Task Row(string name, string className, Func<Task<string>> behaviour)
    {
        try
        {
            string? failure = LoadProof(name, className);
            if (failure != null)
            {
                GD.Print($"ADDON {name} FAIL {failure}");
                return;
            }
            string value = await behaviour();
            if (value.StartsWith("FAIL ", StringComparison.Ordinal))
            {
                GD.Print($"ADDON {name} {value}");
                return;
            }
            _passed++;
            GD.Print($"ADDON {name} OK {value}");
        }
        catch (Exception error)
        {
            GD.Print($"ADDON {name} FAIL exception {error.GetType().Name}: {error.Message}");
        }
    }

    /// Null when all three parts hold: the extension is loaded, its class exists, and the descriptor in
    /// the pack has exactly the debug and the release library key of this platform, the one of this mode
    /// naming a native of this mode. Loading comes first, so that the control tests it.
    /// Descriptor layout as written by egp-gde/xmake/install.py (line 57 and the lines after it).
    private string? LoadProof(string name, string className)
    {
        string descriptor = $"res://addons/gde_{name}/bin/gde_{name}.gdextension";
        if (!GDExtensionManager.IsExtensionLoaded(descriptor))
            return "extension not loaded";
        if (!ClassDB.ClassExists(className))
            return "class missing " + className;
        var config = new ConfigFile();
        if (config.Load(descriptor) != Error.Ok)
            return "descriptor missing " + descriptor;
        string[] keys = config.GetSectionKeys("libraries");
        string expectedKey = $"{_platform}.{_mode}.x86_64";
        string[] bothKeys = [$"{_platform}.debug.x86_64", $"{_platform}.release.x86_64"];
        if (!keys.Order().SequenceEqual(bothKeys))
            return $"descriptor key [{string.Join(",", keys)}] expected {string.Join(",", bothKeys)}";
        string library = config.GetValue("libraries", expectedKey).AsString();
        if (!library.Contains($".template_{_mode}.", StringComparison.Ordinal))
            return "descriptor library is not a " + _mode + " native: " + library;
        return null;
    }

    private static string Fail(string what) => "FAIL " + what;

    /// One bridge in the loopback case. Prints exactly one "BRIDGE <name> OK|FAIL" line and never throws.
    private async Task<bool> Bridge(string name, Func<Task<string>> behaviour)
    {
        try
        {
            string value = await behaviour();
            bool ok = !value.StartsWith("FAIL ", StringComparison.Ordinal);
            GD.Print(ok ? $"BRIDGE {name} OK {value}" : $"BRIDGE {name} {value}");
            return ok;
        }
        catch (Exception error)
        {
            GD.Print($"BRIDGE {name} FAIL exception {error.GetType().Name}: {error.Message}");
            return false;
        }
    }

    // ---- BoxLN bridge on loopback: a host and a client session in this process; the client connects and
    // receives one entity the host adds.
    // tests/TestBoxLN.cs lines 106-107 (two sessions from one types function), 149 (Connected), 174-180
    // (Host(0, loopbackOnly: true), BoundPort, Join("127.0.0.1", port)), 214 (Update each frame), 362-363
    // (Dispose). With loopbackOnly the host binds 127.0.0.1 and ::1 only, and a client that joins a loopback
    // address binds loopback only (egp-gde/gde-boxln-compat/csharp/BoxLNSession.cs lines 84-94 and 117-122).
    private async Task<string> BoxLNLoopback()
    {
        static EntityTypesMap Types() =>
            new EntityTypesMap<ProbeId>().Register(ProbeId.Pose, parameters => new PoseProbe(parameters));

        using var server = new BoxLNSession(Types);
        using var client = new BoxLNSession(Types);
        bool connected = false, joined = false;
        client.Connected += () => connected = true;
        server.PlayerJoined += _ => joined = true;

        if (server.Host(0, loopbackOnly: true) != Error.Ok || server.BoundPort <= 0)
            return Fail("host did not bind a loopback port");
        if (client.Join("127.0.0.1", server.BoundPort) != Error.Ok)
            return Fail("client could not start joining 127.0.0.1");

        var pose = new Transform3D(Basis.Identity, new Vector3(3, -7, 0.5f));
        PoseProbe? replica = null;
        bool added = false, subscribed = false;
        for (int frame = 0; frame < 600 && replica?.Pose.Value != pose; frame++)
        {
            server.Update();
            client.Update();
            if (connected && !subscribed && client.Client != null)
            {
                client.Client.GetEntities<PoseProbe>().SubscribeToConstructed(entity => replica = entity, callOnExisting: true);
                subscribed = true;
            }
            if (joined && !added && server.Server != null)
            {
                server.Server.AddEntity<PoseProbe>(entity => entity.Pose.Value = pose);
                added = true;
            }
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
        }

        bool replicated = replica?.Pose.Value == pose;
        string value = $"connected={(connected ? 1 : 0)} joined={(joined ? 1 : 0)} replica={(replicated ? 1 : 0)}";
        return connected && joined && replicated ? value : Fail(value + "; expected connected=1 joined=1 replica=1");
    }

    // ---- Friflo-LiteNet bridge on loopback: a host session publishes one ECS entity with four bytes of
    // state; a client session in the same process joins and receives it as a replica in its own store.
    // tests/TestEcsLiteNet.cs lines 31-34 (two session nodes), 37 (ReplicaSpawned), 43-44
    // (Host(store, 0, loopbackOnly: true), ListenPort), 49-50 (CreateEntity, Publish), 53-54
    // (Join(store, "127.0.0.1", port)), 76-79 (what the client must receive).
    private async Task<string> FrifloLiteNetLoopback()
    {
        var hostStore = new EntityStore();
        var clientStore = new EntityStore();
        var host = new FrifloNetSession { Name = "ExportCheckHost" };
        var client = new FrifloNetSession { Name = "ExportCheckClient" };
        AddChild(host);
        AddChild(client);
        try
        {
            byte[] state = { 75, 0, 0, 0 };
            long spawnedId = 0;
            bool spawned = false, sameState = false, inClientStore = false;
            client.ReplicaSpawned += (id, replica, owner, received) =>
            {
                spawned = true;
                spawnedId = id;
                sameState = received.Span.SequenceEqual(state);
                inClientStore = replica.Store == clientStore;
            };

            if (host.Host(hostStore, 0, loopbackOnly: true) != Error.Ok || host.ListenPort <= 0)
                return Fail("host did not listen on a loopback port");
            Entity original = hostStore.CreateEntity(new ExportCheckCounter { Count = 75 });
            long id = host.Publish(original, state);
            if (id <= 0) return Fail("host could not publish the entity");
            if (client.Join(clientStore, "127.0.0.1", host.ListenPort) != Error.Ok)
                return Fail("client could not start joining 127.0.0.1");

            for (int frame = 0; frame < 600 && !spawned; frame++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            bool ok = spawned && spawnedId == id && sameState && inClientStore;
            string value = $"replica={(spawned ? 1 : 0)} state={(sameState ? 1 : 0)}";
            return ok ? value : Fail($"{value} id {(spawnedId == id ? "same" : "differs")}, client store {inClientStore}");
        }
        finally
        {
            client.QueueFree();
            host.QueueFree();
        }
    }

    // ---- Box2D: one raw world, a circle moving at 60 units per second for one second.
    // tests/box2d_solver/TestBox2DSolver.cs lines 50-60 (World), 63-66 (Advance), 68-78 (Circle), 97 and 100
    // (BodySetLinearVelocity, BodyGetPosition).
    private string Box2D()
    {
        using var api = new Gde.Box2DNative();
        long world = api.WorldCreate();
        if (!api.WorldIsValid(world)) return Fail("world not created");
        try
        {
            api.WorldSetGravity(world, Vector2.Zero);
            api.WorldEnableSleeping(world, false);
            var bodyDef = api.DefaultBodyDef();
            bodyDef["position"] = Vector2.Zero;
            bodyDef["type"] = (int)Gde.Box2DNative.BodyType.Dynamic;
            long body = api.BodyCreate(world, bodyDef);
            var circle = new Dictionary { ["center"] = Vector2.Zero, ["radius"] = 10f };
            if (!api.ShapeIsValid(api.ShapeCreateCircle(body, api.DefaultShapeDef(), circle)))
                return Fail("circle not attached");
            api.BodySetLinearVelocity(body, new Vector2(60, 0));
            for (int i = 0; i < 60; i++) api.WorldStep(world, Step);
            Vector2 position = api.BodyGetPosition(body);
            // Tolerance: 0.01 on x, 0.001 on y.
            if (Mathf.Abs(position.X - 60f) > 0.01f || Mathf.Abs(position.Y) > 0.001f)
                return Fail($"position {position.X:F4},{position.Y:F4} expected 60,0");
            return $"x={position.X:F2}";
        }
        finally { api.WorldDestroy(world); }
    }

    // ---- Box3D: the body rule and the area rule, through ordinary scene nodes and the active server.
    // Rules: egp-gde/gde-box3d/README.md, "Collision layers and masks". Only engine node classes are used
    // (StaticBody3D, RigidBody3D, Area3D, CollisionShape3D); no mesh is created.
    private async Task<string> Box3D()
    {
        // tests/TestBox3DLevel.cs line 17 checks the same fact through Box3DPhysics.IsAvailable.
        if (!Engine.HasSingleton("Box3DPhysicsServer3D"))
            return Fail("Box3D is not the active 3D physics server");

        var nodes = new List<Node>();
        T Add<T>(T body, Shape3D shape, Vector3 position, uint layer, uint mask) where T : CollisionObject3D
        {
            body.CollisionLayer = layer;
            body.CollisionMask = mask;
            body.Position = position;
            body.AddChild(new CollisionShape3D { Shape = shape });
            AddChild(body);
            nodes.Add(body);
            return body;
        }

        try
        {
            // Body rule. The floor is on layer 1 with an empty mask.
            Add(new StaticBody3D(), new BoxShape3D { Size = new Vector3(20, 1, 20) }, new Vector3(0, -0.5f, 0), 1, 0);
            var rests = Add(new RigidBody3D(), new SphereShape3D { Radius = 0.5f }, new Vector3(-3, 2, 0), 2, 1);
            var falls = Add(new RigidBody3D(), new SphereShape3D { Radius = 0.5f }, new Vector3(3, 2, 0), 0, 0);

            // Area rule, well above the floor. The area is on layer 4 with mask 2. Static bodies are valid
            // visitors: Box3D's sensor pass queries the static, kinematic and dynamic trees alike
            // (egp-gde/gde-box3d/box3d/src/sensor.c lines 219-224), runs for every enabled sensor on every step
            // (lines 195-203: only a disabled body or a shape without sensor events is skipped), and the server
            // turns sensor events on for every shape (src/bodies/box3d_collision_object_3d.cpp line 13).
            var area = Add(new Area3D { Monitoring = true }, new BoxShape3D { Size = new Vector3(4, 2, 2) },
                new Vector3(0, 10, 0), 4, 2);
            var inMask = Add(new StaticBody3D(), new SphereShape3D { Radius = 0.25f }, new Vector3(-1, 10, 0), 2, 0);
            var notInMask = Add(new StaticBody3D(), new SphereShape3D { Radius = 0.25f }, new Vector3(1, 10, 0), 4, 4);

            for (int frame = 0; frame < 90; frame++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            float restY = rests.GlobalPosition.Y, fallY = falls.GlobalPosition.Y;
            bool resting = restY > 0.4f && restY < 0.6f;
            bool fallen = fallY < -1f;
            var overlapping = area.GetOverlappingBodies();
            bool seesInMask = overlapping.Contains(inMask);
            bool seesNotInMask = overlapping.Contains(notInMask);
            string value = $"rests={(resting ? 1 : 0)} falls={(fallen ? 1 : 0)} area={(seesInMask ? 1 : 0)}/{(seesNotInMask ? 1 : 0)}";
            return resting && fallen && seesInMask && !seesNotInMask
                ? value
                : Fail($"{value} (rest y {restY:F3}, fall y {fallY:F3}); expected rests=1 falls=1 area=1/0");
        }
        finally
        {
            foreach (Node node in nodes) node.QueueFree();
        }
    }

    // ---- FastNoise2: one simplex grid at a fixed seed.
    // tests/gameplay_libraries/GameplayLibraries.cs lines 297-312 (constructor, CreateBasic, SampleGrid2d)
    // and line 346 (GetSimdLevel).
    private string FastNoise2()
    {
#if EGP_OPTIONAL_FASTNOISE2
        var noise = new FastNoise2Generator();
        using var native = noise.Native;
        if (noise.CreateBasic((long)FastNoise2Generator.Enums.BasicType.SIMPLEX, Seed, 0.035) != (long)Error.Ok)
            return Fail("create_basic refused simplex");
        float[] grid = noise.SampleGrid2d(16, 16, 4, 7, 1, 1, Seed);
        float[] again = noise.SampleGrid2d(16, 16, 4, 7, 1, 1, Seed);
        float[] other = noise.SampleGrid2d(16, 16, 4, 7, 1, 1, Seed + 1);
        if (grid.Length != 256 || !grid.All(float.IsFinite)) return Fail("grid is not 256 finite values");
        if (!grid.SequenceEqual(again)) return Fail("the same seed gave a different grid");
        if (grid.SequenceEqual(other)) return Fail("another seed gave the same grid");
        if (!(grid.Max() > grid.Min())) return Fail("the grid is flat");
        string simd = noise.GetSimdLevel();
        if (string.IsNullOrWhiteSpace(simd)) return Fail("no SIMD level reported");
        // Tolerance when comparing two runs: 0.001 on the sum.
        return $"sum={grid.Sum(value => (double)value):F3} simd={simd}";
#else
        return Fail("built without EGP_OPTIONAL_FASTNOISE2");
#endif
    }

    // ---- Friflo ECS: the native host drives one managed update per physics tick.
    // tests/friflo_ecs/FrifloWorldFixture.cs lines 28-53 (world, PhysicsTick, native host node) and
    // 134-138 (get_tick_count). Nothing after its line 53 is used: no FrifloNetSession, no Host or Join.
    private async Task<string> FrifloEcs()
    {
        var world = new FrifloEcsWorld { Name = "ExportCheckWorld" };
        var entity = world.Store.CreateEntity(new ExportCheckCounter());
        int events = 0;
        long priorTick = -1;
        bool ordered = true;
        void Tick(double delta, long tick)
        {
            ordered &= double.IsFinite(delta) && delta > 0 && (priorTick < 0 || tick == priorTick + 1);
            priorTick = tick;
            entity.GetComponent<ExportCheckCounter>().Count++;
            events++;
        }

        world.PhysicsTick += Tick;
        AddChild(world);
        try
        {
            for (int frame = 0; frame < 90 && events < 10; frame++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            var host = world.GetNodeOrNull<Node>("FrifloEcsHost");
            if (host is null || !host.IsClass("FrifloEcsHost")) return Fail("the world has no native host node");
            long nativeTicks;
            using (Variant ticks = host.Call("get_tick_count")) nativeTicks = ticks.AsInt64();
            long updates = entity.GetComponent<ExportCheckCounter>().Count;
            // The number of ticks depends on timing; what must hold is that the three counts agree.
            bool agree = events >= 10 && ordered && nativeTicks == events && updates == events;
            return agree ? "ticks_match=1" : Fail($"events {events}, native ticks {nativeTicks}, updates {updates}, ordered {ordered}");
        }
        finally
        {
            world.PhysicsTick -= Tick;
            world.QueueFree();
        }
    }

    // ---- Glaze: JSON and BEVE round trips of 16 records, and one malformed input.
    // tests/gameplay_libraries/GameplayLibraries.cs lines 245-287 (GlazeJSON instance, Parse, Stringify,
    // Validate, GetLastError). BEVE: egp-validation/tests/quality_addons/ui_data/GlazeBomCases.cs line 25
    // and egp-gde/gde-glaze/csharp/GlazeBEVE.cs lines 9 and 16 (static Encode and Decode in namespace Gde).
    private string Glaze()
    {
#if EGP_OPTIONAL_GLAZE
        var json = new GlazeJSON();
        using var native = json.Native;
        const string invalid = "{\"incomplete\":";
        using Variant rejected = json.Parse(invalid);
        if (rejected.VariantType != Variant.Type.Nil || json.GetLastError().Length == 0 || json.Validate(invalid) == (long)Error.Ok)
            return Fail("malformed JSON was accepted");

        const int count = 16;
        var rows = new Godot.Collections.Array();
        for (int i = 0; i < count; i++)
            rows.Add(new Dictionary { ["id"] = i, ["score"] = 100 - i, ["active"] = i % 2 == 0, ["marker"] = "雪\t\"" });
        using Variant rowsValue = rows;

        bool Same(Variant decoded)
        {
            var actual = decoded.AsGodotArray();
            if (actual.Count != count) return false;
            for (int i = 0; i < count; i++)
            {
                var row = actual[i].AsGodotDictionary();
                if (row["id"].AsInt32() != i || row["score"].AsInt32() != 100 - i ||
                    row["active"].AsBool() != (i % 2 == 0) || row["marker"].AsString() != "雪\t\"")
                    return false;
            }
            return true;
        }

        string compact = json.Stringify(rowsValue);
        using Variant fromJson = json.Parse(compact);
        if (!Same(fromJson) || json.Validate(compact) != (long)Error.Ok) return Fail("JSON round trip differs");
        byte[] beve = Gde.GlazeBEVE.Encode(rowsValue);
        using Variant fromBeve = Gde.GlazeBEVE.Decode(beve);
        if (beve.Length == 0 || !Same(fromBeve)) return Fail("BEVE round trip differs");
        return $"json={compact.Length} beve={beve.Length}";
#else
        return Fail("built without EGP_OPTIONAL_GLAZE");
#endif
    }

    // ---- LimboAI: a tree that is RUNNING on the first manual tick and SUCCESS on the second.
    // tests/TestLimboAI.cs lines 58 (LimboUtility), 83-104 (tree), 111-128 (BTPlayer, manual updates),
    // 212-216 (the method the tree calls).
    private string LimboAI()
    {
        if (!Engine.HasSingleton("LimboUtility") ||
            LimboBindings.GetUtility().GetStatusName((long)BT.Enums.Status.SUCCESS) != "SUCCESS")
            return Fail("LimboUtility does not name the SUCCESS status");

        var tree = new BehaviorTree();
        using var treeNative = tree.Native;
        var selectorResource = new BTSelector();
        using var selectorNative = selectorResource.Native;
        var sequenceResource = new BTSequence();
        using var sequenceNative = sequenceResource.Native;
        var fail = new BTFail();
        using var failNative = fail.Native;
        var wait = new BTWaitTicks { NumTicks = 1 };
        using var waitNative = wait.Native;
        var target = new BBNode();
        using var targetNative = target.Native;
        new BBParam(target.Native).SetSavedValue(new NodePath("."));
        var call = new BTCallMethod { Node = target, Method = nameof(RecordAiTick), ResultVar = "agent_result" };
        using var callNative = call.Native;

        var selector = new BTTask(selectorNative);
        var sequence = new BTTask(sequenceNative);
        sequence.AddChild(wait);
        sequence.AddChild(call);
        selector.AddChild(fail);
        selector.AddChild(sequence);
        tree.SetRootTask(selector);

        var player = new BTPlayer { AgentNode = new NodePath(".."), UpdateMode = (long)BTPlayer.Enums.UpdateMode.MANUAL };
        var node = (Node)player.Native;
        try
        {
            player.SetSceneRootHint(this);
            player.SetBehaviorTree(tree);
            var updates = new List<long>();
            player.OnUpdated(updates.Add);
            AddChild(node);
            player.Update(0.016);
            player.Update(0.016);
            bool ok = updates.Count == 2 && updates[0] == (long)BT.Enums.Status.RUNNING &&
                updates[1] == (long)BT.Enums.Status.SUCCESS && _agentCalls == 1;
            return ok ? "ticks=2 status=SUCCESS" : Fail($"updates [{string.Join(",", updates)}], agent calls {_agentCalls}");
        }
        finally { node.Free(); }
    }

    public long RecordAiTick()
    {
        _agentCalls++;
        return 23;
    }

    // ---- LiteNet: the native bridge class, and an entity session that has both roles in one process.
    // tests/socket_free_network_contracts/SocketFreeNetworkContracts.cs lines 110-124 (native bridge) and
    // 237-250 (StartDirectLocal). No socket: StartDirectLocal connects a server and a client entity manager
    // in memory, and the fixture asserts session.NetManager == null, which is asserted here too. The
    // transport bridge is only asked to reject bad input; it is never started, and its local port stays 0.
    private async Task<string> LiteNet()
    {
        if (!ClassDB.CanInstantiate(NativeLiteNetTransport.ClassName)) return Fail("native bridge cannot be instantiated");
        using Variant instance = ClassDB.Instantiate(NativeLiteNetTransport.ClassName);
        var bridge = (Node)instance.AsGodotObject()!;
        int port;
        try
        {
            using Variant invalid = bridge.Call("bind_transport", default(Callable));
            if (invalid.AsInt32() != (int)Error.InvalidParameter) return Fail("native bridge accepted an invalid callable");
            using Variant localPort = bridge.Call("get_local_port");
            port = localPort.AsInt32();
            if (port != 0) return Fail("native bridge reports a bound port " + port);
        }
        finally { bridge.Free(); }

        var session = new LiteEntitySessionNode();
        AddChild(session);
        try
        {
            var types = new EntityTypesMap<ProbeId>().Register(ProbeId.Pose, parameters => new PoseProbe(parameters));
            var direct = session.StartDirectLocal(types);
            bool roles = session.IsRunning && session.IsServer && session.IsClient && session.NetManager == null;
            PoseProbe? replica = null;
            direct.Client.GetEntities<PoseProbe>().SubscribeToConstructed(entity => replica = entity, callOnExisting: true);
            var pose = new Transform3D(Basis.Identity, new Vector3(-4, 12, 0.125f));
            direct.Server.AddEntity<PoseProbe>(entity => entity.Pose.Value = pose);
            for (int frame = 0; frame < 180 && replica?.Pose.Value != pose; frame++)
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            bool replicated = replica?.Pose.Value == pose;
            bool noUdp = session.NetManager == null;
            string value = $"direct={(roles ? 1 : 0)} replica={(replicated ? 1 : 0)} udp={(noUdp ? 0 : 1)}";
            return roles && replicated && noUdp ? value : Fail(value + "; expected direct=1 replica=1 udp=0");
        }
        finally
        {
            session.Stop();
            session.QueueFree();
        }
    }

    // ---- Opus: eight 20 ms frames of a 220 Hz sine at 48 kHz, mono, encoded and decoded.
    // tests/gameplay_libraries/GameplayLibraries.cs lines 155-184 (Setup, EncodeFloat, DecodeFloat,
    // PacketSamples); tests/TestOpus.cs line 26 (ErrorString).
    private string Opus()
    {
        const int rate = 48000, channels = 1, frameSize = 960, frames = 8;
        if (Codec.ErrorString(-4) != "corrupted stream") return Fail("libopus error text differs");
        using var encoder = new Gde.OpusEncoderStream();
        using var decoder = new Gde.OpusDecoderStream();
        encoder.Setup(rate, channels, Gde.OpusApplication.Audio, frameSize);
        decoder.Setup(rate, channels);
        encoder.Bitrate = 64000;
        encoder.Vbr = false;
        var pcm = new float[frameSize];
        int packets = 0, samples = 0;
        bool signal = false;
        for (int frame = 0; frame < frames; frame++)
        {
            for (int sample = 0; sample < frameSize; sample++)
                pcm[sample] = (float)(0.45 * Math.Sin(Math.Tau * 220 * (frame * frameSize + sample) / (double)rate));
            byte[] packet = encoder.EncodeFloat(pcm);
            if (packet.Length == 0) return Fail($"frame {frame} gave an empty packet");
            if (Codec.PacketSamples(packet, rate) != frameSize) return Fail($"frame {frame} packet is not 960 samples");
            float[] decoded = decoder.DecodeFloat(packet);
            if (decoded.Length != frameSize || !decoded.All(float.IsFinite)) return Fail($"frame {frame} did not decode to 960 finite samples");
            signal |= decoded.Any(value => Math.Abs(value) > 0.05f);
            packets++;
            samples += decoded.Length;
        }
        return signal ? $"packets={packets} samples={samples}" : Fail("decoded audio is silent");
    }
}
