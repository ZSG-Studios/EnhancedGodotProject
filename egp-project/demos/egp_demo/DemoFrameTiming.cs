#nullable enable
using System;

namespace Egp.Demo;

internal sealed class DemoFrameTiming
{
    private readonly double[] _samples = new double[8192];
    private readonly double[] _sorted = new double[8192];
    private int _cursor;
    private int _count;
    private double _total;

    public void Add(double milliseconds)
    {
        if (!double.IsFinite(milliseconds) || milliseconds <= 0)
            return;

        _total += milliseconds - _samples[_cursor];
        _samples[_cursor] = milliseconds;
        _cursor = (_cursor + 1) % _samples.Length;
        _count = Math.Min(_count + 1, _samples.Length);
    }

    public (double AverageMs, double OnePercentMs, double PointOnePercentMs) Measure()
    {
        if (_count == 0)
            return (double.NaN, double.NaN, double.NaN);

        Array.Copy(_samples, _sorted, _count);
        Array.Sort(_sorted, 0, _count);
        return (_total / _count, SlowTailMean(100), SlowTailMean(1000));
    }

    private double SlowTailMean(int denominator)
    {
        if (_count < denominator)
            return double.NaN;

        int count = (_count + denominator - 1) / denominator;
        double total = 0;
        for (int i = _count - count; i < _count; i++)
            total += _sorted[i];
        return total / count;
    }
}
