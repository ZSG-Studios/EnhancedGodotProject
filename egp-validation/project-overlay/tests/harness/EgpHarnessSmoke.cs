using System.Globalization;
using System.Threading.Tasks;
using Godot;

namespace Gde.Tests;

public partial class EgpHarnessSmoke : Node
{
    public override void _Ready() => EgpTestHarness.RunReplicated(this, "harness-smoke", Run);

    private static async Task<string> Run(EgpTestContext context)
    {
        await context.NextFrame();
        context.Check("loopback port belongs to the external client role",
            context.Role == EgpTestRole.Client ? context.Port > 0 : context.Port == 0);
        int peers = context.Mode switch { "listen" => 2, "dedicated" => 1, _ => 0 };
        context.Check("declared topology has the correct number of clients", context.PeerCount == peers);
        uint token = unchecked((uint)context.Seed * 1664525 + 1013904223);
        return token.ToString(CultureInfo.InvariantCulture);
    }
}
