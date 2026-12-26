#nullable enable
using Gde.Tests;
using Godot;
using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;

namespace Egp.Demo;

public partial class EgpDemo
{
    private const string SmokeCase = "signal-recovery";

    private void StartConfiguredSmoke()
    {
        string[] args = OS.GetCmdlineUserArgs();
        if (args.Contains("--demo-remote-smoke"))
        {
            _autopilot = true;
            GD.Print($"EGP_DEMO_READY version=1 mode={(_link.IsDedicated ? "dedicated" : _link.IsAuthority ? "listen" : "client")} port={_link.BoundPort}");
            RunStandaloneSmoke(DriveRemoteSmoke);
        }
        else if (args.Contains($"--egp-case={SmokeCase}"))
        {
            _autopilot = true;
            GD.Print("EGP_DEMO_READY version=1 mode=matrix");
            EgpTestHarness.RunReplicated(this, SmokeCase, async context =>
            {
                await DriveLocalSmoke((label, condition) => context.Require(condition, label), false);
                return "signal-recovery:jolt3d-contact:three-cores:jolt2d-calibration:landing-pad";
            });
        }
        else if (args.Contains("--demo-smoke"))
        {
            _autopilot = true;
            GD.Print("EGP_DEMO_READY version=1 mode=local");
            bool save = args.Contains("--demo-smoke-save");
            RunStandaloneSmoke(check => DriveLocalSmoke(check, save));
        }
    }

    private async void RunStandaloneSmoke(Func<Action<string, bool>, Task> smoke)
    {
        try
        {
            await smoke((label, condition) =>
            {
                if (!condition)
                    throw new InvalidOperationException(label);
                GD.Print($"[PASS] {label}");
            });
            GetTree().Quit();
        }
        catch (Exception exception)
        {
            GD.Print("EGP_DEMO_RESULT " + JsonSerializer.Serialize(new { status = "failed", reason = exception.Message }));
            GetTree().Quit(1);
        }
    }

    private async Task DriveLocalSmoke(Action<string, bool> check, bool save)
    {
        check("Jolt Physics is active in 2D and 3D",
            Engine.HasSingleton("JoltPhysicsServer2D") && Engine.HasSingleton("JoltPhysicsServer3D"));
        check("solo smoke is running on the local authority", _link.IsAuthority && _link.BoundPort == 0);
        check("the Friflo world owns all four recovery entities", RecoveryEntitiesAreHosted());
        check("the Friflo host delivers one ordered gameplay tick per physics frame", await ObserveHostedPhysics());
        UseControl(false);
        check("the initial use input outside the active relay ring cannot recover it", Run.Recovered == 0);

        _scriptedDrive = Vector2.Right;
        bool blocked = await WaitFor(() => _hitBarrier, 105);
        _scriptedDrive = Vector2.Zero;
        check("rover drive reaches a real Jolt 3D side collision at the pad barrier", blocked && Run.Rover.X is > 1 and < 4.5f);

        for (int index = 0; index < RelayCount; index++)
        {
            check($"rover drives into the {RelayNames[index]} ring", await DriveViaAccessLane(ActiveSite()));
            UseControl(false);
            if (index == DiagnosticRelay)
            {
                check("the Survey Lab core remains locked when its rig first opens", _diagnosticsOpen && Run.Recovered == DiagnosticRelay && !Run.Calibrated);
                for (int frame = 0; frame < 520 && !Run.Calibrated; frame++)
                {
                    if (frame % 48 == 0)
                        UseControl(true);
                    await PhysicsFrame();
                }
                check("Jolt 2D pulse collides with the receiver and unlocks recovery", Run.Calibrated && !_diagnosticsOpen);
                UseControl(false);
            }
            check($"ECS records the {RelayNames[index]} core transition", Run.Recovered == index + 1 && _relays[index].GetComponent<Relay>().Recovered);
        }

        check("securing the third core requires a return to the landing pad", !Run.Complete);
        check("rover drives to the landing pad", await DriveViaAccessLane(Pad));
        UseControl(false);
        check("landing pad use completes the calibrated three-core run", Run.Complete && Run.Calibrated && Run.Recovered == RelayCount);
        if (ClassDB.ClassExists("OpusEncoderStream") && ClassDB.ClassExists("OpusDecoderStream"))
            check("installed Opus round-trips a gameplay audio cue", _signals.OpusCueCount > 0 && _signals.LastOpusPacketBytes > 0);
        check("completion cue drains before test shutdown", await WaitFor(() => !_signals.CuePlaying, 120));
        await PhysicsFrame();
        if (save)
            SaveSmokeRecord(check);
        ReportCompletion("local");
        ResetRun();
        check("restart rebuilds the hosted ECS objectives and clears the Jolt 2D rig", RecoveryEntitiesAreHosted() && Run.Recovered == 0 &&
            !Run.Complete && !Run.Calibrated && !_diagnostics.Calibrated);
    }

    private void SaveSmokeRecord(Action<string, bool> check)
    {
        string allowed = OS.GetEnvironment("EGP_DEMO_SMOKE_USER_ROOT");
        string userFolder = Path.GetFullPath(ProjectSettings.GlobalizePath("user://"));
        check("smoke saving is isolated from ordinary user data", Path.IsPathFullyQualified(allowed) &&
            userFolder.StartsWith(Path.TrimEndingDirectorySeparator(Path.GetFullPath(allowed)) + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase));
        string saved = _records.Save(Run.Recovered, Run.Calibrated, Run.Seconds);
        string summary = _records.ReadSummary();
        check("completed run save reads back three calibrated cores", summary.Contains("3/3 cores", StringComparison.Ordinal) && summary.Contains("· calibrated", StringComparison.Ordinal));
        GD.Print("EGP_DEMO_SAVE " + JsonSerializer.Serialize(new { saved, summary, directory = userFolder }));
    }

    private async Task DriveRemoteSmoke(Action<string, bool> check)
    {
        check("the Friflo world owns the recovery entities in this role", RecoveryEntitiesAreHosted());
        check("the Friflo host delivers one ordered gameplay tick per physics frame", await ObserveHostedPhysics());
        if (_link.IsAuthority)
        {
            check("authority bound an ephemeral LiteNet port", _link.BoundPort > 0);
            check("a remote driver connected to the authority", await WaitFor(() => _link.IsConnected, 850));
            check("remote controls completed the authoritative three-core mission", await WaitFor(() => Run.Complete, 3500));
            check("authority recorded true calibration and return-to-pad state", Run.Calibrated && Run.Recovered == RelayCount && Distance(Run.Rover, Pad) <= ContactRange);
            ReportCompletion("authority");
            await WaitFor(() => !_link.IsConnected, 120);
            return;
        }

        check("client receives authoritative rover state", await WaitFor(() => _link.IsConnected && _receivedState, 850));
        for (int index = 0; index < RelayCount; index++)
        {
            check($"remote drive reaches {RelayNames[index]}", await DriveViaAccessLane(ActiveSite()));
            UseControl(false);
            if (index == DiagnosticRelay)
            {
                check("client receives the open authoritative calibration overlay", await WaitFor(() => _diagnosticsOpen, 100));
                bool sawPulse = false;
                for (int frame = 0; frame < 575 && !Run.Calibrated; frame++)
                {
                    if (frame % 12 == 0 && _mirroredCalibration.Ready && !_mirroredCalibration.InFlight)
                        UseControl(true);
                    sawPulse |= _mirroredCalibration.InFlight && _mirroredCalibration.PuckX > 50;
                    await PhysicsFrame();
                }
                check("client observes the authoritative puck moving through the mirrored lane", sawPulse);
                check("remote pulses complete the authoritative Jolt 2D rig", Run.Calibrated);
                UseControl(false);
            }
            check($"client receives authoritative core {index + 1}", await WaitFor(() => Run.Recovered > index, 90));
        }
        check("remote drive returns to the landing pad", await DriveViaAccessLane(Pad));
        UseControl(false);
        check("client receives authoritative completion", await WaitFor(() => Run.Complete, 100));
        check("remote completion cue drains before client shutdown", await WaitFor(() => !_signals.CuePlaying, 120));
        await PhysicsFrame();
        ReportCompletion("client");
    }

    private bool RecoveryEntitiesAreHosted() => _world.GetParent() == this && _world.Store.Count == RelayCount + 1 &&
        ReferenceEquals(_expedition.Store, _world.Store) && _relays.All(relay => ReferenceEquals(relay.Store, _world.Store));

    private async Task<bool> ObserveHostedPhysics()
    {
        const int Frames = 8;
        long previous = 0;
        int count = 0;
        bool ordered = true;
        void Observe(double delta, long tick)
        {
            ordered &= double.IsFinite(delta) && delta > 0 && (count == 0 || tick == previous + 1);
            previous = tick;
            count++;
        }

        await PhysicsFrame();
        _world.PhysicsTick += Observe;
        try
        {
            for (int i = 0; i < Frames; i++)
                await PhysicsFrame();
            return ordered && count == Frames;
        }
        finally
        {
            _world.PhysicsTick -= Observe;
        }
    }

    private async Task<bool> DriveNear(Vector3 site)
    {
        for (int frame = 0; frame < 630; frame++)
        {
            Vector2 offset = new(site.X - Run.Rover.X, site.Z - Run.Rover.Z);
            if (offset.Length() < 1.88f)
            {
                _scriptedDrive = Vector2.Zero;
                return true;
            }
            _scriptedDrive = Mathf.Abs(offset.X) >= Mathf.Abs(offset.Y)
                ? new Vector2(Mathf.Sign(offset.X), 0)
                : new Vector2(0, Mathf.Sign(offset.Y));
            await PhysicsFrame();
        }
        _scriptedDrive = Vector2.Zero;
        GD.Print($"EGP_DEMO_NAVIGATION_TIMEOUT site={site} rover={Run.Rover} role={_link.Status}");
        return false;
    }

    private async Task<bool> DriveViaAccessLane(Vector3 site) =>
        await DriveNear(new Vector3(site.X, 0, Run.Rover.Z)) && await DriveNear(site);

    private async Task<bool> WaitFor(Func<bool> condition, int frames)
    {
        for (int i = 0; i < frames && !condition(); i++)
            await PhysicsFrame();
        return condition();
    }

    private async Task PhysicsFrame() => await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

    private void ReportCompletion(string role) => GD.Print("EGP_DEMO_RESULT " + JsonSerializer.Serialize(new
    {
        status = "passed", role, recovered = Run.Recovered, calibrated = Run.Calibrated, complete = Run.Complete,
        opusCues = _signals.OpusCueCount, limbo = _signals.UsesLimboAI, fastNoise2 = _signals.UsesFastNoise2,
    }));
}
