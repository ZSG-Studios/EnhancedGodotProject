using System.Linq;
using System;
using System.Collections.Generic;
using System.Threading;
using LiteEntitySystem;
using LiteEntitySystem.Transport;

// Does a destroyed entity leave the server's and the client's storage, and is its id safe to use again?
// One server, one client, no sockets. Exit code 0 means every case passed.
// Covers EGP's patches in ../../upstream-patches: run it against the LiteEntitySystem.dll the addon ships.
enum Id : byte { Probe, Bot, Pilot, Pawn, Driver, Holder }

// Game code that runs on the player's side and can be told to throw, or to do something else.
static class Trap
{
    public static string At;
    public static int Left, Fired;
    public static Action Do;

    public static void Fire(string here)
    {
        if (At != here || Left <= 0) return;
        Left--;
        Fired++;
        Do();
    }
}

sealed class Probe : EntityLogic
{
    public SyncVar<int> Value;
    public int Pings;
    private static RemoteCall PingRpc;
    public Probe(EntityParams p) : base(p)
    {
        if (EntityManager.IsClient) Trap.Fire("constructor");
    }

    protected override void RegisterRPC(ref RPCRegistrator r)
    {
        base.RegisterRPC(ref r);
        r.CreateRPCAction(this, OnPing, ref PingRpc, ExecuteFlags.SendToAll);
        r.BindOnChange(this, ref Value, OnValue);
    }

    private void OnPing()
    {
        Pings++;
        if (IsClient) Trap.Fire("remote call");
    }

    private void OnValue(int previous)
    {
        if (IsClient) Trap.Fire("change callback");
    }

    protected override void OnLateConstructed()
    {
        if (IsClient) Trap.Fire("construction");
    }

    protected override void OnDestroy()
    {
        base.OnDestroy();
        if (IsClient) Trap.Fire("destroy");
    }
    public void Ping() => ExecuteRPC(PingRpc);
}

// A synced list whose own preparation for calls can fail.
sealed class TrapList : LiteEntitySystem.Extensions.SyncList<int>
{
    protected override void BeforeReadRPC()
    {
        Trap.Fire("list");
        base.BeforeReadRPC();
    }
}

sealed class Holder : EntityLogic
{
    public readonly TrapList List = new();
    public Holder(EntityParams p) : base(p) { }
}

sealed class Bot : AiControllerLogic
{
    public Bot(EntityParams p) : base(p) { }
}

sealed class Pilot : HumanControllerLogic<int>
{
    public static bool? OwnerFound;
    public Pilot(EntityParams p) : base(p) { }
    protected override void OnDestroy()
    {
        base.OnDestroy();
        if (IsServer)
            OwnerFound = ServerManager.GetPlayer(OwnerId) != null;
    }
}

struct Move { public int X; }

sealed class Pawn : PawnLogic
{
    // Changed by the player's own prediction, so that applying a state has something to roll back.
    public static bool Walk;
    public SyncVar<int> Steps;

    public Pawn(EntityParams p) : base(p) { }

    protected override void Update()
    {
        base.Update();
        if (!Walk) return;
        Steps.Value++;
        if (IsClient && !EntityManager.InNormalState) Trap.Fire("prediction");
    }

    protected override void OnRollback()
    {
        Trap.Fire("rollback");
    }
}

// Sends a number that only grows, and counts what the server applies.
sealed class Driver : HumanControllerLogic<Move, Pawn>
{
    public static int Applied, Backwards;
    private static int _next;
    private int _last;

    public Driver(EntityParams p) : base(p) { }

    protected override void BeforeControlledUpdate()
    {
        if (EntityManager.IsClient)
        {
            if (EntityManager.InNormalState)
                ModifyPendingInput().X = ++_next;
            return;
        }
        if (CurrentInput.X < _last) Backwards++;
        if (CurrentInput.X > _last) Applied++;
        _last = CurrentInput.X;
    }
}

// A bad line: packets are lost, late, out of order and repeated, some long after. The baseline is sent
// reliable and ordered, so it is left alone.
sealed class Line
{
    private readonly Random _random;
    private readonly List<(int Due, byte[] Data, Action<byte[]> To)> _held = new();
    private int _frame;
    public bool Bad = true;
    // How many frames the reliable baseline is late, as when a lost part of it has to be sent again.
    public int BaselineDelay;
    public int Lost, Twice;

    public Line(int seed) => _random = new Random(seed);

    public void Send(byte[] data, bool reliable, Action<byte[]> to)
    {
        if (reliable && BaselineDelay > 0) { _held.Add((_frame + BaselineDelay, data, to)); return; }
        if (!Bad || reliable) { to(data); return; }
        if (_random.Next(100) < 20) Lost++;
        else _held.Add((_frame + _random.Next(6), data, to));
        if (_random.Next(100) < 10)
        {
            Twice++;
            _held.Add((_frame + 10 + _random.Next(60), data, to));
        }
    }

    public void Step()
    {
        _frame++;
        var due = _held.FindAll(h => h.Due <= _frame);
        _held.RemoveAll(h => h.Due <= _frame);
        foreach (var h in due) h.To(h.Data);
    }
}

sealed class Log : ILogger
{
    public static readonly List<string> Warnings = new();
    public static int Resyncs;
    void ILogger.Log(string log) { if (log.Contains("because timeout")) Resyncs++; }
    public void LogError(string log) => Warnings.Add("ERROR " + log);
    public void LogWarning(string log) => Warnings.Add("WARNING " + log);
}

sealed class Session
{
    public readonly EntityTypesMap<Id> Types = new EntityTypesMap<Id>()
        .Register(Id.Probe, p => new Probe(p))
        .Register(Id.Bot, p => new Bot(p))
        .Register(Id.Pilot, p => new Pilot(p))
        .Register(Id.Pawn, p => new Pawn(p))
        .Register(Id.Driver, p => new Driver(p))
        .Register(Id.Holder, p => new Holder(p));
    // Every packet the server sent to the current client, to deliver again later.
    public readonly List<byte[]> Sent = new();
    public ServerEntityManager Server;
    public ClientEntityManager Client;
    public NetPlayer Player;
    public Line Line;
    // What the player sent, and how often the server's record of its confirmation moved backwards.
    public readonly List<byte[]> FromClient = new();
    public int WentBack;
    // While true, nothing the player sends reaches the server.
    public bool Muted;
    private ushort _heard;
    private Action<byte[]> _toServer;

    public ushort Confirmation() => (ushort)typeof(NetPlayer)
        .GetField("LatestServerTick", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)
        .GetValue(Player);

    public int Queued() => ((System.Collections.ICollection)typeof(NetPlayer)
        .GetField("PendingRPCs", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)
        .GetValue(Player)).Count;

    public void Deliver(byte[] fromClient)
    {
        _toServer(fromClient);
        var now = Confirmation();
        if ((short)(now - _heard) < 0) WentBack++;
        _heard = now;
    }

    public Session() => Server = new ServerEntityManager(Types, 0x42, 60, ServerSendRate.EqualToFPS);

    public void Join()
    {
        var link = new DirectConnection();
        Player = Server.AddPlayer(link.ServerPeer);
        Client = new ClientEntityManager(Types, link.ClientPeer, 0x42);
        var client = Client;
        var server = Server;
        var peer = link.ServerPeer;
        _toServer = data => server.Deserialize(peer, data);
        _heard = 0;
        peer.PacketReceived += packet =>
        {
            var data = packet.ToArray();
            if (Muted) return;
            FromClient.Add(data);
            if (Line == null) Deliver(data);
            else Line.Send(data, false, Deliver);
        };
        var sent = Sent;
        link.ClientPeer.PacketReceived += packet =>
        {
            var data = packet.ToArray();
            sent.Add(data);
            // The second byte is the packet type: 3 is the baseline.
            if (Line == null) client.Deserialize(data);
            else Line.Send(data, data[1] == 3, late => client.Deserialize(late));
        };
        _link = link;
    }

    private DirectConnection _link;

    // Deliver what the server has sent, without running the player.
    public void Pump() => _link?.Pump();

    public void Leave()
    {
        Server.RemovePlayer(Player);
        _link = null;
        Client.Reset();
        Client = null;
    }

    // The server runs on, but nothing reaches the client and no acknowledgement comes back.
    public void ServerOnly(int count)
    {
        for (int i = 0; i < count; i++)
        {
            Server.Update();
            Thread.Sleep(2);
        }
    }

    public void Frame()
    {
        Server.Update();
        _link?.Pump();
        Line?.Step();
        Client?.Update();
        Thread.Sleep(2);
    }

    public void Until(Func<bool> done, string what)
    {
        var end = DateTime.UtcNow.AddSeconds(3);
        while (!done())
        {
            if (DateTime.UtcNow > end) throw new TimeoutException(what);
            Frame();
        }
    }

    public void Frames(int count)
    {
        for (int i = 0; i < count; i++) Frame();
    }

    public bool ClientSees(int value)
    {
        foreach (var e in Client.GetEntities<Probe>())
            if (e.Value.Value == value)
                return true;
        return false;
    }

    public int ClientLive()
    {
        int n = 0;
        foreach (var _ in Client.GetEntities<Probe>()) n++;
        return n;
    }

    public Probe Spawn(int value)
    {
        var probe = Server.AddEntity<Probe>(e => e.Value.Value = value);
        Until(() => ClientSees(value), "replica");
        return probe;
    }
}

static class Program
{
    static int failed;

    static object Private(object of, string field) =>
        of.GetType().GetField(field, System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).GetValue(of);

    static void Case(string name, Func<Session, string> run)
    {
        Log.Warnings.Clear();
        var session = new Session();
        string result;
        try { result = run(session); }
        catch (Exception e) { result = "FAIL " + e.GetType().Name + " " + e.Message; }
        if (result.StartsWith("PASS") && Log.Warnings.Count > 0) result = "FAIL the library logged: " + result;
        if (result.StartsWith("FAIL")) failed++;
        Console.WriteLine($"{name}: {result} | warnings={Log.Warnings.Count}{(Log.Warnings.Count > 0 ? " first: " + Log.Warnings[0] : "")}");
    }

    static string Stored(Session s, int expected) =>
        (s.Server.EntitiesCount == expected ? "PASS" : "FAIL") + $" server holds {s.Server.EntitiesCount}, expected {expected}";

    static void Run(Session s, double seconds)
    {
        var end = DateTime.UtcNow.AddSeconds(seconds);
        while (DateTime.UtcNow < end) s.Frame();
    }

    // Every message must have been confirmed and dropped, and no full resync may be forced.
    static string Settled(Session s) =>
        (s.Queued() == 0 && Log.Resyncs == 0 && s.WentBack == 0 ? "PASS" : "FAIL") +
        $" messages still queued={s.Queued()}, forced resyncs={Log.Resyncs}, confirmation moved back={s.WentBack}";

    static void Drive(Session s) => s.Server.AddController<Driver>(s.Player, s.Server.AddEntity<Pawn>());

    static string Confirmed(Session s, bool withController)
    {
        s.Server.PlayerResyncTimeout = 0.5f;
        s.Join();
        if (withController) Drive(s);
        var probe = s.Spawn(1);
        Log.Resyncs = 0;
        probe.Destroy();
        s.Until(() => s.ClientLive() == 0, "client destroy");
        Run(s, 1.5);
        return Settled(s);
    }

    static string BadLine(Session s, bool withController, int seed)
    {
        s.Line = new Line(seed);
        s.Join();
        if (withController) Drive(s);
        Driver.Applied = Driver.Backwards = 0;
        Log.Resyncs = 0;
        for (int i = 1; i <= 50; i++)
        {
            var probe = s.Spawn(i);
            s.Frames(10);
            if (!s.ClientSees(i)) return $"FAIL round {i}: the client lost the new entity";
            probe.Destroy();
            s.Until(() => s.ClientLive() == 0, "client destroy");
        }
        s.Line.Bad = false;
        Run(s, 2);
        string result = Settled(s);
        if (withController && (Driver.Applied < 50 || Driver.Backwards != 0)) result = "FAIL inputs: " + result;
        if (s.Server.EntitiesCount != (withController ? 2 : 0)) result = $"FAIL server holds {s.Server.EntitiesCount}: " + result;
        return result + $", lost={s.Line.Lost}, repeated={s.Line.Twice}" +
            (withController ? $", inputs applied={Driver.Applied}, out of order={Driver.Backwards}" : "");
    }

    static string OldInput(Session s, bool withController)
    {
        s.Join();
        if (withController) Drive(s);
        var probe = s.Spawn(1);
        s.Frames(30);
        var old = s.FromClient.ToArray();
        probe.Destroy();
        s.Until(() => s.ClientLive() == 0, "client destroy");
        Run(s, 0.5);
        var before = s.Confirmation();
        foreach (var packet in old) s.Deliver(packet);
        foreach (var packet in old) s.Deliver(packet);
        return (before == s.Confirmation() && s.WentBack == 0 && old.Length > 0 ? "PASS" : "FAIL") +
            $" {old.Length} old packets delivered twice, confirmation {before} -> {s.Confirmation()}";
    }

    // A player must not lose the entity that has the id now to the destroy of the one that had it before.
    static string ResyncAfterReuse(Session s)
    {
        s.Server.PlayerResyncTimeout = 100;
        s.Join();
        var first = s.Spawn(1);
        var oldRef = first.SharedReference;
        first.Destroy();
        s.Until(() => s.ClientLive() == 0, "client destroy");
        s.Frames(30);
        var second = s.Spawn(2);
        if (second.Id != oldRef.Id) return $"FAIL id not reused, got {second.Id}";
        Log.Resyncs = 0;
        s.Server.PlayerResyncTimeout = -1;
        s.Until(() => Log.Resyncs > 0, "forced resync");
        s.Server.PlayerResyncTimeout = 100;
        Run(s, 0.5);
        return (s.ClientLive() == 1 && s.ClientSees(2) ? "PASS" : "FAIL") + $" client has {s.ClientLive()} entities";
    }

    static string Probes(IEnumerable<Probe> probes) =>
        string.Join(",", probes.Where(p => !p.IsDestroyed).Select(p => $"{p.Id}={p.Value.Value}").OrderBy(x => x));

    static bool Same(Session s) => Probes(s.Server.GetEntities<Probe>()) == Probes(s.Client.GetEntities<Probe>());

    static void ForceResync(Session s)
    {
        Log.Resyncs = 0;
        s.Server.PlayerResyncTimeout = -1;
        s.Until(() => Log.Resyncs > 0, "forced resync");
        s.Server.PlayerResyncTimeout = 100;
    }

    // The same, while the player does not update: what waits there is still waiting when the baseline arrives.
    static void ForceResyncFrozen(Session s)
    {
        Log.Resyncs = 0;
        s.Server.PlayerResyncTimeout = -1;
        for (int i = 0; i < 100 && Log.Resyncs == 0; i++) s.ServerOnly(1);
        s.ServerOnly(20); // the baseline goes out on the next server tick
        s.Server.PlayerResyncTimeout = 100;
    }

    // A full resync sent while the player has received, and confirmed, a state it has not applied yet.
    static string ResyncBeforeApply(bool withController, bool change)
    {
        int hit = 0, wrong = 0;
        for (int round = 0; round < 20; round++)
        {
            var s = new Session();
            s.Server.PlayerResyncTimeout = 100;
            s.Join();
            if (withController) Drive(s);
            var probe = s.Spawn(1);
            s.Frames(30 + round % 7);
            if (change) probe.Value.Value = 2; else probe.Destroy();
            ushort changedAt = (ushort)(s.Server.Tick + 1);
            var end = DateTime.UtcNow.AddSeconds(2);
            bool waiting = false;
            while (!waiting && DateTime.UtcNow < end && !Same(s))
            {
                s.Frame();
                waiting = s.Queued() == 0 && !Same(s) && (short)(s.Confirmation() - changedAt) >= 0;
            }
            if (!waiting) continue;
            hit++;
            ForceResyncFrozen(s);
            Run(s, 0.4);
            if (!Same(s)) wrong++;
        }
        return (hit >= 3 && wrong == 0 ? "PASS" : "FAIL") + $" resync before apply in {hit} of 20 rounds, player wrong afterwards {wrong}";
    }

    // Changes made while a resent baseline is still on its way must not be lost under it.
    static string LateBaseline(Session s, bool withController)
    {
        s.Server.PlayerResyncTimeout = 100;
        s.Join();
        if (withController) Drive(s);
        var changed = s.Spawn(1);
        var removed = s.Spawn(2);
        s.Frames(30);
        s.Line = new Line(1) { Bad = false, BaselineDelay = 30 };
        ForceResync(s);
        s.Frames(3);
        changed.Value.Value = 3;
        removed.Destroy();
        Run(s, 1.5);
        return (Same(s) ? "PASS" : "FAIL") + $" player has [{Probes(s.Client.GetEntities<Probe>())}]";
    }

    // The baseline repeats what the server has no confirmation for yet. A destroy already applied must not run again.
    static string ResyncBeforeConfirm(Session s)
    {
        s.Server.PlayerResyncTimeout = 100;
        s.Join();
        var probe = s.Spawn(1);
        s.Frames(30);
        s.Muted = true;
        probe.Destroy();
        s.Until(() => s.ClientLive() == 0, "client destroy");
        ForceResync(s);
        s.Muted = false;
        Run(s, 0.5);
        return (Same(s) ? "PASS" : "FAIL") + $" player has {s.ClientLive()} entities";
    }

    // Game code runs while the waiting states are applied before a resync. Whatever it does, the baseline
    // must be read, the error must be logged, and the player must go on as before.
    static string GameCodeDuringResync(string at, int times, Action<Session> what = null)
    {
        var s = new Session();
        s.Server.PlayerResyncTimeout = 100;
        s.Join();
        Pawn.Walk = true;
        Trap.At = null;
        try
        {
            Drive(s);
            var holder = at == "list" ? s.Server.AddEntity<Holder>() : null;
            var probe = s.Spawn(1);
            s.Frames(30);
            var replica = s.Client.GetEntityById<Probe>(probe.SharedReference);
            Func<bool> arrived;
            if (at == "remote call") { probe.Ping(); arrived = () => replica.Pings > 0; }
            else if (at == "destroy") { probe.Destroy(); arrived = () => s.ClientLive() == 0; }
            // an error here cuts the calls short: the destroy after it must still reach the player
            else if (at == "constructor") { s.Server.AddEntity<Probe>(e => e.Value.Value = 2); probe.Destroy(); arrived = () => s.ClientSees(2); }
            // the destroy comes after the list's calls, and must still run
            else if (at == "list") { holder.List.Add(5); probe.Destroy(); arrived = () => s.ClientLive() == 0; }
            else if (at == "construction") { s.Server.AddEntity<Probe>(e => e.Value.Value = 2); arrived = () => s.ClientSees(2); }
            else { probe.Value.Value = 2; arrived = () => s.ClientSees(2); }
            ushort changedAt = (ushort)(s.Server.Tick + 1);
            var end = DateTime.UtcNow.AddSeconds(2);
            bool waiting = false;
            while (!waiting && DateTime.UtcNow < end && !arrived())
            {
                s.Frame();
                waiting = s.Queued() == 0 && !arrived() && (short)(s.Confirmation() - changedAt) >= 0;
            }
            if (!waiting) return "FAIL nothing was waiting";
            ForceResyncFrozen(s);
            Trap.At = at;
            Trap.Left = times;
            Trap.Fired = 0;
            Trap.Do = what == null ? () => throw new InvalidOperationException("trap") : () => what(s);
            string escaped = null;
            try { s.Pump(); }
            catch (Exception e) { escaped = e.GetType().Name; }
            Trap.At = null;
            bool logged = Log.Warnings.Any(w => w.Contains("trap"));
            string first = Log.Warnings.FirstOrDefault(w => !w.Contains("trap"));
            if (Trap.Fired == 0) return $"FAIL the game code did not run: at={at} resyncs={Log.Resyncs} escaped={escaped} arrived={arrived()} state={s.Client.RawServerTick} target={s.Client.RawTargetServerTick} buffered={s.Client.LerpBufferCount}";
            if (escaped != null) return $"FAIL {escaped} came out of Deserialize";
            if (what != null)
            {
                Run(s, 0.3);
                Log.Warnings.Clear();
                return "PASS the baseline was read and the loop ended";
            }
            if (!logged) return "FAIL the error was not logged";
            Run(s, 0.5);
            s.Server.AddEntity<Probe>(e => e.Value.Value = 9);
            Run(s, 0.5);
            // the calls for an entity that could not be made find nothing
            if (at == "constructor") Log.Warnings.RemoveAll(w => w.Contains("Entity is null"));
            int other = Log.Warnings.Count(w => !w.Contains("trap"));
            // an entity whose own constructor threw is missing, as after such an error at any other time
            bool right = at is "constructor" or "list" ? !s.ClientSees(1) && s.ClientSees(9) : Same(s);
            string result = (right && other == 0 ? "PASS" : "FAIL") +
                $" ran {Trap.Fired} times, player has [{Probes(s.Client.GetEntities<Probe>())}], other errors={other} {first}";
            Log.Warnings.Clear();
            return result;
        }
        finally
        {
            Pawn.Walk = false;
            Trap.At = null;
        }
    }

    static int Main()
    {
        Logger.LoggerImpl = new Log();

        Case("a player without a controller confirms what it received", s => Confirmed(s, false));
        Case("a player with a controller confirms what it received", s => Confirmed(s, true));
        Case("a resync does not replay an old destroy onto the entity that has the id now", ResyncAfterReuse);
        Case("an old input arriving late, no controller", s => OldInput(s, false));
        Case("an old input arriving late, with a controller", s => OldInput(s, true));
        foreach (var withController in new[] { false, true })
        {
            string who = withController ? "with a controller" : "no controller";
            Case($"a resync does not lose a destroy still waiting to be applied, {who}", _ => ResyncBeforeApply(withController, false));
            Case($"a resync does not lose a change still waiting to be applied, {who}", _ => ResyncBeforeApply(withController, true));
            Case($"a late baseline does not undo what came after it, {who}", s => LateBaseline(s, withController));
        }
        Case("a resync does not run a destroy the player has already applied", ResyncBeforeConfirm);
        foreach (var at in new[] { "rollback", "prediction", "destroy", "change callback", "construction", "remote call", "constructor", "list" })
        {
            Case($"a resync survives an error in {at}", _ => GameCodeDuringResync(at, 1));
            Case($"a resync survives {at} code that always fails", _ => GameCodeDuringResync(at, int.MaxValue));
        }
        Case("a client reset from a destroy event during a resync", _ => GameCodeDuringResync("destroy", 1, s => s.Client.Reset()));
        Case("a client reset from a rollback event during a resync", _ => GameCodeDuringResync("rollback", 1, s => s.Client.Reset()));
        Case("loss, reordering and repeats, no controller", s => BadLine(s, false, 1));
        Case("loss, reordering and repeats, with a controller", s => BadLine(s, true, 2));

        Case("destroy a settled entity, player stays", s =>
        {
            s.Join();
            var probe = s.Spawn(1);
            s.Frames(60);
            probe.Destroy();
            s.Until(() => s.ClientLive() == 0, "client destroy");
            s.Frames(120);
            return Stored(s, 0);
        });

        Case("destroy right after a change, player stays", s =>
        {
            s.Join();
            var probe = s.Spawn(1);
            probe.Value.Value = 2;
            probe.Destroy();
            s.Until(() => s.ClientLive() == 0, "client destroy");
            s.Frames(120);
            return Stored(s, 0);
        });

        Case("50 spawn and destroy rounds, player stays", s =>
        {
            s.Join();
            Log.Resyncs = 0;
            for (int i = 1; i <= 50; i++)
            {
                var probe = s.Spawn(i);
                s.Frames(10);
                // The id is the one of the round before: a late destroy must not have hit its new owner.
                if (!s.ClientSees(i)) return $"FAIL round {i}: the client lost the new entity";
                probe.Destroy();
                s.Until(() => s.ClientLive() == 0, "client destroy");
            }
            s.Frames(120);
            string stored = Stored(s, 0), settled = Settled(s);
            return (stored.StartsWith("PASS") && settled.StartsWith("PASS") ? "PASS " : "FAIL ") + stored.Substring(5) + "," + settled.Substring(4);
        });

        Case("destroy, player leaves before it is freed, another joins", s =>
        {
            s.Join();
            var probe = s.Spawn(1);
            probe.Value.Value = 2;
            probe.Destroy();
            s.Leave();
            s.Join();
            s.Spawn(3);
            s.Frames(60);
            return s.ClientLive() != 1 ? $"FAIL client sees {s.ClientLive()} entities" : Stored(s, 1);
        });

        Case("70000 spawn and destroy with no players", s =>
        {
            for (int i = 0; i < 70000; i++)
            {
                var probe = s.Server.AddEntity<Probe>();
                if (probe == null) return $"FAIL out of entity ids after {i}";
                probe.Destroy();
            }
            return Stored(s, 0);
        });

        Case("client resets right after it sees the destroy", s =>
        {
            s.Join();
            var probe = s.Spawn(1);
            s.Frames(60);
            Probe replica = null;
            foreach (var e in s.Client.GetEntities<Probe>()) replica = e;
            // The destroy reaches the replica at exactly the moment of the reset, before it is removed.
            typeof(EntityLogic).GetMethod("DestroyInternal", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).Invoke(replica, null);
            var client = s.Client;
            client.Reset();
            return (replica.IsRemoved && Log.Warnings.Count == 0 ? "PASS" : "FAIL") + $" replica removed={replica.IsRemoved}";
        });

        Case("server resets with a destroyed entity", s =>
        {
            s.Join();
            var probe = s.Spawn(1);
            s.Frames(60);
            probe.Destroy();
            s.Server.Reset();
            return (probe.IsRemoved && Log.Warnings.Count == 0 ? "PASS" : "FAIL") + $" removed={probe.IsRemoved}";
        });

        Case("an id is not used again before the player confirmed the destroy, and then under a new version", s =>
        {
            s.Join();
            var old = s.Spawn(1);
            s.Frames(60);
            var oldRef = old.SharedReference;
            old.Destroy();
            s.ServerOnly(60);
            var early = s.Server.AddEntity<Probe>(e => e.Value.Value = 2);
            if (early.Id == oldRef.Id) return $"FAIL id {oldRef.Id} reused without a confirmation";
            s.Until(() => s.ClientSees(2) && !s.ClientSees(1), "replica of the second entity");
            s.Frames(120);
            var late = s.Spawn(3);
            if (late.Id != oldRef.Id) return $"FAIL freed id {oldRef.Id} not reused, got {late.Id}";
            if (late.Version == oldRef.Version) return "FAIL reused id kept its version";
            if (s.Server.GetEntityById<Probe>(oldRef) != null || s.Client.GetEntityById<Probe>(oldRef) != null)
                return "FAIL the old reference reaches the new entity";
            return "PASS";
        });

        Case("old packets delivered again after the id was reused change nothing", s =>
        {
            s.Join();
            var old = s.Spawn(1);
            s.Frames(30);
            var oldRef = old.SharedReference;
            old.Value.Value = 7;
            s.Until(() => s.ClientSees(7), "change");
            var recorded = s.Sent.ToArray();
            old.Destroy();
            s.Until(() => s.ClientLive() == 0, "client destroy");
            s.Frames(120);
            var next = s.Spawn(2);
            if (next.Id != oldRef.Id) return $"FAIL id not reused, got {next.Id}";
            // Only the unreliable state packets can arrive late on a real network. The second byte is the
            // packet type: 3 is the baseline, which is sent reliable and ordered.
            int replayed = 0;
            foreach (var packet in recorded)
                if (packet[1] != 3)
                {
                    s.Client.Deserialize(packet);
                    replayed++;
                }
            if (replayed == 0) return "FAIL nothing to replay";
            s.Frames(30);
            return s.ClientLive() == 1 && s.ClientSees(2) && s.Client.GetEntityById<Probe>(oldRef) == null
                ? "PASS" : $"FAIL client has {s.ClientLive()} entities after the replay";
        });

        Case("an AI controller destroyed with a player joined, its id used again", s =>
        {
            s.Join();
            s.Spawn(1);
            var bot = s.Server.AddAIController<Bot>();
            s.Frames(30);
            var botRef = new EntitySharedReference(bot.Id, bot.Version);
            bot.Destroy();
            s.Frames(30);
            var next = s.Spawn(2);
            if (next.Id != botRef.Id) return $"FAIL id not reused, got {next.Id}";
            s.Frames(30);
            if (s.ClientLive() != 2 || s.Client.GetEntityById<Probe>(next.SharedReference) == null)
                return "FAIL the client does not see the new entity";
            s.Leave();
            s.Join();
            s.Until(() => s.ClientSees(2) && s.ClientSees(1), "rejoin");
            return Stored(s, 2);
        });

        Case("an AI controller alive when a player joins, then destroyed", s =>
        {
            var bot = s.Server.AddAIController<Bot>();
            s.Join();
            s.Spawn(1);
            var botRef = new EntitySharedReference(bot.Id, bot.Version);
            bot.Destroy();
            s.Frames(30);
            var next = s.Spawn(2);
            s.Frames(30);
            return next.Id == botRef.Id && s.Client.GetEntityById<Probe>(next.SharedReference) != null
                ? Stored(s, 2) : $"FAIL new entity id {next.Id}, bot had {botRef.Id}";
        });

        Case("added, the last player leaves, destroyed, all before the next tick", s =>
        {
            s.Join();
            s.Frames(10);
            var probe = s.Server.AddEntity<Probe>();
            s.Leave();
            probe.Destroy();
            // Long enough for several server ticks: the tick after the destroy is the one that used to throw.
            s.ServerOnly(30);
            s.Join();
            s.Frames(30);
            return Stored(s, 0);
        });

        Case("added, destroyed, the player leaves and joins, all before the next tick", s =>
        {
            s.Join();
            s.Frames(10);
            var probe = s.Server.AddEntity<Probe>();
            probe.Destroy();
            s.Leave();
            s.Join();
            s.Frames(30);
            return Stored(s, 0);
        });

        Case("destroyed while being created, no players", s =>
        {
            for (int i = 0; i < 100; i++)
                s.Server.AddEntity<Probe>(e => e.Destroy());
            s.ServerOnly(3);
            int size = (int)Private(s.Server, "_maxDataSize");
            return size == 0 ? Stored(s, 0) : $"FAIL the server's state size is {size}, expected 0";
        });

        Case("server reset with a player gives every id back", s =>
        {
            var ids = (IdGeneratorUShort)Private(s.Server, "_entityIdQueue");
            int free = ids.AvailableIds;
            for (int round = 0; round < 3; round++)
            {
                s.Join();
                var gone = s.Spawn(1);
                s.Spawn(2);
                s.Server.AddAIController<Bot>();
                s.Frames(10);
                gone.Destroy();
                s.Server.Reset();
                if (ids.AvailableIds != free) return $"FAIL round {round}: {free - ids.AvailableIds} ids lost";
            }
            return Stored(s, 0);
        });

        Case("during a server reset OnDestroy still finds the owning player", s =>
        {
            s.Join();
            s.Server.AddController<Pilot>(s.Player);
            s.Frames(10);
            Pilot.OwnerFound = null;
            s.Server.Reset();
            return Pilot.OwnerFound == true ? Stored(s, 0) : $"FAIL owner found: {Pilot.OwnerFound?.ToString() ?? "OnDestroy did not run"}";
        });

        Case("entities added after a server reset are removed by the next one", s =>
        {
            for (int round = 0; round < 3; round++)
            {
                s.Server.AddEntity<Probe>();
                s.Server.Reset();
            }
            return Stored(s, 0);
        });

        Case("a player who joins after a server reset is sent the entities", s =>
        {
            s.Server.Reset();
            s.Server.AddEntity<Probe>(e => e.Value.Value = 5);
            s.Join();
            s.Until(() => s.ClientSees(5), "replica after a reset");
            return "PASS";
        });

        Case("a remote call on a destroyed entity does not reach the next owner of its id", s =>
        {
            s.Join();
            var old = s.Spawn(1);
            s.Frames(30);
            ushort id = old.Id;
            old.Destroy();
            Probe next = null;
            for (int i = 0; i < 300 && next == null; i++)
            {
                // Sent while the destroyed entity still waits, so it is queued for the player when the id is freed.
                old.Ping();
                s.Frame();
                var probe = s.Server.AddEntity<Probe>(e => e.Value.Value = 2);
                if (probe.Id == id) next = probe;
                else probe.Destroy();
            }
            if (next == null) return "FAIL the id was never used again";
            s.Frames(60);
            int heard = 0;
            foreach (var e in s.Client.GetEntities<Probe>())
                if (e.Id == id) heard = e.Pings;
            // The calls arrive for a replica the client has removed: it logs each one and skips it. That is
            // upstream's way with calls on destroyed entities and not what this case is about.
            Log.Warnings.RemoveAll(w => w.StartsWith("ERROR Entity is null: "));
            return heard == 0 ? "PASS" : $"FAIL the new entity got {heard} calls meant for the old one";
        });

        Console.WriteLine(failed == 0 ? "ALL PASS" : $"{failed} FAILED");
        return failed == 0 ? 0 : 1;
    }
}
