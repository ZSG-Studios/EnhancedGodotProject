#nullable enable
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Gde.Tests;
using Godot;
using VariantArray = Godot.Collections.Array;
using VariantDictionary = Godot.Collections.Dictionary;

namespace EGP.Tests;

public partial class DuckDbMatrixLevel : Node
{
    private const string NativeClass = "DuckDBDatabase";
    private const int StressRows = 4096;

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "duckdb", RunFixture);

    private static async Task<string> RunFixture(EgpTestContext context)
    {
        await context.NextFrame();
        if (!ClassDB.ClassExists(NativeClass) || !ClassDB.CanInstantiate(NativeClass))
            context.Skip("DuckDB optional addon unavailable");

        using var database = CreateDatabase();
        context.Check("new connection is closed", !database.Call("is_open").AsBool());
        string version = database.Call("get_library_version").AsString();
        context.Check("the native library reports its version", version.Length > 0);
        context.Require(database.Call("open", "", false).AsBool(), "opens an in-memory connection");
        context.Check("the connection reports open", database.Call("is_open").AsBool());

        long value = 9_007_199_254_740_993L + (uint)context.Seed;
        const string text = "雪と絵 café";
        byte[] blob = [0, 128, 255, 17];
        using var typed = Statement(database, "query",
            "SELECT ?::BOOLEAN AS flag, ?::BIGINT AS big, ?::DOUBLE AS ratio, ?::VARCHAR AS label, ?::BLOB AS payload, ?::BIGINT AS missing",
            true, value, 0.125, text, blob, default);
        context.Require(typed["ok"].AsBool(), "query binds all supported scalar parameters");
        using var columns = typed["columns"].AsGodotArray();
        using var types = typed["column_types"].AsGodotArray();
        context.Check("ordered column names and SQL types survive materialization",
            columns.Select(x => x.AsString()).SequenceEqual(new[] { "flag", "big", "ratio", "label", "payload", "missing" }) &&
            types.Select(x => x.AsString()).SequenceEqual(new[] { "BOOLEAN", "BIGINT", "DOUBLE", "VARCHAR", "BLOB", "BIGINT" }));
        using var rows = typed["rows"].AsGodotArray();
        context.Require(rows.Count == 1, "typed query returns a single row");
        using var row = rows[0].AsGodotArray();
        context.Require(row.Count == 6, "typed query returns all six requested values");
        context.Check("Boolean, Int64, double, UTF-8 text, blob and SQL null survive round trip",
            row[0].VariantType == Variant.Type.Bool && row[0].AsBool() &&
            row[1].VariantType == Variant.Type.Int && row[1].AsInt64() == value &&
            row[2].VariantType == Variant.Type.Float && row[2].AsDouble() == 0.125 &&
            row[3].AsString() == text && row[4].AsByteArray().SequenceEqual(blob) && row[5].VariantType == Variant.Type.Nil);

        Execute(context, database, "CREATE TABLE stress_data (id BIGINT, datum BIGINT)");
        long multiplier = 1 + (context.Seed & 127);
        context.Check("prepared insert reports 4,096 affected rows",
            Execute(context, database, "INSERT INTO stress_data SELECT i, i * ? FROM range(4096) AS r(i)", multiplier) == StressRows);
        long sum = ReadLong(context, database, "SELECT SUM(datum)::BIGINT FROM stress_data");
        context.Check("all 4,096 seeded rows contribute to the reference sum",
            sum == multiplier * (StressRows - 1L) * StressRows / 2);
        using var bad = Statement(database, "query", "SELECT CAST(? AS BIGINT)");
        string error = bad["error"].AsString();
        context.Check("missing parameter is rejected and exposed through get_last_error",
            !bad["ok"].AsBool() && error.Length > 0 && database.Call("get_last_error").AsString() == error);
        database.Call("close").Dispose();
        context.Check("close clears the connection while detached result data survives",
            !database.Call("is_open").AsBool() && row[1].AsInt64() == value);

        long committed = CheckFile(context, value);
        return string.Create(CultureInfo.InvariantCulture, $"duckdb-v1;version={version};rows={StressRows};sum={sum};committed={committed}");
    }

    private static long CheckFile(EgpTestContext context, long value)
    {
        DirectoryInfo directory = Directory.CreateTempSubdirectory("egp-duckdb-matrix-");
        string path = Path.Combine(directory.FullName, "matrix.duckdb");
        try
        {
            using var writer = CreateDatabase();
            using var peer = CreateDatabase();
            bool opened = writer.Call("open", path, false).AsBool();
            context.Require(opened, $"opens a temporary database file: {writer.Call("get_last_error").AsString()}");
            Execute(context, writer, "CREATE TABLE ledger (id BIGINT PRIMARY KEY, amount BIGINT)");
            Execute(context, writer, "INSERT INTO ledger VALUES (1, ?)", value);
            context.Require(peer.Call("open", path, false).AsBool(), "opens an independent connection to the same file");
            context.Require(writer.Call("begin_transaction").AsBool(), "begins the writer transaction");
            Execute(context, writer, "UPDATE ledger SET amount = ? WHERE id = 1", value + 10);
            context.Check("peer sees the committed value while the writer has an open transaction",
                ReadLong(context, peer, "SELECT amount FROM ledger") == value);
            context.Require(writer.Call("commit").AsBool(), "commits the write");
            context.Check("peer observes the committed write", ReadLong(context, peer, "SELECT amount FROM ledger") == value + 10);
            context.Require(writer.Call("begin_transaction").AsBool(), "begins a second transaction to roll back");
            Execute(context, writer, "DELETE FROM ledger");
            context.Require(writer.Call("rollback").AsBool(), "rolls back the delete");
            writer.Call("close").Dispose();
            peer.Call("close").Dispose();
            context.Require(peer.Call("open", path, true).AsBool(), "reopens on disk in read-only mode");
            long persisted = ReadLong(context, peer, "SELECT amount FROM ledger");
            context.Check("the committed value persists after rollback and reopen", persisted == value + 10);
            using var rejected = Statement(peer, "execute", "DELETE FROM ledger");
            context.Check("read-only mode rejects writes", !rejected["ok"].AsBool() && rejected["error"].AsString().Length > 0);
            return persisted;
        }
        finally
        {
            File.Delete(path + ".wal");
            File.Delete(path);
            directory.Delete();
        }
    }

    private static GodotObject CreateDatabase()
    {
        using Variant instance = ClassDB.Instantiate(NativeClass);
        return instance.AsGodotObject() ?? throw new InvalidOperationException("Could not instantiate DuckDBDatabase.");
    }

    private static long Execute(EgpTestContext context, GodotObject db, string sql, params Variant[] values)
    {
        using var result = Statement(db, "execute", sql, values);
        context.Require(result["ok"].AsBool(), $"executes {sql}: {result["error"].AsString()}");
        return result["rows_changed"].AsInt64();
    }

    private static long ReadLong(EgpTestContext context, GodotObject db, string sql)
    {
        using var result = Statement(db, "query", sql);
        context.Require(result["ok"].AsBool(), $"reads {sql}: {result["error"].AsString()}");
        using var rows = result["rows"].AsGodotArray();
        context.Require(rows.Count == 1, "aggregate query produces one row");
        using var row = rows[0].AsGodotArray();
        return row[0].AsInt64();
    }

    private static VariantDictionary Statement(GodotObject db, string method, string sql, params Variant[] values)
    {
        using var parameters = new VariantArray(values);
        using Variant result = db.Call(method, sql, parameters);
        return result.AsGodotDictionary();
    }
}
