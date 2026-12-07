using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Diagnostics.HealthChecks;

namespace CraftBeer.Shared;

public static class Bootstrap
{
    /// <summary>
    /// Registra lo común. <paramref name="callers"/> son los servicios que pueden llamar a este
    /// (ej. "orders", "payments"); su clave se lee de SVC_{NOMBRE}_KEY.
    /// </summary>
    public static void AddCommon(this WebApplicationBuilder b, Db db, params string[] callers)
    {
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
        app.UseMiddleware<CorrelationMiddleware>();
        app.UseMiddleware<GatewayTrustMiddleware>();
        app.MapHealthChecks("/health");
    }
}
