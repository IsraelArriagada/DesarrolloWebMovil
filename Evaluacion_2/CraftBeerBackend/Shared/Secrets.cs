namespace CraftBeer.Shared;

/// <summary>
/// Resuelve secretos por referencia simbólica. Nunca hay valores en el código.
/// Orden de búsqueda:
///   1) Archivo /run/secrets/&lt;NOMBRE&gt; (Docker secrets: cada contenedor solo monta los suyos,
///      no aparecen en `docker inspect` ni en variables de entorno).
///   2) Variable de entorno &lt;NOMBRE&gt; (desarrollo local sin Docker).
/// El directorio puede cambiarse con SECRETS_DIR. El valor se cachea tras la primera lectura;
/// para rotar se regenera el archivo y se reinicia el contenedor (ver docs/secretos.md).
/// </summary>
public static class Secrets
{
    private static readonly Dictionary<string, string> Cache = new();
    private static readonly object Lock = new();

    public static string Get(string name, bool required = true)
    {
        lock (Lock)
        {
            if (Cache.TryGetValue(name, out var cached)) return cached;
        }
        var dir = Environment.GetEnvironmentVariable("SECRETS_DIR") ?? "/run/secrets";
        string? v = null;
        var path = Path.Combine(dir, name);
        if (File.Exists(path)) v = File.ReadAllText(path).Trim();
        if (string.IsNullOrWhiteSpace(v)) v = Environment.GetEnvironmentVariable(name);
        if (string.IsNullOrWhiteSpace(v))
        {
            if (required) throw new InvalidOperationException($"Secreto '{name}' no configurado");
            return "";
        }
        lock (Lock) { Cache[name] = v; }
        return v;
    }
}
