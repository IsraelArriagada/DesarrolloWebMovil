using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Logging;

namespace CraftBeer.Shared;

/// <summary>Propaga/crea X-Correlation-Id y lo escribe en los logs.</summary>
public class CorrelationMiddleware(RequestDelegate next, ILogger<CorrelationMiddleware> log)
{
    public const string Header = "X-Correlation-Id";
    public async Task Invoke(HttpContext ctx)
    {
        var id = ctx.Request.Headers[Header].FirstOrDefault() ?? Guid.NewGuid().ToString("N");
        ctx.Items[Header] = id;
        ctx.Response.Headers[Header] = id;
        // Scope de texto: con IncludeScopes cada línea de log de esta petición (incluidas las de la BD) lleva "cid=...".
        using (log.BeginScope("cid={Cid}", id))
        {
            var path = ctx.Request.Path.Value ?? "";
            if (path.StartsWith("/health")) { await next(ctx); return; }
            var sw = System.Diagnostics.Stopwatch.StartNew();
            log.LogInformation("<- {Method} {Path}{Query}", ctx.Request.Method, path, ctx.Request.QueryString);
            await next(ctx);
            log.LogInformation("-> {Status} {Method} {Path} ({Ms} ms)", ctx.Response.StatusCode, ctx.Request.Method, path, sw.ElapsedMilliseconds);
        }
    }
}

/// <summary>
/// Rechaza peticiones que no vengan del Gateway (X-Gateway-Token) o de un servicio autorizado (X-Service-Key).
/// Mejora (recuperación E2): cada clave identifica a UN servicio concreto ("orders", "payments", ...),
/// de modo que cada endpoint interno puede exigir quién lo llama (mínimo privilegio).
/// Las claves se comparan en tiempo constante.
/// </summary>
public class GatewayTrustMiddleware(RequestDelegate next, ILogger<GatewayTrustMiddleware> log)
{
    /// <summary>Servicios que pueden llamar a este servicio: (nombre, clave).</summary>
    public static (string Name, string Key)[] Callers = [];

    public static bool SecretEquals(string? a, string? b) =>
        a != null && b != null &&
        CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(a), Encoding.UTF8.GetBytes(b));

    public async Task Invoke(HttpContext ctx)
    {
        var path = ctx.Request.Path.Value ?? "";
        if (path.StartsWith("/health")) { await next(ctx); return; }

        var gw = ctx.Request.Headers["X-Gateway-Token"].FirstOrDefault();
        var sk = ctx.Request.Headers["X-Service-Key"].FirstOrDefault();
        var okGw = SecretEquals(gw, Secrets.Get("GATEWAY_INTERNAL_TOKEN"));
        string? caller = null;
        if (sk != null)
            foreach (var (name, key) in Callers)
                if (SecretEquals(sk, key)) caller = name;

        if (!okGw && caller is null)
        {
            log.LogWarning("SECRETOS: RECHAZADO {Method} {Path}: X-Gateway-Token {Gw} y X-Service-Key {Sk} no coinciden con los secretos obtenidos de Vault -> 403",
                ctx.Request.Method, path, gw is null ? "ausente" : "inválido", sk is null ? "ausente" : "desconocida");
            ctx.Response.StatusCode = 403;
            await ctx.Response.WriteAsJsonAsync(new { error = "Acceso directo no permitido" });
            return;
        }
        ctx.Items["IsInternal"] = caller != null;
        ctx.Items["Caller"] = caller;
        var uid = ctx.Request.Headers["X-User-Id"].FirstOrDefault();
        var role = ctx.Request.Headers["X-User-Role"].FirstOrDefault();
        if (caller != null)
            log.LogInformation("SECRETOS: PERMITIDO {Method} {Path}: X-Service-Key = SVC_{Svc}_KEY (Vault) -> llamada del servicio '{Caller}'",
                ctx.Request.Method, path, caller.ToUpperInvariant(), caller);
        else
            log.LogInformation("SECRETOS: PERMITIDO {Method} {Path}: X-Gateway-Token = GATEWAY_INTERNAL_TOKEN (Vault) -> viene del API Gateway; usuario={Uid} rol={Rol}",
                ctx.Request.Method, path, string.IsNullOrEmpty(uid) ? "anónimo" : uid, string.IsNullOrEmpty(role) ? "-" : role);
        if (!string.IsNullOrEmpty(uid) && !string.IsNullOrEmpty(role))
        {
            var id = new ClaimsIdentity(
                [new Claim(ClaimTypes.NameIdentifier, uid), new Claim(ClaimTypes.Role, role)], "gateway");
            ctx.User = new ClaimsPrincipal(id);
        }
        await next(ctx);
    }
}

public static class Ext
{
    public static bool IsInternal(this HttpContext c) => c.Items["IsInternal"] as bool? ?? false;
    /// <summary>Nombre del servicio que llama ("orders", "payments", ...), o null si viene del Gateway.</summary>
    public static string? Caller(this HttpContext c) => c.Items["Caller"] as string;
    /// <summary>true solo si la llamada es servicio-a-servicio y viene de alguno de los servicios indicados.</summary>
    public static bool CalledBy(this HttpContext c, params string[] services) =>
        c.Caller() is { } s && services.Contains(s);
    public static long? UserId(this HttpContext c) =>
        long.TryParse(c.User.FindFirstValue(ClaimTypes.NameIdentifier), out var v) ? v : null;
    public static string? Role(this HttpContext c) => c.User.FindFirstValue(ClaimTypes.Role);
    public static bool InRole(this HttpContext c, params string[] roles) =>
        c.Role() is { } r && roles.Contains(r);
    public static IResult Forbidden(string msg = "Acceso denegado") => Results.Json(new { error = msg }, statusCode: 403);
}
