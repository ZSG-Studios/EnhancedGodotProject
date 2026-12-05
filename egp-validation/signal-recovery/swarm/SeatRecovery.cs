namespace Egp.Validation;

internal sealed class SeatRecovery(int seat)
{
    private const int MaxAttempts = 5;
    private TimeSpan? readyAt, healthySince;
    public int Attempts { get; private set; }
    public bool Pending => readyAt.HasValue;

    public bool Schedule(TimeSpan now)
    {
        healthySince = null;
        if (Attempts == MaxAttempts)
            return false;
        int seconds = 1 << Math.Min(Attempts, 3);
        readyAt = now + TimeSpan.FromMilliseconds(seconds * 1000 + seat * 17 % 750);
        return true;
    }

    public bool TryStart(TimeSpan now)
    {
        if (readyAt is not TimeSpan due || now < due)
            return false;
        readyAt = null;
        Attempts++;
        return true;
    }

    public void ObserveHealthy(TimeSpan now)
    {
        if (Attempts == 0)
            return;
        healthySince ??= now;
        if (now - healthySince >= TimeSpan.FromSeconds(5))
            Attempts = 0;
    }
}
