using Microsoft.Extensions.Logging;
using Oracle.ManagedDataAccess.Client;
using System.Data;
using System.Diagnostics;
using System.Text.RegularExpressions;

namespace CraftBeer.Shared;

/// <summary>Acceso a Oracle con consultas parametrizadas y stored procedures.</summary>
public class Db(string connectionString)
{
    /// <summary>Logger de persistencia (Evaluación 3): cada consulta o modificación queda en el log del servicio
    /// con el esquema, la sentencia (sin valores: van como parámetros), las filas y el tiempo. Lo asigna UseCommon.</summary>
    public static ILogger? Logger;
    readonly string schema = Regex.Match(connectionString, "User Id=([^;]+)").Groups[1].Value.ToUpperInvariant();

    static string Short(string sql)
    {
        var s = Regex.Replace(sql, @"\s+", " ").Trim();
        return s.Length > 140 ? s[..140] + "…" : s;
    }

    internal static void LogSql(string schema, string kind, string sql, string result, long ms, bool tx = false) =>
        Logger?.LogInformation("BD {Schema}{Tx} {Kind}: {Sql} -> {Result} ({Ms} ms)", schema, tx ? " [tx]" : "", kind, Short(sql), result, ms);

    public OracleConnection Open()
    {
        var c = new OracleConnection(connectionString);
        c.Open();
        return c;
    }

    static OracleCommand Prepare(OracleConnection c, OracleTransaction? tx, string sql, (string, object?)[] p)
    {
        var cmd = c.CreateCommand();
        cmd.BindByName = true;
        cmd.CommandText = sql;
        // ODP.NET: un comando creado desde una conexión con transacción abierta participa en ella automáticamente.
        foreach (var (n, v) in p) cmd.Parameters.Add(new OracleParameter(n, v ?? DBNull.Value));
        return cmd;
    }

    static async Task<List<Dictionary<string, object?>>> Read(OracleCommand cmd)
    {
        using var r = await cmd.ExecuteReaderAsync();
        var list = new List<Dictionary<string, object?>>();
        while (await r.ReadAsync())
        {
            var row = new Dictionary<string, object?>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < r.FieldCount; i++) row[r.GetName(i)] = r.IsDBNull(i) ? null : r.GetValue(i);
            list.Add(row);
        }
        return list;
    }

    static async Task<Dictionary<string, string?>> Call(OracleConnection c, OracleTransaction? tx, string sp,
        (string, object?)[] ins, (string, OracleDbType, int)[] outs)
    {
        using var cmd = c.CreateCommand();
        cmd.BindByName = true;
        cmd.CommandType = CommandType.StoredProcedure;
        cmd.CommandText = sp;
        foreach (var (n, v) in ins) cmd.Parameters.Add(new OracleParameter(n, v ?? DBNull.Value));
        foreach (var (n, t, s) in outs)
            cmd.Parameters.Add(new OracleParameter(n, t, s, null, ParameterDirection.Output));
        await cmd.ExecuteNonQueryAsync();
        var res = new Dictionary<string, string?>();
        foreach (var (n, _, _) in outs)
        {
            var v = cmd.Parameters[n].Value;
            res[n] = v is Oracle.ManagedDataAccess.Types.INullable { IsNull: true } ? null : v?.ToString();
        }
        return res;
    }

    // ---------- Operaciones sueltas (autocommit) ----------

    public async Task<List<Dictionary<string, object?>>> QueryAsync(string sql, params (string, object?)[] p)
    {
        var sw = Stopwatch.StartNew();
        using var c = Open();
        using var cmd = Prepare(c, null, sql, p);
        var rows = await Read(cmd);
        LogSql(schema, "CONSULTA", sql, $"{rows.Count} fila(s)", sw.ElapsedMilliseconds);
        return rows;
    }

    /// <summary>Igual que QueryAsync pero sin log (sondeos periódicos de workers, para no llenar el log).</summary>
    public async Task<List<Dictionary<string, object?>>> QuietQueryAsync(string sql, params (string, object?)[] p)
    {
        using var c = Open();
        using var cmd = Prepare(c, null, sql, p);
        return await Read(cmd);
    }

    public async Task<int> ExecAsync(string sql, params (string, object?)[] p)
    {
        var sw = Stopwatch.StartNew();
        using var c = Open();
        using var cmd = Prepare(c, null, sql, p);
        var n = await cmd.ExecuteNonQueryAsync();
        LogSql(schema, "MODIFICACIÓN", sql, $"{n} fila(s) afectada(s), COMMIT", sw.ElapsedMilliseconds);
        return n;
    }

    /// <summary>Ejecuta un SP. Parámetros OUT: pasar (nombre, OracleDbType, tamaño) en outs; se devuelven por nombre.</summary>
    public async Task<Dictionary<string, string?>> CallAsync(string sp,
        (string, object?)[] ins, (string, OracleDbType, int)[] outs)
    {
        var sw = Stopwatch.StartNew();
        using var c = Open();
        var r = await Call(c, null, sp, ins, outs);
        LogSql(schema, "PROCEDIMIENTO", sp, Outs(r), sw.ElapsedMilliseconds);
        return r;
    }

    static string Outs(Dictionary<string, string?> r) =>
        r.Count == 0 ? "OK" : "OK " + string.Join(", ", r.Select(kv => $"{kv.Key}={kv.Value}"));

    // ---------- Transacciones (mejora: integridad de operaciones de varios pasos) ----------

    /// <summary>
    /// Ejecuta <paramref name="work"/> en UNA transacción: si termina bien se hace COMMIT;
    /// si lanza una excepción se hace ROLLBACK y la excepción se propaga. Nunca queda a medias.
    /// </summary>
    public async Task<T> InTransactionAsync<T>(Func<Tx, Task<T>> work)
    {
        var sw = Stopwatch.StartNew();
        using var c = Open();
        using var tx = c.BeginTransaction();
        Logger?.LogInformation("BD {Schema} [tx] BEGIN TRANSACTION", schema);
        try
        {
            var result = await work(new Tx(c, tx, schema));
            tx.Commit();
            Logger?.LogInformation("BD {Schema} [tx] COMMIT ({Ms} ms)", schema, sw.ElapsedMilliseconds);
            return result;
        }
        catch (Exception e)
        {
            try { tx.Rollback(); } catch { /* la conexión pudo caerse: Oracle revierte solo */ }
            Logger?.LogWarning("BD {Schema} [tx] ROLLBACK por {Error}", schema, e.GetType().Name);
            throw;
        }
    }

    /// <summary>Contexto de una transacción abierta.</summary>
    public sealed class Tx(OracleConnection c, OracleTransaction t, string schema)
    {
        public async Task<List<Dictionary<string, object?>>> QueryAsync(string sql, params (string, object?)[] p)
        {
            var sw = Stopwatch.StartNew();
            using var cmd = Prepare(c, t, sql, p);
            var rows = await Read(cmd);
            LogSql(schema, "CONSULTA", sql, $"{rows.Count} fila(s)", sw.ElapsedMilliseconds, tx: true);
            return rows;
        }

        public async Task<int> ExecAsync(string sql, params (string, object?)[] p)
        {
            var sw = Stopwatch.StartNew();
            using var cmd = Prepare(c, t, sql, p);
            var n = await cmd.ExecuteNonQueryAsync();
            LogSql(schema, "MODIFICACIÓN", sql, $"{n} fila(s) afectada(s)", sw.ElapsedMilliseconds, tx: true);
            return n;
        }

        public async Task<Dictionary<string, string?>> CallAsync(string sp,
            (string, object?)[] ins, (string, OracleDbType, int)[] outs)
        {
            var sw = Stopwatch.StartNew();
            var r = await Call(c, t, sp, ins, outs);
            LogSql(schema, "PROCEDIMIENTO", sp, Outs(r), sw.ElapsedMilliseconds, tx: true);
            return r;
        }
    }
}

public static class Conn
{
    public static string For(string user, string pwdVar) =>
        $"User Id={user};Password={Secrets.Get(pwdVar)};Data Source={Environment.GetEnvironmentVariable("ORACLE_HOST") ?? "oracle"}:1521/XEPDB1;Connection Timeout=15";
}

public static class OracleErrors
{
    /// <summary>ORA-00001: violación de restricción única.</summary>
    public static bool IsUniqueViolation(this OracleException e) => e.Number == 1;
}
