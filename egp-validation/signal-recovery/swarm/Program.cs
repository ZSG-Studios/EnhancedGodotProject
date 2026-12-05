using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Text.Json;
using Egp.Validation;

if (args.Length == 1 && args[0] == "--self-test")
    return SwarmSelfTest.Run();

try
{
    var options = SwarmOptions.Parse(args);
    var cancellation = new CancellationTokenSource();
    Console.CancelKeyPress += (_, e) => { e.Cancel = true; cancellation.Cancel(); };
    using var swarm = new SwarmRun(options, cancellation.Token);
    swarm.Execute();
    return 0;
}
catch (Exception error)
{
    Console.Error.WriteLine(error.Message);
    return 1;
}

namespace Egp.Validation
{
    internal sealed record SwarmOptions(IPAddress Host, IPAddress? Bind, int Port, int Bots, int Churn, int Impaired,
        int Seed, TimeSpan Timeout, bool Human, bool HumanProxy, bool HoldAtCapacity, string? CancelFile)
    {
        public const int MaximumBots = Egp.Demo.DemoSwarmProtocol.MaxSeats - 1;

        public static SwarmOptions Parse(string[] args)
        {
            int port = 0, bots = MaximumBots, churn = -1, impaired = -1, seed = 1729, timeout = 75;
            IPAddress host = IPAddress.Loopback;
            IPAddress? bind = null;
            bool human = false, humanProxy = false, hold = false;
            string? cancelFile = null;
            for (int i = 0; i < args.Length; ++i)
            {
                if (args[i] == "--with-human")
                {
                    human = true;
                    continue;
                }
                if (args[i] == "--human-proxy")
                {
                    humanProxy = true;
                    continue;
                }
                if (args[i] == "--hold-at-capacity")
                {
                    hold = true;
                    continue;
                }
                string name = args[i];
                if (++i >= args.Length)
                    throw new ArgumentException($"Missing value for {name}.");
                string value = args[i];
                switch (name)
                {
                    case "--host": host = RelayEndpoints.ParseAddress(value); break;
                    case "--bind": bind = RelayEndpoints.ParseAddress(value); break;
                    case "--port": port = ParseInteger(value, 1, 65535); break;
                    case "--bots": bots = ParseInteger(value, 1, MaximumBots); break;
                    case "--churn": churn = ParseInteger(value, 0, MaximumBots - 1); break;
                    case "--impaired": impaired = ParseInteger(value, 0, MaximumBots); break;
                    case "--seed": seed = ParseInteger(value, 0, int.MaxValue); break;
                    case "--timeout-seconds": timeout = ParseInteger(value, 5, 300); break;
                    case "--cancel-file": cancelFile = Path.GetFullPath(value); break;
                    default: throw new ArgumentException($"Unknown option {name}.");
                }
            }
            if (port == 0)
                throw new ArgumentException("Pass the demo host's bound UDP port using --port.");
            if (churn >= bots)
                throw new ArgumentException("--churn must leave at least one observer bot online.");
            if (impaired > bots)
                throw new ArgumentException("--impaired cannot exceed --bots.");
            if (hold && !human)
                throw new ArgumentException("--hold-at-capacity requires --with-human.");
            if (humanProxy && !human)
                throw new ArgumentException("--human-proxy requires --with-human.");
            if (humanProxy && !IPAddress.IsLoopback(host))
                throw new ArgumentException("For a LAN host, connect the human directly on the PC and omit --human-proxy.");
            return new(host, bind, port, bots, churn < 0 ? Math.Min(16, bots - 1) : churn,
                impaired < 0 ? (bots + 5) / 10 : impaired, seed,
                TimeSpan.FromSeconds(timeout), human, humanProxy, hold, cancelFile);
        }

        private static int ParseInteger(string text, int minimum, int maximum)
        {
            if (!int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out int value) ||
                value < minimum || value > maximum)
                throw new ArgumentException($"Expected an integer in [{minimum}, {maximum}], received '{text}'.");
            return value;
        }
    }

    internal sealed class SwarmRun(SwarmOptions options, CancellationToken cancellation) : IDisposable
    {
        private readonly RelayEndpoints endpoints = RelayEndpoints.Resolve(options.Host, options.Bind, options.Port);
        private readonly BotPeer?[] peers = new BotPeer[options.Bots];
        private readonly ImpairedRoute?[] routes = new ImpairedRoute[options.Bots];
        private readonly SeatRecovery[] recovery = Enumerable.Range(1, options.Bots).Select(seat => new SeatRecovery(seat)).ToArray();
        private readonly LinkCohort average = new(), impaired = new();
        private readonly byte[] receive = new byte[65535];
        private readonly FrameObservation observation = new();
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private long previousPump = Stopwatch.GetTimestamp();
        private TimeSpan nextStatus, nextDrive, nextCancelCheck;
        private BotPeer? overflow;
        private ImpairedRoute? overflowRoute;
        private ImpairedRoute? humanRoute;
        private readonly LinkCohort humanLink = new();

        public void Execute()
        {
            Emit("TARGET", new { host = endpoints.HostAddress.ToString(), port = endpoints.Port, bind = endpoints.UpstreamAddress.ToString() });
            StartSeats(0, peers.Length);
            Wait("populate", () => VerifiedFleet() && AllBotsObserved());
            CheckDistinct();
            if (peers.Length == SwarmOptions.MaximumBots)
                CheckCapacity();
            if (options.HumanProxy)
            {
                humanRoute = new ImpairedRoute(endpoints, 0, options.Seed, LinkProfile.Average, humanLink, learnClient: true);
                Emit("HUMAN_PROXY_READY", new { port = humanRoute.Port, hostPort = options.Port, profile = "average" });
            }
            Emit("SATURATED", new { bots = peers.Length, uniquePeerIds = peers.Length, uniquePorts = peers.Length, uniqueServerEndpoints = peers.Length, moved = peers.Length });

            if (options.Human)
            {
                Wait("human admission", () => FullObservation());
                Emit("HUMAN", new { occupied = observation.Count, bots = peers.Length, seat = 0 });
            }
            Hold("peak", TimeSpan.FromSeconds(2));
            if (options.Churn != 0)
                CycleSeats();
            uint beforeSteady = observation.Sequence;
            Hold("steady state", TimeSpan.FromSeconds(3));
            if (!FullObservation() || !SwarmWire.IsNewer(observation.Sequence, beforeSteady))
                throw new InvalidOperationException("A fresh, complete host frame did not contain every required seat.");
            foreach (var bot in peers)
                Cohort(bot!.Seat).AddRtt(bot.RoundTripTime);
            Emit("VERIFIED", new { bots = peers.Length, occupied = observation.Count, moved = peers.Length, rejoined = options.Churn });
            if (options.HoldAtCapacity)
            {
                EmitLinks();
                Emit("HOLDING", new { bots = peers.Length, occupied = observation.Count, humanProxyPort = humanRoute?.Port });
                Wait("holding at capacity", StopRequested, TimeSpan.MaxValue, draining: true, reconnect: true);
            }
            foreach (var bot in peers)
                bot?.BeginClose();
            TimeSpan closesAt = clock.Elapsed + TimeSpan.FromSeconds(1);
            Wait("closing", () => clock.Elapsed >= closesAt, closesAt + TimeSpan.FromSeconds(1), draining: true);
            CloseBots();
            EmitLinks();
            Emit("CLOSED", new { bots = peers.Length });
            if (humanRoute != null)
                RelayHuman();
        }

        private void EmitLinks() => Emit("LINKS", new {
            seed = options.Seed,
            average = average.Summary(options.Bots - options.Impaired),
            impaired = impaired.Summary(options.Impaired),
            humanProxy = humanRoute == null ? null : humanLink.Summary(1)
        });

        private void CheckCapacity()
        {
            using var extra = new BotPeer(SwarmOptions.MaximumBots + 1);
            using var relay = new ImpairedRoute(endpoints, extra.Seat, options.Seed, new LinkProfile(0, 0, 0), new LinkCohort());
            overflow = extra;
            overflowRoute = relay;
            try
            {
                extra.Start(relay.Port);
                relay.SetBotPort(extra.Port);
                Hold("capacity challenge", TimeSpan.FromSeconds(2));
                if (extra.Admitted || !VerifiedFleet() || !AllBotsObserved())
                    throw new InvalidOperationException("The out-of-range bot challenge changed admitted occupancy.");
                Emit("BOT_LIMIT", new { rejectedSeat = SwarmOptions.MaximumBots + 1, admitted = false, assignedTransportId = extra.PeerId });
            }
            finally
            {
                overflow = null;
                overflowRoute = null;
            }
        }

        private void StartSeats(int first, int end)
        {
            for (int offset = first; offset < end;)
            {
                int batchEnd = Math.Min(end, offset + 16);
                for (; offset < batchEnd; ++offset)
                    StartSeat(offset);
                Hold("connect batch", TimeSpan.FromMilliseconds(15));
            }
        }

        private void StartSeat(int index)
        {
            var bot = new BotPeer(checked((byte)(index + 1)), observation, options.Bots == 1);
            peers[index] = bot;
            LinkProfile profile = IsImpaired(bot.Seat) ? LinkProfile.Impaired : LinkProfile.Average;
            int seed = unchecked(options.Seed + recovery[index].Attempts * 7919);
            var route = new ImpairedRoute(endpoints, bot.Seat, seed, profile, Cohort(bot.Seat));
            routes[index] = route;
            bot.Start(route.Port);
            route.SetBotPort(bot.Port);
        }

        private bool VerifiedFleet() => peers.All(peer => peer is { Admitted: true, Moved: true });

        private bool AllBotsObserved()
        {
            if (!observation.HasFrame)
                return false;
            for (int seat = 1; seat <= peers.Length; seat++)
                if (!observation.HasSeat(seat))
                    return false;
            return true;
        }

        private bool FullObservation() => AllBotsObserved() &&
            (options.Human ? observation.Count == peers.Length + 1 && observation.HasSeat(0) :
                observation.Count == peers.Length || observation.Count == peers.Length + 1 && observation.HasSeat(0));

        private void CheckDistinct()
        {
            if (peers.Select(peer => peer!.PeerId).Distinct().Count() != peers.Length ||
                peers.Select(peer => peer!.Port).Distinct().Count() != peers.Length ||
                routes.Select(route => route!.UpstreamPort).Distinct().Count() != peers.Length)
                throw new InvalidOperationException("Accepted bots did not have unique transport IDs and socket ports.");
        }

        private void CycleSeats()
        {
            uint lastFullSequence = observation.Sequence;
            int first = peers.Length - options.Churn;
            for (int i = first; i < peers.Length; i++)
                peers[i]!.BeginClose();

            Wait("churn departures", () => SwarmWire.IsNewer(observation.Sequence, lastFullSequence) &&
                Enumerable.Range(first + 1, options.Churn).All(seat => !observation.HasSeat(seat)));
            Emit("CHURN_LEFT", new { count = options.Churn, occupied = observation.Count });
            for (int i = first; i < peers.Length; i++)
                CloseSeat(i);
            StartSeats(first, peers.Length);
            Wait("churn rejoin", () => VerifiedFleet() && FullObservation());
            CheckDistinct();
            Emit("CHURN_REJOINED", new { count = options.Churn, occupied = observation.Count });
        }

        private void Hold(string phase, TimeSpan duration)
        {
            TimeSpan until = clock.Elapsed + duration;
            Wait(phase, () => clock.Elapsed >= until);
        }

        private void Wait(string phase, Func<bool> completed, TimeSpan? deadline = null, bool draining = false, bool reconnect = false)
        {
            while (!completed())
            {
                if (!draining && StopRequested())
                    throw new OperationCanceledException("The runner requested shutdown.");
                TimeSpan now = clock.Elapsed;
                if (now >= (deadline ?? options.Timeout))
                    throw new TimeoutException($"Timed out during {phase} with {peers.Count(p => p is { Admitted: true })} admitted bots and {observation.Count} observed seats.");
                if (now >= nextStatus)
                {
                    Emit("PROGRESS", new { phase, admitted = peers.Count(p => p is { Admitted: true }), moved = peers.Count(p => p is { Moved: true }), occupied = observation.Count });
                    nextStatus = now + TimeSpan.FromSeconds(1);
                }

                long stamp = Stopwatch.GetTimestamp();
                float elapsed = (float)Stopwatch.GetElapsedTime(previousPump, stamp).TotalMilliseconds;
                previousPump = stamp;
                overflow?.Pump(elapsed);
                overflowRoute?.Pump(stamp, receive);
                humanRoute?.Pump(stamp, receive);
                foreach (ImpairedRoute? route in routes)
                    route?.Pump(stamp, receive);
                for (int index = 0; index < peers.Length; index++)
                {
                    SeatRecovery seatRecovery = recovery[index];
                    if (reconnect && seatRecovery.TryStart(now))
                    {
                        StartSeat(index);
                        Emit("RECONNECT_ATTEMPT", new { seat = index + 1, attempt = seatRecovery.Attempts });
                    }
                    BotPeer? peer = peers[index];
                    if (peer == null)
                        continue;
                    peer.Pump(elapsed);
                    if (peer.Failure != null)
                    {
                        if (!reconnect && !draining || reconnect && !peer.RetryableFailure)
                            throw new InvalidOperationException($"During {phase}: {peer.Failure}");
                        if (reconnect)
                        {
                            observation.Clear();
                            CloseSeat(index);
                            string status = seatRecovery.Schedule(now) ? "RECONNECT_PENDING" : "RECONNECT_EXHAUSTED";
                            Emit(status, new { seat = index + 1, attempts = seatRecovery.Attempts, reason = peer.Failure });
                        }
                        continue;
                    }
                    if (reconnect && peer is { Admitted: true, Moved: true })
                        seatRecovery.ObserveHealthy(now);
                    if (now >= nextDrive)
                        peer.Drive(stamp);
                }
                if (reconnect && peers.All(peer => peer == null) && recovery.All(seat => !seat.Pending))
                    throw new InvalidOperationException("All bot seats disconnected and exhausted their reconnect attempts.");
                if (now >= nextDrive)
                    nextDrive = now + TimeSpan.FromMilliseconds(100);
                Thread.Sleep(2);
            }
        }

        private bool StopRequested()
        {
            if (cancellation.IsCancellationRequested)
                return true;
            if (options.CancelFile == null || clock.Elapsed < nextCancelCheck)
                return false;
            nextCancelCheck = clock.Elapsed + TimeSpan.FromMilliseconds(100);
            return File.Exists(options.CancelFile);
        }

        private bool IsImpaired(int seat) => LinkProfile.IsImpaired(seat, options.Bots, options.Impaired);

        private LinkCohort Cohort(int seat) => IsImpaired(seat) ? impaired : average;

        private void CloseSeat(int index)
        {
            peers[index]?.Dispose();
            peers[index] = null;
            routes[index]?.Dispose();
            routes[index] = null;
        }

        private void RelayHuman()
        {
            while (!cancellation.IsCancellationRequested &&
                (options.CancelFile == null || !File.Exists(options.CancelFile)))
            {
                humanRoute!.Pump(Stopwatch.GetTimestamp(), receive);
                Thread.Sleep(2);
            }
        }

        private void CloseBots()
        {
            for (int i = peers.Length - 1; i >= 0; i--)
                CloseSeat(i);
        }

        public void Dispose()
        {
            CloseBots();
            humanRoute?.Dispose();
            humanRoute = null;
        }
        private static void Emit(string name, object payload) =>
            Console.WriteLine($"EGP_SWARM_{name} {JsonSerializer.Serialize(payload)}");
    }
}
