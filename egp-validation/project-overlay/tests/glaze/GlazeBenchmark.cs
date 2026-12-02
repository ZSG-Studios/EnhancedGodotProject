using System;
using System.Diagnostics;
using System.Linq;
using System.Text;
using System.Text.Json;
using Godot;
using Dictionary = Godot.Collections.Dictionary;

public partial class GlazeBenchmark : Node
{
    private sealed record Item(string Kind, int Count);
    private sealed record Actor(long Id, string Name, float[] Position, Item[] Inventory);
    private sealed record Save(int Version, Actor[] Actors);

    public override void _Ready()
    {
        try
        {
            Run();
            GetTree().Quit();
        }
        catch (Exception error)
        {
            GD.PushError(error.ToString());
            GetTree().Quit(1);
        }
    }

    private static void Run()
    {
        var save = new Save(1, Enumerable.Range(1, 512).Select(i => new Actor(i, $"Actor {i} 雪",
            [i * 0.125f, 2.5f, -i * 0.25f], [new("Stone", 12), new("Ore", i % 7), new("Torch", 3)])).ToArray());
        var actors = new Godot.Collections.Array();
        foreach (Actor actor in save.Actors)
        {
            var items = new Godot.Collections.Array();
            var position = new Godot.Collections.Array { actor.Position[0], actor.Position[1], actor.Position[2] };
            foreach (Item item in actor.Inventory)
                items.Add(new Dictionary { ["Kind"] = item.Kind, ["Count"] = item.Count });

            actors.Add(new Dictionary
            {
                ["Id"] = actor.Id, ["Name"] = actor.Name, ["Position"] = position, ["Inventory"] = items,
            });
        }

        using Variant value = new Dictionary { ["Version"] = save.Version, ["Actors"] = actors };
        using var json = ClassDB.Instantiate("GlazeJSON").AsGodotObject();
        using var beve = ClassDB.Instantiate("GlazeBEVE").AsGodotObject();

        MeasureText("glaze-json", () => WriteJson(json, value), data => CountActors(json.Call("parse", data)));
        MeasureText("godot-json", () => Godot.Json.Stringify(value, sortKeys: false),
            data => CountActors(Godot.Json.ParseString(data)));
        Measure("glaze-beve", () => WriteBeve(beve, value), data => CountActors(beve.Call("decode", data)), data => data.Length);
        var options = new JsonSerializerOptions { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
        Measure("dotnet-typed-json", () => JsonSerializer.SerializeToUtf8Bytes(save, options),
            data => JsonSerializer.Deserialize<Save>(data, options)?.Actors.Length ?? 0, data => data.Length);
    }

    private static string WriteJson(GodotObject codec, Variant value)
    {
        using Variant encoded = codec.Call("stringify", value);
        return encoded.AsString();
    }

    private static byte[] WriteBeve(GodotObject codec, Variant value)
    {
        using Variant encoded = codec.Call("encode", value);
        return encoded.AsByteArray();
    }

    private static int CountActors(Variant value)
    {
        using (value)
        {
            if (value.VariantType != Variant.Type.Dictionary)
                return 0;
            using Variant actors = value.AsGodotDictionary()["Actors"];
            return actors.AsGodotArray().Count;
        }
    }

    private static void MeasureText(string label, Func<string> write, Func<string, int> read) =>
        Measure(label, write, read, Encoding.UTF8.GetByteCount);

    private static void Measure<T>(string label, Func<T> write, Func<T, int> read, Func<T, int> length)
    {
        const int iterations = 12;
        for (int i = 0; i < 4; i++)
            RequireActorCount(read(write()));

        T input = write();
        double[] writeMs = new double[5];
        double[] readMs = new double[5];
        for (int sample = 0; sample < writeMs.Length; sample++)
        {
            var timer = Stopwatch.StartNew();
            for (int iteration = 0; iteration < iterations; iteration++)
                write();
            writeMs[sample] = timer.Elapsed.TotalMilliseconds / iterations;

            timer.Restart();
            for (int iteration = 0; iteration < iterations; iteration++)
                RequireActorCount(read(input));
            readMs[sample] = timer.Elapsed.TotalMilliseconds / iterations;
        }

        Array.Sort(writeMs);
        Array.Sort(readMs);
        GD.Print(FormattableString.Invariant(
            $"GLAZE_BENCH {label} bytes={length(input)} write_ms={writeMs[2]:F3} read_ms={readMs[2]:F3} iterations={iterations} samples=5"));
    }

    private static void RequireActorCount(int count)
    {
        if (count != 512)
            throw new InvalidOperationException($"Expected 512 actors in each benchmark read, received {count}.");
    }
}
