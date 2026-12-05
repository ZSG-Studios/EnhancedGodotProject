#nullable enable
using Godot;

namespace Egp.Demo;

public partial class EgpDemo
{
    private DemoLink _link = null!;
    private Vector2 _remoteDrive;
    private bool _receivedState;
    private string _networkStatus = string.Empty;

    private void InitializeLink()
    {
        _link = new DemoLink();
        _link.InputReceived += HandleRemoteInput;
        _link.StateReceived += ApplyRemoteState;
        _link.CalibrationReceived += ApplyRemoteCalibration;
        InitializeSwarm();
        _networkStatus = _link.Status;
        if (!_link.IsAuthority)
            _keys.Text = "MOUSE  Aim     WASD  Drive     E  Use     C  Pulse     M  Mute     TAB  Records";
        PublishRun();
    }

    private void PublishRun()
    {
        if (_link.BoundPort == 0)
            return;
        _link.Publish(Run.Rover.X, Run.Rover.Z, Run.Recovered, Run.Calibrated, Run.Complete);
        var rig = _diagnostics.CaptureCalibration(_diagnosticsOpen);
        _link.PublishCalibration(rig.Open, rig.Ready, rig.InFlight, rig.Missed, rig.GateY, rig.PuckX, rig.PuckY);
    }

    private void ApplyRemoteCalibration(bool open, bool ready, bool inFlight, bool missed, float gateY, float puckX, float puckY)
    {
        _diagnostics.ApplyCalibration(new DemoCalibrationState(open, ready, inFlight, missed, gateY, puckX, puckY));
        if (open != _diagnosticsOpen)
        {
            if (open)
            {
                ShowDiagnostics();
                SetFeedback("The host rig is live. Use C when its indicator turns green.", 0);
            }
            else
            {
                CloseDiagnostics();
            }
        }
    }

    private void HandleRemoteInput(float x, float z, bool pulse)
    {
        _remoteDrive = new Vector2(x, z).LimitLength();
        if (!pulse)
            return;
        if (_diagnosticsOpen)
            _diagnostics.Pulse();
        else
            Interact();
    }

    private void ApplyRemoteState(float x, float z, int recovered, bool calibrated, bool complete)
    {
        bool calibrationChanged = calibrated && !Run.Calibrated;
        int previous = Run.Recovered;
        bool wasComplete = Run.Complete;
        Vector2 delta = new(x - Run.Rover.X, z - Run.Rover.Z);
        if (_receivedState && delta.LengthSquared() > 0.02f)
            _roverModel.Rotation = new Vector3(0, Mathf.Atan2(-delta.X, -delta.Y), 0);

        Run.Rover = new Vector3(x, 0.04f, z);
        if (!_receivedState || delta.LengthSquared() > 100f)
            _rover.Position = Run.Rover;
        _receivedState = true;
        Run.Recovered = recovered;
        Run.Calibrated = calibrated;
        Run.Complete = complete;
        for (int index = 0; index < RelayCount; index++)
            _relays[index].GetComponent<Relay>().Recovered = index < recovered;
        if (complete && !wasComplete)
        {
            SetFeedback("Recovery confirmed by host.", 2);
        }
        else if (recovered > previous)
        {
            SetFeedback($"{RelayNames[recovered - 1]} core secured.", 2);
        }
        else if (calibrationChanged)
        {
            SetFeedback("Host calibrated the rig. Press E to secure the Survey Lab core.", 1);
        }
    }
}
