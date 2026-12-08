using System.Net.Http.Json;
using System.Text.Json;

namespace CraftBeer.Shared;

/// <summary>
/// Resuelve secretos por referencia simbólica. Nunca hay valores en el código.
///
/// Evaluación 3: el administrador de secretos es HashiCorp Vault (KV v2, ruta secret/craftbeer/&lt;NOMBRE&gt;).
///   1) Si existen VAULT_ADDR y el archivo /run/secrets/VAULT_TOKEN, el secreto se pide a Vault con el
///      token PROPIO del servicio. La política de Vault de cada servicio solo permite leer sus secretos:
///      si un servicio pide uno ajeno, Vault responde 403 y el servicio no arranca (fallar temprano).
///   2) Sin Vault (desarrollo o scripts de prueba): archivo /run/secrets/&lt;NOMBRE&gt; o variable de entorno.
/// El único secreto que llega como archivo a los servicios es su token de Vault ("secret zero").
/// Los logs registran QUÉ secreto se pidió, a quién y con qué resultado, nunca el valor.
/// </summary>
public static class Secrets
{
    private static readonly Dictionary<string, string> Cache = new();
    private static readonly object Lock = new();
    private static readonly string Service = Environment.GetEnvironmentVariable("SERVICE_NAME") ?? "servicio";

    static void Log(string level, string msg) =>
        Console.WriteLine($"{DateTime.Now:HH:mm:ss.fff} {level}: SecretManager[{Service}] {msg}");

    static string? VaultToken()
    {
        var dir = Environment.GetEnvironmentVariable("SECRETS_DIR") ?? "/run/secrets";
        var f = Path.Combine(dir, "VAULT_TOKEN");
        return File.Exists(f) ? File.ReadAllText(f).Trim() : null;
    }

    static string? FromVault(string name)
    {
        var addr = Environment.GetEnvironmentVariable("VAULT_ADDR");
        var token = VaultToken();
        if (string.IsNullOrEmpty(addr) || string.IsNullOrEmpty(token)) return null;
        var path = $"secret/data/craftbeer/{name}";
        // Vault puede tardar unos segundos en quedar listo: hasta 10 intentos con espera.
        for (var intento = 1; ; intento++)
        {
            try
            {
                using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(5) };
                using var req = new HttpRequestMessage(HttpMethod.Get, $"{addr.TrimEnd('/')}/v1/{path}");
                req.Headers.Add("X-Vault-Token", token);
                using var res = http.Send(req);
                var code = (int)res.StatusCode;
                if (code == 403)
                {
                    Log("fail", $"Vault DENEGÓ {path} (403): la política de '{Service}' no incluye este secreto");
                    throw new UnauthorizedAccessException($"Vault denegó el secreto '{name}' a '{Service}'");
                }
                if (code == 404)
                {
                    Log("fail", $"Vault no tiene {path} (404)");
                    return null;
                }
                res.EnsureSuccessStatusCode();
                using var doc = JsonDocument.Parse(res.Content.ReadAsStream());
                var data = doc.RootElement.GetProperty("data");
                var value = data.GetProperty("data").GetProperty("value").GetString()?.Trim();
                var version = data.GetProperty("metadata").GetProperty("version").GetInt32();
                Log("info", $"Vault OK: GET {path} (versión {version}, {value?.Length ?? 0} caracteres; el valor no se registra)");
                return value;
            }
            catch (UnauthorizedAccessException) { throw; }
            catch (Exception e) when (intento < 10)
            {
                Log("warn", $"Vault no disponible ({e.GetType().Name}); reintento {intento}/10 en 2 s");
                Thread.Sleep(2000);
            }
        }
    }

    public static string Get(string name, bool required = true)
    {
        lock (Lock)
        {
            if (Cache.TryGetValue(name, out var cached)) return cached;
        }
        var v = FromVault(name);
        if (string.IsNullOrWhiteSpace(v))
        {
            var dir = Environment.GetEnvironmentVariable("SECRETS_DIR") ?? "/run/secrets";
            var path = Path.Combine(dir, name);
            if (File.Exists(path)) v = File.ReadAllText(path).Trim();
            if (string.IsNullOrWhiteSpace(v)) v = Environment.GetEnvironmentVariable(name);
            if (!string.IsNullOrWhiteSpace(v)) Log("warn", $"{name} leído SIN Vault (archivo/variable local)");
        }
        if (string.IsNullOrWhiteSpace(v))
        {
            if (required) throw new InvalidOperationException($"Secreto '{name}' no configurado");
            return "";
        }
        lock (Lock) { Cache[name] = v; }
        return v;
    }
}
