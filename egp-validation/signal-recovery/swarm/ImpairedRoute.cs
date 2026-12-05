using System.Buffers;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;

namespace Egp.Validation;

internal readonly record struct LinkProfile(int OneWayMilliseconds, int JitterMilliseconds, int LossPermille)
{
    public static LinkProfile Average => new(23, 4, 5);
    public static LinkProfile Impaired => new(95, 22, 40);

    public static bool IsImpaired(int seat, int bots, int impaired) =>
        seat * impaired / bots != (seat - 1) * impaired / bots;
}

internal sealed class LinkSampler(LinkProfile profile, int seed)
{
    private readonly Random random = new(seed);

    public (bool Drop, int DelayMs) Next() =>
        (random.Next(1000) < profile.LossPermille,
            profile.OneWayMilliseconds + random.Next(-profile.JitterMilliseconds, profile.JitterMilliseconds + 1));
}

internal sealed class LinkCounters
{
    public long Sent { get; private set; }
    public long Dropped { get; private set; }
    public long Forwarded { get; private set; }
    public long UnsentAtClose { get; private set; }

    public void Scheduled(bool dropped)
    {
        Sent++;
        if (dropped)
            Dropped++;
    }

    public void Delivered() => Forwarded++;
    public void Abandoned() => UnsentAtClose++;

    public object Summary() => new { sent = Sent, dropped = Dropped, forwarded = Forwarded, unsentAtClose = UnsentAtClose };
}

internal sealed class LinkCohort
{
    public LinkCounters ToHost { get; } = new();
    public LinkCounters FromHost { get; } = new();
    private readonly List<int> rtt = [];
    public void AddRtt(int milliseconds)
    {
        if (milliseconds > 0)
            rtt.Add(milliseconds);
    }

    public object Summary(int bots) => new
    {
        bots, toHost = ToHost.Summary(), fromHost = FromHost.Summary(),
        rttSamples = rtt.Count, meanRttMs = rtt.Count == 0 ? 0 : Math.Round(rtt.Average(), 2),
        minRttMs = rtt.Count == 0 ? 0 : rtt.Min(), maxRttMs = rtt.Count == 0 ? 0 : rtt.Max(),
    };
}

internal sealed class ImpairedRoute : IDisposable
{
    private const int QueueLimit = 2_048;
    private readonly record struct Datagram(byte[] Data, int Length, bool ToHost);
    private readonly Socket local, upstream;
    private readonly IPEndPoint host;
    private readonly LinkSampler toHost, fromHost;
    private readonly LinkCohort counters;
    private readonly bool learnClient;
    private readonly PriorityQueue<Datagram, long> due = new();
    private IPEndPoint? bot;
    private EndPoint remote = new IPEndPoint(IPAddress.Any, 0);

    public int Port => ((IPEndPoint)local.LocalEndPoint!).Port;
    public int UpstreamPort => ((IPEndPoint)upstream.LocalEndPoint!).Port;

    public ImpairedRoute(RelayEndpoints endpoints, int seat, int seed, LinkProfile profile, LinkCohort counters, bool learnClient = false)
    {
        host = new IPEndPoint(endpoints.HostAddress, endpoints.Port);
        toHost = new LinkSampler(profile, unchecked(seed * 1009 + seat * 92821 + 1));
        fromHost = new LinkSampler(profile, unchecked(seed * 1009 + seat * 92821 + 2));
        this.counters = counters;
        this.learnClient = learnClient;
        local = Bind(IPAddress.Loopback);
        try
        {
            upstream = endpoints.UpstreamAddress.Equals(IPAddress.Loopback) ? local : Bind(endpoints.UpstreamAddress);
        }
        catch
        {
            local.Dispose();
            throw;
        }
    }

    private static Socket Bind(IPAddress address)
    {
        var socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp) { Blocking = false };
        try
        {
            socket.Bind(new IPEndPoint(address, 0));
            return socket;
        }
        catch
        {
            socket.Dispose();
            throw;
        }
    }

    public void SetBotPort(int port) => bot = new IPEndPoint(IPAddress.Loopback, port);

    public void Pump(long timestamp, Span<byte> receive)
    {

        while (due.TryPeek(out Datagram packet, out long deadline) && deadline <= timestamp)
        {
            EndPoint destination = packet.ToHost ? host : bot!;
            Socket socket = packet.ToHost ? upstream : local;
            try
            {
                socket.SendTo(packet.Data.AsSpan(0, packet.Length), SocketFlags.None, destination);
            }
            catch (SocketException error) when (error.SocketErrorCode is SocketError.WouldBlock or SocketError.NoBufferSpaceAvailable)
            {
                break;
            }
            due.Dequeue();
            Counter(packet.ToHost).Delivered();
            ArrayPool<byte>.Shared.Return(packet.Data);
        }

        bool shared = ReferenceEquals(local, upstream);
        Receive(local, acceptClient: true, acceptHost: shared, timestamp, receive);
        if (!shared)
            Receive(upstream, acceptClient: false, acceptHost: true, timestamp, receive);
    }

    private void Receive(Socket socket, bool acceptClient, bool acceptHost, long timestamp, Span<byte> receive)
    {
        for (int scanned = 0; scanned < 128 && socket.Poll(0, SelectMode.SelectRead); scanned++)
        {
            int length;
            try
            {
                length = socket.ReceiveFrom(receive, SocketFlags.None, ref remote);
            }
            catch (SocketException error) when (error.SocketErrorCode is SocketError.WouldBlock or SocketError.ConnectionReset)
            {
                break;
            }
            if (acceptClient && bot == null && learnClient && remote is IPEndPoint endpoint &&
                endpoint.Address.Equals(IPAddress.Loopback) && !endpoint.Equals(host))
            {
                bot = new IPEndPoint(endpoint.Address, endpoint.Port);
            }
            if (bot == null || Classify(remote, bot, host, acceptClient, acceptHost) is not bool outgoing)
                continue;
            var (drop, delay) = (outgoing ? toHost : fromHost).Next();
            LinkCounters count = Counter(outgoing);
            count.Scheduled(drop);
            if (drop)
                continue;

            if (due.Count >= QueueLimit)
                throw new InvalidOperationException("The UDP delay queue exceeded its capacity.");
            byte[] saved = ArrayPool<byte>.Shared.Rent(length);
            receive[..length].CopyTo(saved);
            due.Enqueue(new Datagram(saved, length, outgoing), timestamp + delay * Stopwatch.Frequency / 1000);
        }
    }

    public void Dispose()
    {
        local.Dispose();
        if (!ReferenceEquals(local, upstream))
            upstream.Dispose();
        while (due.TryDequeue(out Datagram datagram, out _))
        {
            Counter(datagram.ToHost).Abandoned();
            ArrayPool<byte>.Shared.Return(datagram.Data);
        }
    }

    // A known source port is insufficient. Match the address, port and socket side.
    internal static bool? Classify(EndPoint source, IPEndPoint client, IPEndPoint host, bool acceptClient, bool acceptHost)
    {
        if (acceptHost && source.Equals(host))
            return false;
        return acceptClient && source.Equals(client) ? true : null;
    }

    private LinkCounters Counter(bool hostBound) => hostBound ? counters.ToHost : counters.FromHost;
}
