#nullable enable
using Godot;
using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

/// <summary>Collects the incomplete color and depth diagnostics for one isolated shadow session.</summary>
public static class ForwardShadowHarness
{
    [Flags]
    public enum MissingEvidence
    {
        DepthDispatchTarget = 1,
        DepthWriteGeneration = 2,
        FinalColorWriteGeneration = 4,
        ReceiverMask = 8,
        ColorEncoding = 16,
    }

    public sealed record IncompleteObservation(ForwardShadowPair.UnverifiedObservation Observation)
    {
        // Borrowed identity from the depth callback, available only after Pair confirms it.
        public Rid? MatchedDispatchTarget
        {
            get
            {
                if ((Observation.Missing & ForwardShadowPair.MissingEvidence.DepthDispatchTarget) != 0)
                    return null;

                Rid observed = Observation.Depth.DispatchTarget;
                return observed.IsValid && observed == Observation.Producer.ExpectedTarget ? observed : null;
            }
        }

        public MissingEvidence Missing
        {
            get
            {
                var missing = MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration |
                    MissingEvidence.ReceiverMask | MissingEvidence.ColorEncoding;
                if (MatchedDispatchTarget is null)
                    missing |= MissingEvidence.DepthDispatchTarget;
                return missing;
            }
        }
    }

    // Call on the scene thread. Keep the tree and its frame pump alive until this task settles.
    public static async Task<IReadOnlyList<IncompleteObservation>> CaptureAsync(
        ForwardShadowPhases phases, TimeSpan readbackDeadline, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(phases);
        cancellationToken.ThrowIfCancellationRequested();

        var pair = new ForwardShadowPair(readbackDeadline, cancellationToken);
        var observations = new List<IncompleteObservation>(3);
        try
        {
            await phases.CaptureAsync(color =>
            {
                // Consume the precise color observation before advancing to the next phase.
                observations.Add(new IncompleteObservation(pair.TakeUnverified(color)));
            }, pair);

            if (observations.Count != 3 || observations[2].Observation.Producer.Phase != "restored")
                throw new InvalidOperationException("Expected off, on and restored shadow observations.");

            cancellationToken.ThrowIfCancellationRequested();
            return observations.AsReadOnly();
        }
        catch
        {
            observations.Clear();
            throw;
        }
    }
}
