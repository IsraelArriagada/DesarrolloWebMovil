namespace CraftBeer.Shared;

/// <summary>
/// Resuelve secretos por referencia. Nunca hay valores en el código.
/// Orden: 1) archivo indicado en NOMBRE_FILE (Docker secrets, /run/secrets/...), 2) variable de entorno NOMBRE.
/// </summary>
public static class Secrets
{
    public static string Get(string name, bool required = true)
    {
        string? v = null;
        var file = Environment.GetEnvironmentVariable(name + "_FILE");
        if (!string.IsNullOrWhiteSpace(file) && File.Exists(file))
            v = File.ReadAllText(file).Trim();
        if (string.IsNullOrWhiteSpace(v))
            v = Environment.GetEnvironmentVariable(name);
        if (string.IsNullOrWhiteSpace(v) && required)
            throw new InvalidOperationException($"Secreto '{name}' no configurado para este servicio");
        return v ?? "";
    }
}
