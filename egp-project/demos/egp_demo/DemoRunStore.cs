#nullable enable
using System;
using System.Globalization;
using System.IO;
using Godot;
using GodotArray = Godot.Collections.Array;
using GodotDictionary = Godot.Collections.Dictionary;

namespace Egp.Demo;

public partial class DemoRunStore : Node
{
    private const string SummaryPath = "user://signal_recovery_run.json";
    private const string HistoryPath = "user://signal_recovery_history.duckdb";
    private const string GlazeClass = "GlazeJSON";
    private const string DuckDbClass = "DuckDBDatabase";
    private const string GpuiClass = "GpuiView";
    private const int SummaryVersion = 1;
    private const int TotalCores = 3;

    private CanvasLayer? _inspection;
    private Control? _nativeDisplayCheck;

    public string Save(int recovered, bool calibrated, double seconds)
    {
        if (!ValidRun(recovered, seconds))
            return "Run could not be saved because its core count or time is invalid.";

        using var summary = new GodotDictionary
        {
            ["version"] = SummaryVersion,
            ["recovered"] = recovered,
            ["calibrated"] = calibrated,
            ["seconds"] = seconds,
        };
        string path = ProjectSettings.GlobalizePath(SummaryPath);
        string temporaryPath = $"{path}.{Guid.NewGuid():N}.tmp";
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllText(temporaryPath, Encode(summary));
            File.Move(temporaryPath, path, overwrite: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            try
            {
                File.Delete(temporaryPath);
            }
            catch (Exception cleanupError) when (cleanupError is IOException or UnauthorizedAccessException)
            {
                GD.PushWarning($"Signal Recovery could not remove its temporary save file. {cleanupError.Message}");
            }
            GD.PushWarning($"Signal Recovery could not save the run summary. {error.Message}");
            return "Run summary could not be saved.";
        }

        return AppendHistory(recovered, calibrated, seconds);
    }

    public string ReadSummary()
    {
        string json;
        try
        {
            json = File.ReadAllText(ProjectSettings.GlobalizePath(SummaryPath));
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
            return "No recovery run saved yet.";
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return "Run summary could not be read.";
        }

        using Variant decoded = Decode(json);
        if (decoded.VariantType != Variant.Type.Dictionary)
            return "Saved run summary is invalid.";

        using var summary = decoded.AsGodotDictionary();
        if (!TryNumber(summary, "version", out double version) || version != SummaryVersion ||
            !TryNumber(summary, "recovered", out double recovered) || !TryNumber(summary, "seconds", out double seconds) ||
            !ValidRun(recovered, seconds) || !summary.TryGetValue("calibrated", out Variant calibrated) ||
            calibrated.VariantType != Variant.Type.Bool)
            return "Saved run summary is invalid.";

        string calibration = calibrated.AsBool() ? "calibrated" : "calibration incomplete";
        return string.Create(CultureInfo.InvariantCulture, $"Last run · {recovered:0}/{TotalCores} cores · {calibration} · {seconds:0.0} s");
    }

    public string ToggleDiagnostics()
    {
        if (_inspection is not null)
        {
            _nativeDisplayCheck?.Call("close").Dispose();
            _nativeDisplayCheck = null;
            _inspection.Hide();
            _inspection.QueueFree();
            _inspection = null;
            return "Run inspection closed.";
        }
        if (!IsInsideTree() || DisplayServer.GetName() == "headless")
            return "Run inspection requires a game window.";

        _inspection = new CanvasLayer { Layer = 20 };
        AddChild(_inspection);
        var panel = new PanelContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        _inspection.AddChild(panel);
        panel.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.TopRight);
        panel.OffsetTop = 76;
        panel.OffsetRight = -20;
        panel.OffsetLeft = -350;

        var margin = new MarginContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        panel.AddChild(margin);
        foreach (string side in new[] { "left", "right", "top", "bottom" })
            margin.AddThemeConstantOverride($"margin_{side}", 12);
        var contents = new VBoxContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        margin.AddChild(contents);
        var header = new HBoxContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        contents.AddChild(header);
        header.AddChild(new Label { Text = "Run inspection", SizeFlagsHorizontal = Control.SizeFlags.ExpandFill });
        var close = new Button { Text = "Close", FocusMode = Control.FocusModeEnum.None };
        close.Pressed += () => ToggleDiagnostics();
        header.AddChild(close);
        contents.AddChild(new Label { Text = ReadSummary(), AutowrapMode = TextServer.AutowrapMode.WordSmart });
        if (ReadHistoryCount() is long count)
            contents.AddChild(new Label { Text = $"Local history · {count} saved runs" });

        if (OperatingSystem.IsWindows())
            AddNativeDisplayCheck(contents);

        return "Run inspection opened.";
    }

    private static bool ValidRun(double recovered, double seconds) =>
        recovered >= 0 && recovered <= TotalCores && recovered == Math.Truncate(recovered) &&
        double.IsFinite(seconds) && seconds >= 0;

    private static bool TryNumber(GodotDictionary dictionary, string key, out double number)
    {
        if (dictionary.TryGetValue(key, out Variant value) && value.VariantType is Variant.Type.Int or Variant.Type.Float)
        {
            number = value.AsDouble();
            return true;
        }
        number = 0;
        return false;
    }

    private static GodotObject? InstantiateOptional(string className)
    {
        if (!ClassDB.ClassExists(className) || !ClassDB.CanInstantiate(className))
            return null;
        using Variant instance = ClassDB.Instantiate(className);
        return instance.AsGodotObject();
    }

    private static string Encode(GodotDictionary summary)
    {
        using GodotObject? glaze = InstantiateOptional(GlazeClass);
        if (glaze is not null)
        {
            using Variant json = glaze.Call("stringify", summary, false);
            if (json.VariantType == Variant.Type.String && json.AsString() is { Length: > 0 } text)
                return text;
        }
        return Json.Stringify(summary, fullPrecision: true);
    }

    private static Variant Decode(string json)
    {
        using GodotObject? glaze = InstantiateOptional(GlazeClass);
        if (glaze is not null && !json.Contains('\0'))
        {
            Variant result = glaze.Call("parse", json);
            if (result.VariantType == Variant.Type.Dictionary)
                return result;
            result.Dispose();
        }
        using var parser = new Json();
        return parser.Parse(json) == Error.Ok ? parser.Data : default;
    }

    private static string AppendHistory(int recovered, bool calibrated, double seconds)
    {
        using GodotObject? database = InstantiateOptional(DuckDbClass);
        if (database is null)
            return "Run summary saved.";

        using Variant opened = database.Call("open", HistoryPath, false);
        if (!opened.AsBool())
            return "Run summary saved. Local history could not be opened.";

        try
        {
            using var schema = Statement(database, "execute", """
                CREATE TABLE IF NOT EXISTS recovery_runs (
                    recovered BIGINT NOT NULL, calibrated BOOLEAN NOT NULL, seconds DOUBLE NOT NULL,
                    completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """);
            if (Succeeded(schema))
            {
                using var inserted = Statement(database, "execute",
                    "INSERT INTO recovery_runs (recovered, calibrated, seconds) VALUES (?, ?, ?)",
                    recovered, calibrated, seconds);
                if (Succeeded(inserted))
                    return "Run summary saved and added to local history.";
            }
            return "Run summary saved. Local history could not be updated.";
        }
        finally
        {
            database.Call("close").Dispose();
        }
    }

    private static long? ReadHistoryCount()
    {
        if (!Godot.FileAccess.FileExists(HistoryPath))
            return null;
        using GodotObject? database = InstantiateOptional(DuckDbClass);
        if (database is null)
            return null;
        using Variant opened = database.Call("open", HistoryPath, true);
        if (!opened.AsBool())
            return null;

        try
        {
            using var result = Statement(database, "query", "SELECT count(*) FROM recovery_runs");
            if (!Succeeded(result))
                return null;
            using var rows = result["rows"].AsGodotArray();
            using var row = rows[0].AsGodotArray();
            return row[0].AsInt64();
        }
        finally
        {
            database.Call("close").Dispose();
        }
    }

    private static GodotDictionary Statement(GodotObject database, string method, string sql, params Variant[] values)
    {
        using var parameters = new GodotArray(values);
        using Variant result = database.Call(method, sql, parameters);
        return result.AsGodotDictionary();
    }

    private static bool Succeeded(GodotDictionary result) =>
        result.TryGetValue("ok", out Variant ok) && ok.AsBool();

    private void AddNativeDisplayCheck(VBoxContainer contents)
    {
        if (InstantiateOptional(GpuiClass) is not Control view)
            return;

        var title = new Label { Text = "GPUI native display check" };
        contents.AddChild(title);
        view.CustomMinimumSize = new Vector2(0, 112);
        contents.AddChild(view);
        using Variant opened = view.Call("open", "Signal Recovery display check");
        if (opened.AsInt32() == (int)Error.Ok)
        {
            _nativeDisplayCheck = view;
        }
        else
        {
            view.Hide();
            view.QueueFree();
            title.Text = "GPUI native display check unavailable";
        }
    }
}
