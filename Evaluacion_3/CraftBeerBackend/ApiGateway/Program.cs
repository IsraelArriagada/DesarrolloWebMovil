using System.Diagnostics;
using System.Net.Http.Json;
using System.Security.Claims;
using System.Text.Encodings.Web;
using System.Text.RegularExpressions;
using CraftBeer.Shared;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;
using Ocelot.DependencyInjection;
using Ocelot.Middleware;

// API Gateway (Ocelot) — Evaluación 3
//  * Secret Manager: su único secreto (GATEWAY_INTERNAL_TOKEN) se pide a Vault al arrancar.
//  * Auth Service: en cada ruta protegida el Gateway NO valida el JWT por su cuenta: pregunta al Auth Service
//    (POST http://auth:8080/auth/authorize) si el token es válido y si el rol puede usar esa ruta, y solo
//    entonces Ocelot enruta al backend. La decisión viaja como claim "authz" y Ocelot exige authz=PERMITIDO.
//  * Log: entrada, consulta al Auth Service, destino del enrutamiento y resultado, todo con el mismo cid.
var b = WebApplication.CreateBuilder(args);
b.UseCidLogging();
b.Logging.AddFilter("System.Net.Http", LogLevel.Warning);
b.Logging.AddFilter("Ocelot", LogLevel.Error);
b.Logging.AddFilter("AuthServiceHandler", LogLevel.Warning);   // su línea genérica "Bearer was not authenticated" sobra

b.Configuration.AddJsonFile("ocelot.json", optional: false, reloadOnChange: false);
b.Services.AddOcelot(b.Configuration);
b.Services.AddHealthChecks();
b.Services.AddHttpClient("auth", c =>
{
    c.BaseAddress = new Uri(Environment.GetEnvironmentVariable("AUTH_URL") ?? "http://auth:8080");
    c.Timeout = TimeSpan.FromSeconds(5);
});
b.Services.AddCors(o => o.AddDefaultPolicy(p => p
    .WithOrigins((Environment.GetEnvironmentVariable("CORS_ORIGINS") ?? "http://localhost:8080,http://127.0.0.1:8080").Split(','))
    .AllowAnyHeader().AllowAnyMethod().WithExposedHeaders("X-Correlation-Id")));
// El esquema "Bearer" que usan las rutas de ocelot.json lo resuelve el Auth Service (no una clave local).
b.Services.AddAuthentication().AddScheme<AuthenticationSchemeOptions, AuthServiceHandler>("Bearer", null);

var app = b.Build();
var internalToken = Secrets.Get("GATEWAY_INTERNAL_TOKEN");
AuthServiceHandler.GatewayToken = internalToken;
var log = app.Logger;
AuthServiceHandler.AppLog = log;
var cidRx = new Regex("^[A-Za-z0-9_-]{8,64}$");

app.UseCors();
app.Map("/health", hb => hb.Run(c => c.Response.WriteAsync("Healthy")));

app.Use(async (ctx, next) =>
{
    // Correlation-id de extremo a extremo: si el frontend envía uno válido se conserva (se ve en la pestaña Red).
    var cid = ctx.Request.Headers["X-Correlation-Id"].FirstOrDefault();
    if (cid is null || !cidRx.IsMatch(cid)) cid = "gw-" + Guid.NewGuid().ToString("N")[..12];
    ctx.Request.Headers["X-Correlation-Id"] = cid;
    ctx.Response.Headers["X-Correlation-Id"] = cid;
    // Elimina cualquier cabecera de identidad/servicio enviada por el cliente (anti-suplantación)
    foreach (var h in new[] { "X-User-Id", "X-User-Role", "X-Gateway-Token", "X-Service-Key", "X-RateLimit-Client" })
        ctx.Request.Headers.Remove(h);
    // Identificador para el rate limit de Ocelot: IP real del cliente (la fija el proxy web, no el navegador).
    var clientIp = ctx.Request.Headers["X-Real-IP"].FirstOrDefault() ?? ctx.Connection.RemoteIpAddress?.ToString() ?? "desconocido";
    ctx.Request.Headers["X-RateLimit-Client"] = clientIp;
    // El Gateway se identifica ante los servicios con el secreto obtenido de Vault
    ctx.Request.Headers["X-Gateway-Token"] = internalToken;

    Cid.Current = cid;
    {
        var sw = Stopwatch.StartNew();
        log.LogInformation("GW <- {M} {P}{Q} desde {Ip} (frontend vía nginx){Bearer}", ctx.Request.Method, ctx.Request.Path,
            ctx.Request.QueryString, clientIp, ctx.Request.Headers.Authorization.Count > 0 ? " con JWT" : " sin JWT");
        await next();
        string destino;
        try
        {
            // Si Ocelot registró errores (autenticación, autorización, límite, ruta inexistente) la petición NO se envió al backend.
            var errores = ctx.Items.Errors();
            var d = ctx.Items.DownstreamRequest();
            destino = (errores is { Count: > 0 } || d is null) ? "(no enrutado)" : $"{d.Method} {d.Scheme}://{d.Host}:{d.Port}{d.AbsolutePath}";
        }
        catch { destino = "(no enrutado)"; }
        var st = ctx.Response.StatusCode;
        if (destino == "(no enrutado)")
            log.LogWarning("GW -> {St} NO enrutado: {M} {P} ({Ms} ms){Motivo}", st, ctx.Request.Method, ctx.Request.Path, sw.ElapsedMilliseconds,
                st == 401 ? (ctx.Request.Headers.Authorization.Count > 0 ? " — Auth Service: no autenticado" : " — ruta protegida y la petición no trae JWT") : st == 403 ? " — Auth Service: rol no autorizado" : st == 429 ? " — límite de solicitudes" : "");
        else
            log.LogInformation("GW -> ENRUTADO a {Destino} con X-Gateway-Token, X-User-Id/X-User-Role del Auth Service -> respuesta {St} ({Ms} ms)",
                destino, st, sw.ElapsedMilliseconds);
    }
});

await app.UseOcelot();
app.Run();

/// <summary>
/// Autenticación delegada: para cada ruta protegida pregunta al Auth Service. Resultado:
///   401 del Auth Service -> no autenticado (Ocelot responde 401 y NO enruta).
///   authorized=false     -> claim authz=DENEGADO (Ocelot responde 403 y NO enruta).
///   authorized=true      -> claims sub, role y authz=PERMITIDO; Ocelot los copia como X-User-Id / X-User-Role.
/// Si el Auth Service no responde, se falla cerrado (401): nunca se enruta sin validación.
/// </summary>
public class AuthServiceHandler(IOptionsMonitor<AuthenticationSchemeOptions> o, ILoggerFactory lf, UrlEncoder e, IHttpClientFactory http)
    : AuthenticationHandler<AuthenticationSchemeOptions>(o, lf, e)
{
    public static string GatewayToken = "";
    /// <summary>Logger de la aplicación (mismo formato y categoría que el resto del log del Gateway).</summary>
    public static ILogger? AppLog;

    protected override async Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        var log = AppLog ?? Logger;
        var authz = Request.Headers.Authorization.FirstOrDefault();
        if (string.IsNullOrEmpty(authz) || !authz.StartsWith("Bearer ", StringComparison.OrdinalIgnoreCase))
            // Sin token no hay nada que validar: no se consulta al Auth Service. Si la ruta es protegida, Ocelot
            // responde 401 sin enrutar y la línea "GW -> 401 NO enrutado" del Gateway lo deja registrado.
            return AuthenticateResult.NoResult();
        var sw = Stopwatch.StartNew();
        AuthzRes? r;
        int code;
        try
        {
            // INC-01: JsonContent se envía "chunked" (sin Content-Length) y el Auth Service recibía el cuerpo vacío.
            // Se serializa a StringContent, que siempre declara Content-Length.
            var json = System.Text.Json.JsonSerializer.Serialize(new { token = authz[7..].Trim(), method = Request.Method, path = Request.Path.Value });
            HttpResponseMessage? res = null;
            // INC-02: un reintento si la conexión del pool estaba cerrada (fallo de transporte, no una respuesta del Auth Service).
            for (var intento = 1; ; intento++)
            {
                using var req = new HttpRequestMessage(HttpMethod.Post, "/auth/authorize")
                {
                    Content = new StringContent(json, System.Text.Encoding.UTF8, "application/json")
                };
                req.Headers.Add("X-Gateway-Token", GatewayToken);
                req.Headers.Add("X-Correlation-Id", Request.Headers["X-Correlation-Id"].FirstOrDefault());
                try { res = await http.CreateClient("auth").SendAsync(req); break; }
                catch (HttpRequestException ex) when (intento == 1)
                {
                    log.LogWarning("GW AUTH: conexión con Auth Service interrumpida ({E}); se reintenta una vez", ex.Message);
                }
            }
            using (res)
            {
                code = (int)res.StatusCode;
                r = code is 200 or 401 ? await res.Content.ReadFromJsonAsync<AuthzRes>() : null;
            }
        }
        catch (Exception ex)
        {
            log.LogError("GW AUTH: Auth Service no disponible ({E}) -> se falla cerrado (401), no se enruta", ex.GetType().Name);
            return AuthenticateResult.Fail("Auth Service no disponible");
        }
        if (code != 200 || r is null || !r.Authenticated)
        {
            log.LogWarning("GW AUTH: consulta a Auth Service POST /auth/authorize -> NO AUTENTICADO ({Motivo}) ({Ms} ms)",
                r?.Reason ?? $"HTTP {code}", sw.ElapsedMilliseconds);
            return AuthenticateResult.Fail(r?.Reason ?? "Token inválido");
        }
        log.LogInformation("GW AUTH: consulta a Auth Service POST /auth/authorize -> autenticado sub={Sub} rol={Rol}, autorización {Dec} ({Ms} ms)",
            r.Sub, r.Role, r.Authorized ? "PERMITIDA" : "DENEGADA", sw.ElapsedMilliseconds);
        var id = new ClaimsIdentity(
            [new Claim("sub", r.Sub ?? ""), new Claim("role", r.Role ?? ""), new Claim("authz", r.Authorized ? "PERMITIDO" : "DENEGADO")],
            "AuthService", "sub", "role");
        return AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(id), Scheme.Name));
    }
}

public record AuthzRes(bool Authenticated, bool Authorized, string? Sub, string? Role, string? Reason);
public partial class Program { }
