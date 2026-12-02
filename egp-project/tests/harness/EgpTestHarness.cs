#nullable enable

using System;
using System.Diagnostics;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;

namespace Gde.Tests;

public enum EgpTestRole
{
    Local,
    ListenServer,
    DedicatedServer,
    Client,
}

public sealed class EgpTestContext
{
    private readonly Node _owner;
    private readonly string _readyFile;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly TimeSpan _budget;
    private bool _ready;

    internal EgpTestContext(Node owner, string caseId, string[] arguments)
    {
        _owner = owner;
        CaseId = caseId;
        string startCase = ReadArgument(arguments, "case", caseId);
        if (startCase != CaseId)
            throw new ArgumentException($"Scene declares case '{CaseId}' but the runner selected '{startCase}'.");

        Mode = ReadArgument(arguments, "mode", "local");
        RunId = ReadArgument(arguments, "run", "");
        _readyFile = ReadArgument(arguments, "ready-file", "");
        Seed = int.Parse(ReadArgument(arguments, "seed", "1729"), System.Globalization.CultureInfo.InvariantCulture);
        Port = int.Parse(ReadArgument(arguments, "port", "0"), System.Globalization.CultureInfo.InvariantCulture);
        int timeout = int.Parse(ReadArgument(arguments, "timeout-seconds", "90"),
            System.Globalization.CultureInfo.InvariantCulture);
        if (timeout is < 1 or > 1800)
            throw new ArgumentException("The EGP test timeout must be between 1 and 1800 seconds.");
        _budget = TimeSpan.FromSeconds(timeout);
        Role = (Mode, ReadArgument(arguments, "role", "local")) switch
        {
            ("local", "local") => EgpTestRole.Local,
            ("listen", "server") => EgpTestRole.ListenServer,
            ("dedicated", "server") => EgpTestRole.DedicatedServer,
            ("listen" or "dedicated", "client") when Port is > 0 and <= ushort.MaxValue => EgpTestRole.Client,
            _ => throw new ArgumentException("Invalid EGP test mode, role, or port."),
        };
    }

    public string CaseId { get; }
    public string Mode { get; }
    public string RunId { get; }
    public int Seed { get; }
    public int Port { get; }
    public EgpTestRole Role { get; }
    public int PeerCount => Mode switch { "listen" => 2, "dedicated" => 1, _ => 0 };
    public bool IsHarnessRun => RunId.Length != 0;
    internal bool IsServer => Role is EgpTestRole.ListenServer or EgpTestRole.DedicatedServer;
    internal string RoleName => Role switch
    {
        EgpTestRole.Local => "local",
        EgpTestRole.Client => "client",
        _ => "server",
    };
    internal int Passed { get; private set; }
    internal int Failed { get; private set; }
    internal string? FirstFailure { get; private set; }
    internal string? Fingerprint { get; set; }
    internal bool HasSignaledReady => _ready;
    internal TimeSpan RemainingTime => _budget - _clock.Elapsed;

    public void Check(string label, bool condition)
    {
        if (condition)
            Passed++;
        else
        {
            Failed++;
            FirstFailure ??= label;
        }
        GD.Print($"[{(condition ? "PASS" : "FAIL")}] {CaseId}/{RoleName}: {label}");
    }

    public void Require(bool condition, string label)
    {
        Check(label, condition);
        if (!condition)
            throw new EgpTestAssertionException(label);
    }

    public void Skip(string reason)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(reason);
        throw new EgpTestSkipException(reason);
    }

    public async Task NextFrame() => await _owner.ToSignal(_owner.GetTree(), SceneTree.SignalName.ProcessFrame);

    public void SignalReady(int boundPort)
    {
        if (!IsServer || _ready || boundPort is < 1 or > ushort.MaxValue)
            throw new InvalidOperationException("A server must signal readiness once with its bound UDP port.");

        string marker = JsonSerializer.Serialize(new
        {
            version = 1, caseId = CaseId, mode = Mode, role = RoleName, runId = RunId, port = boundPort,
        });
        if (IsHarnessRun && _readyFile.Length != 0)
        {
            string temporary = _readyFile + ".tmp";
            System.IO.File.WriteAllText(temporary, marker);
            System.IO.File.Move(temporary, _readyFile);
        }
        _ready = true;
        GD.Print("EGP_TEST_READY " + marker);
    }

    private static string ReadArgument(string[] arguments, string name, string defaultValue)
    {
        string prefix = $"--egp-{name}=";
        string? value = arguments.SingleOrDefault(argument => argument.StartsWith(prefix, StringComparison.Ordinal));
        return value is null ? defaultValue : value[prefix.Length..];
    }
}

internal sealed class EgpTestSkipException(string message) : Exception(message);
internal sealed class EgpTestAssertionException(string message) : Exception(message);

public static class EgpTestHarness
{
    public static async void Run(Node owner, string caseId, Func<EgpTestContext, Task> scenario)
    {
        EgpTestContext? context = null;
        string? message = null;
        string status = "failed";
        var timer = Stopwatch.StartNew();
        try
        {
            context = new EgpTestContext(owner, caseId, OS.GetCmdlineUserArgs());
            await scenario(context);
            if (context.IsServer && !context.HasSignaledReady && context.Failed == 0)
                context.Check("server published a bound loopback port", false);
            if (context.Passed + context.Failed == 0)
                context.Check("the scenario executed at least one assertion", false);
            status = context.Failed == 0 ? "passed" : "failed";
        }
        catch (EgpTestSkipException exception)
        {
            status = context?.Failed > 0 ? "failed" : "skipped";
            message = exception.Message;
        }
        catch (EgpTestAssertionException exception)
        {
            message = context?.FirstFailure ?? exception.Message;
        }
        catch (Exception exception)
        {
            message = exception.ToString();
            context?.Check("scenario completed without an exception", false);
        }

        GD.Print("EGP_TEST_RESULT " + JsonSerializer.Serialize(new
        {
            version = 1, caseId, mode = context?.Mode, role = context?.RoleName, runId = context?.RunId,
            seed = context?.Seed, status, passed = context?.Passed ?? 0, failed = context?.Failed ?? 0,
            elapsedMs = timer.ElapsedMilliseconds, fingerprint = context?.Fingerprint, message,
        }));
        if (context?.IsHarnessRun == true || OS.GetCmdlineUserArgs().Any(arg => arg.StartsWith("--egp-run=", StringComparison.Ordinal)))
            owner.GetTree().Quit(status == "failed" ? 1 : 0);
    }

    public static void RunReplicated(Node owner, string caseId, Func<EgpTestContext, Task<string>> scenario) =>
        Run(owner, caseId, context => EgpTestReplication.Run(owner, context, scenario));
}
