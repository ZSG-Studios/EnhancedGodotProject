#nullable enable

using System;
using System.Diagnostics;
using System.Net;
using System.Reflection;
using System.Threading.Tasks;
using Gde;
using Gde.JoltLN;
using Gde.Tests;
using Godot;
using GodotLiteNet;
using LiteEntitySystem;
using LiteNetLib.Utils;

public partial class SocketFreeNetworkContracts : Node
{
    private enum ProbeId { Pose = 1 }
    private sealed class PoseProbe(EntityParams parameters) : EntityLogic(parameters)
    {
        public SyncVar<Transform3D> Pose;
    }

    private sealed class MathPacket
    {
        public Vector2 Float2 { get; set; }
        public Vector2I Int2 { get; set; }
        public Vector3 Float3 { get; set; }
        public Vector3I Int3 { get; set; }
        public Vector4 Float4 { get; set; }
        public Vector4I Int4 { get; set; }
        public Quaternion Rotation { get; set; }
        public Color Tint { get; set; }
        public Basis Axes { get; set; }
        public Transform2D Pose2D { get; set; }
        public Transform3D Pose3D { get; set; }
    }

    private static EntityTypesMap ProbeTypes() => new EntityTypesMap<ProbeId>()
        .Register(ProbeId.Pose, parameters => new PoseProbe(parameters));

    private bool _embedded;

    public override void _Ready()
    {
        if (!_embedded)
            EgpTestHarness.Run(this, "socket-free-network-contracts", Run);
    }

    // The registered harness-smoke local row owns these socket-free contracts too.
    // Embedding keeps a single result/deadline and suppresses a second harness launch.
    internal static async Task RunEmbedded(Node owner, EgpTestContext context)
    {
        var fixture = new SocketFreeNetworkContracts { _embedded = true };
        owner.AddChild(fixture);
        try
        {
            await fixture.Run(context);
        }
        finally
        {
            fixture.Free();
        }
    }

    private async Task Run(EgpTestContext context)
    {
        context.Require(context.Role == EgpTestRole.Local, "the socket-free fixture runs in the local role");
        CheckTransportGuards(context);
        CheckCodec(context);
        CheckJoltLnState(context);
        CheckJoltLnOwnership(context);
        await CheckDirectSession(context);
    }

    private static void CheckTransportGuards(EgpTestContext context)
    {
        var transport = new LiteNetTransport();
        try
        {
            context.Check("bound server rejects wildcard, broadcast and IPv6 addresses before binding",
                transport.CreateBoundIpv4Server(IPAddress.Any, 0) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Server(IPAddress.Broadcast, 0) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Server(IPAddress.IPv6Loopback, 0) == Error.InvalidParameter);
            context.Check("bound client validates the local and destination addresses independently",
                transport.CreateBoundIpv4Client(IPAddress.Any, IPAddress.Loopback, 12345) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Client(IPAddress.Loopback, IPAddress.Broadcast, 12345) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Client(IPAddress.Loopback, IPAddress.IPv6Loopback, 12345) == Error.InvalidParameter);
            context.Check("all start paths reject invalid ports, client counts and channels before starting",
                transport.CreateServer(-1) == Error.InvalidParameter &&
                transport.CreateLoopbackServer(0, maxClients: 0) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Server(IPAddress.Loopback, 0, channelsCount: 0) == Error.InvalidParameter &&
                transport.CreateClient(" ", 12345) == Error.InvalidParameter &&
                transport.CreateBoundIpv4Client(IPAddress.Loopback, IPAddress.Loopback, 0) == Error.InvalidParameter);
            context.Check("failed validation leaves send unconfigured and the packet queue untouched",
                transport.Send([1], LiteNetTransport.TargetPeerServer) == Error.Unconfigured &&
                transport.GetNextPacket(out int sender, out byte channel, out var mode).Length == 0 &&
                sender == 0 && channel == 0 && mode == LiteNetTransferMode.Reliable);
            transport.DisconnectPeer(LiteNetTransport.TargetPeerServer, force: true);
            transport.Poll();
            transport.Close();
            transport.Close();
            context.Check("closing an unstarted managed transport twice leaves its default state",
                transport.Status == LiteNetConnectionStatus.Disconnected && transport.NetManager == null &&
                transport.AvailablePacketCount == 0 && transport.UniqueId == 0 && !transport.IsServer);
        }
        finally { transport.Free(); }

        context.Require(ClassDB.CanInstantiate(NativeLiteNetTransport.ClassName), "installed native bridge registers with ClassDB");
        using Variant instance = ClassDB.Instantiate(NativeLiteNetTransport.ClassName);
        var bridge = (Node)instance.AsGodotObject()!;
        try
        {
            using Variant invalid = bridge.Call("bind_transport", default(Callable));
            context.Check("native bridge rejects an invalid callable", invalid.AsInt32() == (int)Error.InvalidParameter);
            LiteNetTransport backend = NativeLiteNetTransport.Bind(bridge);
            using Variant invalidChannel = bridge.Call("send", new byte[] { 7 }, LiteNetTransport.TargetPeerServer, -1);
            using Variant closed = bridge.Call("close");
            using Variant port = bridge.Call("get_local_port");
            context.Check("native dispatch rejects a negative channel and stays unbound to a UDP port",
                invalidChannel.AsInt32() == (int)Error.InvalidParameter && port.AsInt32() == 0 && backend.NetManager == null);
        }
        finally { bridge.Free(); }
    }

    private static void CheckCodec(EgpTestContext context)
    {
        var basis = new Basis(Vector3.Up, 0.625f);
        var packet = new MathPacket
        {
            Float2 = new(12.25f, -0.125f), Int2 = new(-19, 313),
            Float3 = new(-11f, 2.5f, 3.75f), Int3 = new(int.MinValue, 72, int.MaxValue),
            Float4 = new(1.125f, -2.5f, 3.25f, 44f), Int4 = new(6, -7, 12, 443),
            Rotation = new(Vector3.Left, 0.9f), Tint = new(0.2f, 0.5f, 0.75f, 0.625f), Axes = basis,
            Pose2D = new(0.375f, new Vector2(-5.5f, 40f)),
            Pose3D = new(basis, new Vector3(0.625f, -24f, 128f))
        };
        var encoder = new NetPacketProcessor();
        var decoder = new NetPacketProcessor();
        GodotLiteNetBootstrap.RegisterGodotPacketTypes(encoder);
        GodotLiteNetBootstrap.RegisterGodotPacketTypes(decoder);
        MathPacket? received = null;
        decoder.SubscribeReusable<MathPacket>(value => received = value);
        var writer = new NetDataWriter();
        encoder.Write(writer, packet);
        var reader = new NetDataReader(writer.CopyData());
        decoder.ReadAllPackets(reader);
        context.Require(received != null && reader.AvailableBytes == 0, "independent codec instances consumed the complete in-memory packet");
        MathPacket decoded = received!;
        context.Check("registered vector serializers preserve all float and signed integer dimensions",
            decoded.Float2 == packet.Float2 && decoded.Int2 == packet.Int2 && decoded.Float3 == packet.Float3 &&
            decoded.Int3 == packet.Int3 && decoded.Float4 == packet.Float4 && decoded.Int4 == packet.Int4);
        context.Check("registered quaternion, color, basis and transform serializers preserve their components",
            decoded.Rotation == packet.Rotation && decoded.Tint == packet.Tint && decoded.Axes == packet.Axes &&
            decoded.Pose2D == packet.Pose2D && decoded.Pose3D == packet.Pose3D);
    }

    private static void CheckJoltLnState(EgpTestContext context)
    {
        var state = new JoltLNBodyState2D
        {
            NetId = 0xF1234567, PosX = -14, PosY = 8, VelX = 1.5f, VelY = -2, AngVel = 1f,
            Rotation = 4 * Mathf.Pi + 0.25f
        };
        JoltLNBodyState wire = state.ToWire();
        context.Check("JoltLN's 2D wire conversion preserves high IDs, axes and unwrapped rotation",
            wire.NetId == state.NetId && wire.RotZ == state.Rotation && wire.RotW == 1f &&
            wire.AngVelZ == 1f && wire.PosZ == 0 && wire.VelZ == 0 &&
            JoltLNBodyState2D.FromWire(wire).Equals(state) && Mathf.IsEqualApprox(JoltLNBodyState2D.WrapAngle(wire.RotZ), 0.25f));
        state.Rotation = Mathf.Pi - 0.0004f;
        JoltLNBodyState2D comparison = state;
        comparison.Rotation = -Mathf.Pi + 0.0004f;
        context.Check("prediction matches across the angle seam and unwraps to the short arc",
            state.Matches(comparison, 0.04f, 1f) &&
            Mathf.Abs(JoltLNBodyState2D.UnwrapAngle(state.Rotation, comparison.Rotation) - state.Rotation - 0.0008f) < 0.00001f);
        comparison.AngVel += 0.06f;
        context.Check("angular velocity outside its prediction tolerance requires correction",
            !state.Matches(comparison, 0.04f, 1f));
    }

    private void CheckJoltLnOwnership(EgpTestContext context)
    {
        using var first = new JoltLNSession(ProbeTypes, tickRate: 47);
        using var second = new JoltLNSession(ProbeTypes, tickRate: 53);
        var driver = new JoltLNPhysicsDriver();
        AddChild(driver);
        Rid space2D = PhysicsServer2D.SpaceCreate(), space3D = PhysicsServer3D.SpaceCreate();
        Rid body = PhysicsServer2D.BodyCreate(), outside = PhysicsServer2D.BodyCreate();
        try
        {
            PhysicsServer2D.SpaceSetActive(space2D, true);
            PhysicsServer3D.SpaceSetActive(space3D, false);
            PhysicsServer2D.BodySetSpace(body, space2D);
            driver.Bind(first, space2D);
            context.Check("binding before a session starts takes over the active 2D space",
                driver.Session == first && driver.Space == space2D && driver.TickRate == 47 && !driver.Is3D &&
                !PhysicsServer2D.SpaceIsActive(space2D) && first.Manager == null && first.BoundPort == 0);
            try { driver.RegisterBody(outside, 1); context.Check("registration rejects a body outside the driver's world", false); }
            catch (ArgumentException error) { context.Check("registration rejects a body outside the driver's world", error.ParamName == "body"); }
            driver.RegisterBody(body, 15);
            driver.UnregisterBody(15);
            context.Check("unregistering before hosting preserves the caller's native body", PhysicsServer2D.BodyGetSpace(body) == space2D);

            var api = JoltLNRollbackApi.GetInstance();
            context.Require(api != null, "live Jolt 2D snapshot API is available");
            var ring = new JoltLNRollback2D(api!, space2D, capacity: 2);
            context.Check("empty rollback ring has no tick boundaries or held bytes",
                !ring.TryGetOldestTick(out _) && !ring.TryGetNewestTick(out _) && ring.BytesHeld == 0);
            ring.Capture(99);
            ring.Capture(100);
            ring.Capture(101);
            context.Check("ring eviction advances the oldest tick and preserves the newest image",
                ring.Count == 2 && ring.TryGetOldestTick(out uint oldest) && oldest == 100 &&
                ring.TryGetNewestTick(out uint newest) && newest == 101 && !ring.Restore(99) && ring.Restore(101));
            int replayedInputs = 0;
            context.Check("missing history refuses replay without consuming input or advancing the snapshot ring",
                !ring.Resimulate(99, 103, 1f / 60, _ => replayedInputs++) && replayedInputs == 0 &&
                ring.Count == 2 && ring.TryGetNewestTick(out uint retained) && retained == 101);
            ring.DropBefore(102);
            context.Check("pruning through the newest tick releases all snapshot storage", ring.Count == 0 && ring.BytesHeld == 0);

            ring.Capture(uint.MaxValue - 1);
            bool printErrors = Engine.PrintErrorMessages;
            bool failedStep;
            try
            {
                // This single call deliberately asks the real Jolt server for an invalid step.
                Engine.PrintErrorMessages = false;
                failedStep = !ring.Resimulate(uint.MaxValue - 1, uint.MaxValue, 0f, _ => { });
            }
            finally
            {
                Engine.PrintErrorMessages = printErrors;
            }
            context.Check("Jolt's refused step does not publish snapshot history",
                failedStep && ring.Count == 1 && !ring.HasTick(uint.MaxValue));
            context.Check("a valid replay reaches the last unsigned tick without wrapping",
                ring.Resimulate(uint.MaxValue - 1, uint.MaxValue, 1f / 60, _ => { }) && ring.HasTick(uint.MaxValue));

            driver.Bind3D(second, space3D);
            context.Check("rebinding restores the old space and keeps the inactive 3D space inactive",
                PhysicsServer2D.SpaceIsActive(space2D) && !PhysicsServer3D.SpaceIsActive(space3D) &&
                driver.Session == second && driver.Space == space3D && driver.TickRate == 53 && driver.Is3D);
            RemoveChild(driver);
            driver.Unbind();
            context.Check("tree exit unbinds the driver without activating an initially inactive space",
                driver.Session == null && !PhysicsServer3D.SpaceIsActive(space3D) && second.Manager == null && second.BoundPort == 0);
        }
        finally
        {
            driver.Unbind();
            driver.Free();
            PhysicsServer2D.FreeRid(outside);
            PhysicsServer2D.FreeRid(body);
            PhysicsServer3D.FreeRid(space3D);
            PhysicsServer2D.FreeRid(space2D);
        }
    }

    private async Task CheckDirectSession(EgpTestContext context)
    {
        var session = new LiteEntitySessionNode();
        AddChild(session);
        try
        {
            var direct = session.StartDirectLocal(ProbeTypes());
            context.Check("DirectLocal provides both roles and uses no UDP manager",
                session.IsRunning && session.IsServer && session.IsClient && session.NetManager == null &&
                session.ServerManager == direct.Server && session.ClientManager == direct.Client &&
                session.ActiveEntityManager == direct.Server && session.ClientPingMs == 0);
            PoseProbe? replica = null;
            direct.Client.GetEntities<PoseProbe>().SubscribeToConstructed(entity => replica = entity, callOnExisting: true);
            var first = new Transform3D(Basis.Identity, new Vector3(-4, 12, 0.125f));
            PoseProbe authority = direct.Server.AddEntity<PoseProbe>(entity => entity.Pose.Value = first);
            await WaitFor(context, () => replica?.Pose.Value == first, "direct client reconstructs the initial Godot transform");
            var next = new Transform3D(new Basis(Vector3.Up, 0.8f), new Vector3(5, -0.25f, 92));
            authority.Pose.Value = next;
            await WaitFor(context, () => replica?.Pose.Value == next, "direct client receives a changed transform");
            if (Array.Exists(OS.GetCmdlineUserArgs(), argument => argument == "--litenet-direct-restart-regression"))
            {
                await CheckEarlyDirectRestart(context, session, direct.Server, direct.Client, authority, replica!);
            }
            else
            {
                authority.Destroy();
                await WaitFor(context, () => replica?.IsDestroyed == true, "direct client sees entity destruction");
                await WaitFor(context, () => direct.Client.EntitiesCount == 0, "the next direct state reclaims the destroyed replica");
                session.StartDirectLocal(ProbeTypes());
            }
            context.Check("direct restart replaces both managers without opening a socket",
                session.ServerManager is { } server && server != direct.Server &&
                session.ClientManager is { } client && client != direct.Client && session.NetManager == null);
            RemoveChild(session);
            session.Stop();
            context.Check("tree exit and repeated Stop clear both roles and their active manager",
                !session.IsRunning && !session.IsServer && !session.IsClient && session.ActiveEntityManager == null &&
                session.NetManager == null && session.ClientPingMs == 0);
        }
        finally { session.Free(); }
    }

    private static async Task CheckEarlyDirectRestart(EgpTestContext context, LiteEntitySessionNode session,
        ServerEntityManager server, ClientEntityManager client, PoseProbe authority, PoseProbe removedReplica)
    {
        EntitySharedReference removedId = removedReplica.SharedReference;
        PoseProbe? liveReplica = null;
        var livePose = new Transform3D(Basis.Identity, Vector3.Up);
        client.GetEntities<PoseProbe>().SubscribeToConstructed(entity =>
        {
            if (entity != removedReplica)
                liveReplica = entity;
        }, callOnExisting: false);
        server.AddEntity<PoseProbe>(entity => entity.Pose.Value = livePose);
        await WaitFor(context, () => liveReplica?.Pose.Value == livePose, "a second replica stays live until reset");
        EntitySharedReference liveId = liveReplica!.SharedReference;
        EntitySharedReference authorityId = authority.SharedReference;
        // First let the original state be acknowledged so destruction must reinsert it.
        ushort settledTick = server.Tick;
        await WaitFor(context, () => (ushort)(server.Tick - settledTick) >= 30,
            "the server settles the original replica before the shutdown test");
        authority.Destroy();
        // Deliver the replica's real destruction transition at the exact shutdown boundary.
        // Another frame can consume the queue before the test callback resumes.
        var destroyReplica = typeof(EntityLogic).GetMethod("DestroyInternal", BindingFlags.Instance | BindingFlags.NonPublic)
            ?? throw new MissingMethodException(typeof(EntityLogic).FullName, "DestroyInternal");
        destroyReplica.Invoke(removedReplica, null);
        context.Require(client.PendingToRemoveEntites == 1 &&
            removedReplica.IsDestroyed && !removedReplica.IsRemoved &&
            client.GetEntityById<PoseProbe>(removedId) == removedReplica,
            "restart begins while the destroyed replica is queued and still indexed");

        session.StartDirectLocal(ProbeTypes());
        context.Check("early reset clears the destroyed replica's lookup slot",
            removedReplica.IsRemoved && client.GetEntityById<PoseProbe>(removedId) == null);
        context.Check("early reset also clears the destroyed authoritative entity",
            authority.IsRemoved && server.GetEntityById<PoseProbe>(authorityId) == null);
        context.Check("early reset also clears live replicas and the deferred removal queue",
            liveReplica.IsDestroyed && client.GetEntityById<PoseProbe>(liveId) == null &&
            client.EntitiesCount == 0 && client.PendingToRemoveEntites == 0);
    }

    private static async Task WaitFor(EgpTestContext context, Func<bool> condition, string description)
    {
        var clock = Stopwatch.StartNew();
        while (!condition() && clock.Elapsed < TimeSpan.FromSeconds(3))
            await context.NextFrame();
        context.Require(condition(), description);
    }
}
