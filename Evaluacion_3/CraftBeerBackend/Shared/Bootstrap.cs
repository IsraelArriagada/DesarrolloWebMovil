using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Diagnostics.HealthChecks;
using Microsoft.Extensions.Logging;

namespace CraftBeer.Shared;

public static class Bootstrap
{
    /// <summary>
    /// Registra lo común. <paramref name="callers"/> son los servicios que pueden llamar a este
    /// (ej. "orders", "payments"); su clave se lee de SVC_{NOMBRE}_KEY.
    /// </summary>
    public static void AddCommon(this WebApplicationBuilder b, Db db, params string[] callers)
    {
        // Logs legibles de una línea, con hora y el cid de la petición en cada línea (scope).
        b.Logging.ClearProviders();
        b.Logging.AddSimpleConsole(o => { o.SingleLine = true; o.IncludeScopes = true; o.TimestampFormat = "HH:mm:ss.fff "; });
        b.Logging.AddFilter("Microsoft", LogLevel.Warning);
        b.Logging.AddFilter("System.Net.Http", LogLevel.Warning);
        GatewayTrustMiddleware.Callers = callers
            .Select(n => (n, Secrets.Get($"SVC_{n.ToUpperInvariant()}_KEY")))
            .ToArray();
        b.Services.AddSingleton(db);
        // Mejora: ninguna llamada entre servicios puede colgarse indefinidamente (antes: 100 s por defecto).
        b.Services.ConfigureHttpClientDefaults(h => h.ConfigureHttpClient(c => c.Timeout = TimeSpan.FromSeconds(5)));
        b.Services.AddHttpClient();
        b.Services.AddHealthChecks().AddCheck("oracle", () =>
        {
            try { db.Open().Dispose(); return HealthCheckResult.Healthy(); }
            catch (Exception e) { return HealthCheckResult.Unhealthy(e.Message); }
        });
    }

    public static void UseCommon(this WebApplication app)
    {
        // Mismo LoggerFactory que la app: así los logs de la BD heredan el scope "cid=..." de la petición.
        Db.Logger = app.Services.GetRequiredService<ILoggerFactory>().CreateLogger("Persistencia.Oracle");
        app.UseMiddleware<CorrelationMiddleware>();
        app.UseMiddleware<GatewayTrustMiddleware>();
        app.MapHealthChecks("/health");
    }
}
