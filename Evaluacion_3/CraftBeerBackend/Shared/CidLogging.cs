using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Logging.Console;

namespace CraftBeer.Shared;

/// <summary>Identificador de correlación de la petición en curso (fluye por async/await).</summary>
public static class Cid
{
    static readonly AsyncLocal<string?> _cur = new();
    public static string? Current { get => _cur.Value; set => _cur.Value = value; }
}

/// <summary>
/// Formato de log de una línea, legible en `docker compose logs` (Evaluación 3):
///   HH:mm:ss.fff nivel: Categoria cid=web-1a2b3c4d5e6f mensaje
/// Sin SpanId/TraceId/ConnectionId: solo el cid que viaja desde el navegador.
/// </summary>
public sealed class CidConsoleFormatter() : ConsoleFormatter("cid")
{
    public override void Write<TState>(in LogEntry<TState> e, IExternalScopeProvider? scopes, TextWriter w)
    {
        var msg = e.Formatter?.Invoke(e.State, e.Exception);
        if (msg is null) return;
        var lvl = e.LogLevel switch
        {
            LogLevel.Information => "info", LogLevel.Warning => "warn", LogLevel.Error => "fail",
            LogLevel.Critical => "crit", LogLevel.Debug => "dbug", _ => "trce"
        };
        var cat = e.Category;
        var i = cat.LastIndexOf('.');
        if (i >= 0) cat = cat[(i + 1)..];
        var cid = Cid.Current;
        var ex = e.Exception is null ? "" : $" | {e.Exception.GetType().Name}: {e.Exception.Message}";
        w.WriteLine($"{DateTime.Now:HH:mm:ss.fff} {lvl}: {cat}{(cid is null ? "" : " cid=" + cid)} {msg}{ex}");
    }
}

public static class CidLoggingExt
{
    public static void UseCidLogging(this WebApplicationBuilder b)
    {
        b.Logging.ClearProviders();
        b.Logging.AddConsole(o => o.FormatterName = "cid");
        b.Logging.AddConsoleFormatter<CidConsoleFormatter, ConsoleFormatterOptions>();
        b.Logging.AddFilter("Microsoft", LogLevel.Warning);
        b.Logging.AddFilter("System.Net.Http", LogLevel.Warning);
    }
}
