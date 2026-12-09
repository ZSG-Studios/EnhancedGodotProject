using Godot;
using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Security.Cryptography;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.Json;
using GArray = Godot.Collections.Array;

// Actual-engine scene leaf. Parent owns scene/project, SDK compilation and run.
// Reads tracker identities for this SDK; does not alter private tracker state.
public partial class ArrayDisposeProbe : Node
{
    private const int Expected = 14;
    private readonly List<object> _results = new();
    private int _failures;
    private static readonly FieldInfo WeakField = typeof(GArray).GetField(
        "_weakReferenceToSelf", BindingFlags.Instance | BindingFlags.NonPublic)
        ?? throw new InvalidOperationException("Actual Array weak-reference field absent");
    private static ConcurrentDictionary<WeakReference<IDisposable>, byte> Tracker =>
        (ConcurrentDictionary<WeakReference<IDisposable>, byte>)(typeof(GArray).Assembly
            .GetType("Godot.DisposablesTracker", throwOnError: true)!
            .GetProperty("OtherInstances", BindingFlags.Static | BindingFlags.NonPublic)!
            .GetValue(null) ?? throw new InvalidOperationException("Actual disposable tracker absent"));
    private static WeakReference<IDisposable>? Weak(GArray array) =>
        (WeakReference<IDisposable>?)WeakField.GetValue(array);
    private static void Require(bool condition, string reason)
    {
        if (!condition) throw new InvalidOperationException(reason);
    }
    private static GArray Populated()
    {
        var array = new GArray();
        using var value = (Variant)17;
        array.Add(value);
        return array;
    }
    private static WeakReference<IDisposable> Registration(GArray array)
    {
        var key = Weak(array) ?? throw new InvalidOperationException("Array has no registration token");
        Require(Tracker.ContainsKey(key), "Array token absent from actual tracker");
        Require(key.TryGetTarget(out var target) && ReferenceEquals(target, array), "Token points to wrong owner");
        return key;
    }
    private static void StorageReleased(GArray array, WeakReference<IDisposable> key)
    {
        Require(array.Count == 0 && !array.IsReadOnly, "Disposed native storage remains observable");
        Require(!Tracker.ContainsKey(key), "Disposed token remains registered");
    }
    private static void Released(GArray array, WeakReference<IDisposable> key)
    {
        StorageReleased(array, key);
        Require(Weak(array) is null, "Successfully removed token was not cleared");
    }
    private static void Cleanup(GArray? array)
    {
        if (array is null) return;
        try
        {
            // The old repeat-dispose failure already removed the token/native
            // storage. Do not retry that invalid unregister during test cleanup.
            var key = Weak(array);
            if (key is not null && Tracker.ContainsKey(key)) array.Dispose();
        }
        finally
        {
            // Makes predecessor Dispose(false)->Dispose(true) failure reportable
            // rather than allowing its stale token to throw again in finalization.
            GC.SuppressFinalize(array);
        }
    }
    private void Check(string name, Action action)
    {
        try
        {
            action();
            _results.Add(new { name, status = "PASS" });
            GD.Print("[PASS] ArrayDisposeProbe: " + name);
        }
        catch (Exception error)
        {
            _failures++;
            _results.Add(new { name, status = "FAIL", error = error.ToString() });
            GD.Print("[FAIL] ArrayDisposeProbe: " + name + ": " + error);
        }
    }
    private static void Repeated(bool first, bool second)
    {
        var array = Populated();
        try
        {
            var key = Registration(array);
            array.Dispose(first);
            StorageReleased(array, key);
            array.Dispose(second);
            Released(array, key);
        }
        finally { Cleanup(array); }
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void ConstructorMustThrow(Func<GArray> create, Type exceptionType)
    {
        GArray? unexpected = null;
        bool expected = false;
        try { unexpected = create(); }
        catch (Exception error) when (error.GetType() == exceptionType) { expected = true; }
        finally { Cleanup(unexpected); }
        Require(expected, "Constructor did not throw expected " + exceptionType.Name);
    }
    private static HashSet<WeakReference<IDisposable>> Snapshot() => new(Tracker.Keys);
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static List<WeakReference<IDisposable>> NewArrayKeys(HashSet<WeakReference<IDisposable>> before) =>
        Tracker.Keys.Where(key => !before.Contains(key) && key.TryGetTarget(out var value) && value is GArray).ToList();
    private static void CollectFinalizers()
    {
        GC.Collect();
        GC.WaitForPendingFinalizers();
        GC.Collect();
    }
    private sealed class ConstructionError : Exception { }
    private sealed class ThrowingCollection(HashSet<WeakReference<IDisposable>> before) : IEnumerable<Variant>
    {
        public readonly List<WeakReference<IDisposable>> Created = new();
        public IEnumerator<Variant> GetEnumerator()
        {
            // Capture the actual partially constructed Array token while its
            // foreach constructor is active, before it throws to the caller.
            Created.AddRange(NewArrayKeys(before));
            yield return (Variant)23;
            throw new ConstructionError();
        }
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (WeakReference<GArray>, WeakReference<IDisposable>) FinalizableOwner()
    {
        var array = Populated();
        return (new WeakReference<GArray>(array), Registration(array));
    }
    public override void _Ready()
    {
        Check("clr11", () => Require(System.Environment.Version.Major == 11, "Expected CLR11"));
        Check("ordinary-registration", () =>
        {
            var array = Populated();
            try { Registration(array); Require(array.Count == 1, "Ordinary Add/Count failed"); }
            finally { Cleanup(array); }
        });
        Check("public-dispose-twice", () =>
        {
            var array = Populated();
            try
            {
                var key = Registration(array);
                array.Dispose();
                StorageReleased(array, key);
                array.Dispose();
                Released(array, key);
            }
            finally { Cleanup(array); }
        });
        Check("dispose-false-true", () => Repeated(false, true));
        Check("dispose-true-false", () => Repeated(true, false));
        Check("dispose-false-false", () => Repeated(false, false));
        Check("dispose-true-true", () => Repeated(true, true));
        Check("managed-alias-cleanup", () =>
        {
            var array = Populated();
            var alias = array;
            try
            {
                var key = Registration(array);
                Require(ReferenceEquals(Weak(alias), key), "Managed alias acquired a distinct token");
                array.Dispose();
                alias.Dispose();
                Released(alias, key);
            }
            finally { Cleanup(array); }
        });
        Check("native-reference-alias-lifetime", () =>
        {
            var owner = Populated();
            GArray? alias = null;
            try
            {
                using Variant carrier = owner;
                alias = carrier.AsGodotArray();
                Require(!ReferenceEquals(owner, alias), "Variant conversion did not create independent wrapper");
                var first = Registration(owner);
                var second = Registration(alias);
                Require(!ReferenceEquals(first, second), "Independent wrappers share a tracker token");
                owner.Dispose();
                Require(alias.Count == 1, "Disposing one wrapper destroyed a live native-reference alias");
                using var value = alias[0];
                Require(value.AsInt64() == 17, "Native alias data changed after owner disposal");
                alias.Dispose();
                alias.Dispose();
                Released(owner, first);
                Released(alias, second);
            }
            finally { Cleanup(alias); Cleanup(owner); }
        });
        Check("using-lifetime", () =>
        {
            GArray array;
            WeakReference<IDisposable> key;
            using (array = Populated()) { key = Registration(array); }
            StorageReleased(array, key);
        });
        Check("null-variant-array-constructor", () =>
        {
            var before = Snapshot();
            ConstructorMustThrow(() => new GArray((Variant[])null!), typeof(ArgumentNullException));
            Require(NewArrayKeys(before).Count == 0, "Null Variant[] constructor allocated/tracked an Array");
        });
        Check("null-enumerable-constructor-cleanup", () =>
        {
            var before = Snapshot();
            ConstructorMustThrow(() => new GArray((IEnumerable<Variant>)null!), typeof(ArgumentNullException));
            var created = NewArrayKeys(before);
            CollectFinalizers();
            Require(created.All(key => !Tracker.ContainsKey(key)), "Failed enumerable constructor retained a tracker token");
        });
        Check("throwing-enumerable-constructor-cleanup", () =>
        {
            var collection = new ThrowingCollection(Snapshot());
            ConstructorMustThrow(() => new GArray(collection), typeof(ConstructionError));
            Require(collection.Created.Count == 1, "Did not observe actual constructor-owned Array token");
            CollectFinalizers();
            Require(collection.Created.All(key => !Tracker.ContainsKey(key)), "Partial Array constructor retained its token after finalization");
        });
        Check("ordinary-finalizer-lifetime", () =>
        {
            var (owner, key) = FinalizableOwner();
            CollectFinalizers();
            Require(!owner.TryGetTarget(out _), "Unreachable Array owner remained alive after finalization");
            Require(!Tracker.ContainsKey(key), "Array finalizer left its token registered");
        });
        Require(_results.Count == Expected, "Probe control count drifted");
        string godotSharpLocation = typeof(GArray).Assembly.Location;
        string godotSharpSha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(godotSharpLocation))).ToLowerInvariant();
        GD.Print("ARRAY_DISPOSE_RESULT " + JsonSerializer.Serialize(new {
            schema = 1, probe = nameof(ArrayDisposeProbe), status = _failures == 0 ? "passed" : "failed",
            tests = _results.Count, expected = Expected, failures = _failures,
            runtime = System.Environment.Version.ToString(), godotSharp = typeof(GArray).Assembly.FullName,
            godotSharpLocation, godotSharpSha256,
            scope = "actual Array/native storage and tracker; sequential lifetime only", cases = _results
        }));
        GetTree().Quit(_failures == 0 ? 0 : 1);
    }
}
