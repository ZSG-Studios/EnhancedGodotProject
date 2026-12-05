using System.Net;
using System.Net.Sockets;

namespace Egp.Validation;

internal sealed record RelayEndpoints(IPAddress HostAddress, IPAddress UpstreamAddress, int Port)
{
    public bool IsLoopback => IPAddress.IsLoopback(HostAddress);

    public static IPAddress ParseAddress(string value)
    {
        if (!IPAddress.TryParse(value, out IPAddress? address) || address.AddressFamily != AddressFamily.InterNetwork ||
            address.ToString() != value || address.GetAddressBytes()[0] is 0 or >= 224)
            throw new ArgumentException($"Expected a unicast IPv4 address, received '{value}'.");
        return address;
    }

    public static RelayEndpoints Resolve(IPAddress host, IPAddress? bind, int port)
    {
        bool loopback = IPAddress.IsLoopback(host);
        if (bind != null && IPAddress.IsLoopback(bind) != loopback)
            throw new ArgumentException("The host and --bind must both be loopback or both use a LAN interface.");
        if (bind != null || loopback)
            return new(host, bind ?? IPAddress.Loopback, port);

        // Ask the OS which local address routes to this peer. UDP Connect selects
        // an endpoint without sending a datagram.
        using var probe = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
        probe.Connect(new IPEndPoint(host, port));
        if (probe.LocalEndPoint is not IPEndPoint local || IPAddress.IsLoopback(local.Address))
            throw new InvalidOperationException($"No LAN IPv4 route to {host}. Supply --bind if needed.");
        return new(host, local.Address, port);
    }
}
