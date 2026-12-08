#nullable enable

using System;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using Godot;

namespace Gde.Tests;

public partial class EgpHarnessSmoke : Node
{
    public override void _Ready()
    {
        string? control = OS.GetCmdlineUserArgs()
            .SingleOrDefault(argument => argument.StartsWith("--egp-harness-control=", StringComparison.Ordinal));
        if (control != null)
            EgpTestHarness.Run(this, "harness-smoke", context => RunControl(context, control[22..]));
        else
            EgpTestHarness.RunReplicated(this, "harness-smoke", Run);
    }

    private async Task<string> Run(EgpTestContext context)
    {
        await context.NextFrame();
        context.Check("loopback port belongs to the external client role",
            context.Role == EgpTestRole.Client ? context.Port > 0 : context.Port == 0);
        CheckContextBoundaries(context);
        if (context.Role == EgpTestRole.Local)
            await global::SocketFreeNetworkContracts.RunEmbedded(this, context);
        uint token = unchecked((uint)context.Seed * 1664525 + 1013904223);
        return token.ToString(CultureInfo.InvariantCulture);
    }

    private void CheckContextBoundaries(EgpTestContext context)
    {
        bool Rejects<T>(params string[] arguments) where T : Exception
        {
            try { _ = new EgpTestContext(this, "harness-control", arguments); }
            catch (T) { return true; }
            return false;
        }

        context.Check("context refuses a scene/runner case mismatch",
            Rejects<ArgumentException>("--egp-case=another-case"));
        context.Check("context refuses unknown modes and incompatible roles",
            Rejects<ArgumentException>("--egp-mode=invalid") &&
            Rejects<ArgumentException>("--egp-mode=local", "--egp-role=server"));
        context.Check("client context refuses missing, zero and overflowing UDP ports",
            Rejects<ArgumentException>("--egp-mode=listen", "--egp-role=client") &&
            Rejects<ArgumentException>("--egp-mode=dedicated", "--egp-role=client", "--egp-port=0") &&
            Rejects<ArgumentException>("--egp-mode=listen", "--egp-role=client", "--egp-port=65536"));
        context.Check("context refuses out-of-range time budgets",
            Rejects<ArgumentException>("--egp-timeout-seconds=0") &&
            Rejects<ArgumentException>("--egp-timeout-seconds=1801"));
        context.Check("context refuses repeated argument keys",
            Rejects<InvalidOperationException>("--egp-seed=1", "--egp-seed=2"));
        var client = new EgpTestContext(this, "harness-control",
            ["--egp-mode=listen", "--egp-role=client", "--egp-port=65535", "--egp-timeout-seconds=1"]);
        context.Check("valid boundary client retains its actual assigned role and port",
            client.Role == EgpTestRole.Client && client.Port == 65535);
    }

    // Explicit fault modes exercise the real Run result/exit boundary in a disposable
    // process. The focused server oracle must expect failure; never run as normal rows.
    private static Task RunControl(EgpTestContext context, string control)
    {
        switch (control)
        {
            case "empty": break;
            case "check": context.Check("intentional false control", false); break;
            case "require": context.Require(false, "intentional Require control"); break;
            case "exception": throw new InvalidOperationException("intentional exception control");
            case "fail-then-skip":
                context.Check("intentional failure before skip", false);
                context.Skip("intentional skip after failure control");
                break;
            case "skip": context.Skip("intentional clean skip control"); break;
            default: throw new ArgumentException($"Unknown harness control '{control}'.");
        }
        return Task.CompletedTask;
    }
}
