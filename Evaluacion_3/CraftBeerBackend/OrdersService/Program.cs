using System.Net.Http.Json;
using System.Text.RegularExpressions;
using CraftBeer.Shared;
using Oracle.ManagedDataAccess.Client;

var b = WebApplication.CreateBuilder(args);
var db = new Db(Conn.For("orders", "DB_ORDERS_PWD"));
// Quién puede llamar a Orders servicio-a-servicio (cada uno con su propia clave)
b.AddCommon(db, "payments", "delivery", "graphql");
var app = b.Build();
app.UseCommon();

var invUrl = Environment.GetEnvironmentVariable("INVENTORY_URL") ?? "http://inventory:8080";
var cliUrl = Environment.GetEnvironmentVariable("CLIENTS_URL") ?? "http://clients:8080";
var myKey = Secrets.Get("SVC_ORDERS_KEY");
var http = app.Services.GetRequiredService<IHttpClientFactory>();

HttpRequestMessage Req(HttpMethod m, string url, HttpContext ctx, object? body = null)
{
    var r = new HttpRequestMessage(m, url);
    r.Headers.Add("X-Service-Key", myKey);
    r.Headers.Add("X-Correlation-Id", ctx.Items["X-Correlation-Id"]?.ToString());
    if (body != null) r.Content = JsonContent.Create(body);
    return r;
}

bool Owns(HttpContext ctx, long idCliente) =>
    ctx.InRole("ADMIN", "CAJERO", "DUENO") || (ctx.InRole("CLIENTE") && ctx.UserId() == idCliente);

// Mejora C8: Idempotency-Key. Si el cliente reintenta (doble clic, red lenta) con la misma clave,
// se devuelve el MISMO pedido y no se reserva stock dos veces.
var idemRx = new Regex("^[A-Za-z0-9_-]{8,64}$");

async Task<long?> FindIdem(long cid, string key)
{
    var r = await db.QueryAsync("SELECT ID_PEDIDO FROM PEDIDO_IDEMPOTENCIA WHERE ID_CLIENTE=:c AND CLAVE=:k", ("c", cid), ("k", key));
    return r.Count == 0 ? null : Convert.ToInt64(r[0]["ID_PEDIDO"]);
}

async Task<IResult> Replay(HttpContext ctx, long id)
{
    var r = await db.QueryAsync("SELECT REF,ESTADO,SUBTOTAL,COSTO_ENVIO,TOTAL FROM PEDIDO WHERE ID_PEDIDO=:i", ("i", id));
    var x = r[0];
    ctx.Response.Headers["Idempotent-Replayed"] = "true";
    return Results.Ok(new { id, referencia = x["REF"], subtotal = Convert.ToInt64(x["SUBTOTAL"]), costoEnvio = Convert.ToInt64(x["COSTO_ENVIO"]),
        total = Convert.ToInt64(x["TOTAL"]), estado = x["ESTADO"], reutilizado = true });
}

app.MapPost("/orders", async (HttpContext ctx, CreateOrder o) =>
{
    if (!ctx.InRole("CLIENTE") || ctx.UserId() is not { } cid) return Ext.Forbidden();
    if (o.Items is null || o.Items.Length == 0 || o.Items.Length > 20 || o.Items.Any(i => i.Cantidad <= 0 || i.Cantidad > 50))
        return Results.BadRequest(new { error = "Items inválidos" });
    if (o.Items.Select(i => i.IdProducto).Distinct().Count() != o.Items.Length)
        return Results.BadRequest(new { error = "Producto repetido: agrupe las cantidades en un solo ítem" });
    if (string.IsNullOrWhiteSpace(o.Direccion) || o.Direccion.Length > 200) return Results.BadRequest(new { error = "Dirección requerida (máx. 200)" });
    if (!o.ConfirmaMayorEdad) return Results.Json(new { error = "Debes confirmar mayoría de edad" }, statusCode: 422);

    var idemKey = ctx.Request.Headers["Idempotency-Key"].FirstOrDefault();
    if (idemKey != null)
    {
        if (!idemRx.IsMatch(idemKey)) return Results.BadRequest(new { error = "Idempotency-Key inválida (8-64 caracteres A-Z, 0-9, - o _)" });
        if (await FindIdem(cid, idemKey) is { } prev) return await Replay(ctx, prev);
    }

    var client = http.CreateClient();
    HttpResponseMessage er;
    try { er = await client.SendAsync(Req(HttpMethod.Get, $"{cliUrl}/clients/{cid}/eligibility", ctx)); }
    catch { return Results.Json(new { error = "Servicio de clientes no disponible" }, statusCode: 503); }
    if (!er.IsSuccessStatusCode) return Results.Json(new { error = "Cliente no válido" }, statusCode: 422);
    var el = await er.Content.ReadFromJsonAsync<Elig>();
    if (el is null || !el.Elegible) return Results.Json(new { error = "Cliente no elegible (edad/estado)" }, statusCode: 422);

    var reference = "PED-" + Guid.NewGuid().ToString("N")[..12].ToUpper();
    HttpResponseMessage rr;
    try { rr = await client.SendAsync(Req(HttpMethod.Post, $"{invUrl}/stock/reservations", ctx, new { Ref = reference, o.Items })); }
    catch { return Results.Json(new { error = "Inventario no disponible, reintente" }, statusCode: 503); }
    if (rr.StatusCode == System.Net.HttpStatusCode.Conflict)
        return Results.Conflict(await rr.Content.ReadFromJsonAsync<object>());
    if (!rr.IsSuccessStatusCode) return Results.Json(new { error = "Error de inventario" }, statusCode: 502);
    var res = await rr.Content.ReadFromJsonAsync<ReserveRes>();
    // Precios SIEMPRE desde inventario; el frontend no define montos.
    var subtotal = res!.Items.Sum(i => i.PrecioUnitario * i.Cantidad);
    var km = Math.Clamp(o.DistanciaKm ?? 0, 0, 100);

    async Task Release()
    {
        try { await client.SendAsync(Req(HttpMethod.Delete, $"{invUrl}/stock/reservations/{reference}", ctx)); }
        catch (Exception e) { app.Logger.LogWarning("Reserva {r} no liberada ahora; el job de expiración la recuperará: {m}", reference, e.Message); }
    }

    try
    {
        // Mejora C8: cabecera + detalle + clave de idempotencia en UNA transacción.
        // Antes cada INSERT iba por separado: un fallo a mitad dejaba un pedido sin ítems cobrándose igual.
        var (id, envio, total) = await db.InTransactionAsync(async tx =>
        {
            var oc = await tx.CallAsync("SP_CREAR_PEDIDO",
                [("p_ref", reference), ("p_cliente", cid), ("p_dir", o.Direccion), ("p_km", km), ("p_subtotal", subtotal)],
                [("o_id", OracleDbType.Int64, 0), ("o_envio", OracleDbType.Int64, 0), ("o_total", OracleDbType.Int64, 0)]);
            var newId = long.Parse(oc["o_id"]!);
            foreach (var i in res.Items)
                await tx.ExecAsync("INSERT INTO DETALLE_PEDIDO(ID_PEDIDO,ID_PRODUCTO,NOMBRE_PRODUCTO,PRECIO_UNITARIO,CANTIDAD) VALUES(:p,:i,:n,:pr,:c)",
                    ("p", newId), ("i", i.IdProducto), ("n", i.Nombre), ("pr", i.PrecioUnitario), ("c", i.Cantidad));
            if (idemKey != null)
                await tx.ExecAsync("INSERT INTO PEDIDO_IDEMPOTENCIA(ID_CLIENTE,CLAVE,ID_PEDIDO) VALUES(:c,:k,:p)",
                    ("c", cid), ("k", idemKey), ("p", newId));
            return (newId, long.Parse(oc["o_envio"]!), long.Parse(oc["o_total"]!));
        });
        app.Logger.LogInformation("PEDIDO creado: {r} cliente {c} subtotal {s} envío {e} total {t} -> PENDIENTE_PAGO", reference, cid, subtotal, envio, total);
        return Results.Created($"/orders/{id}", new { id, referencia = reference, subtotal, costoEnvio = envio, total, estado = "PENDIENTE_PAGO" });
    }
    catch (OracleException e) when (idemKey != null && e.IsUniqueViolation())
    {
        // Dos peticiones simultáneas con la misma clave: gana la primera; esta se deshace y devuelve la ganadora.
        await Release();
        if (await FindIdem(cid, idemKey) is { } prev) return await Replay(ctx, prev);
        return Results.Json(new { error = "No se pudo crear el pedido" }, statusCode: 500);
    }
    catch (Exception e)
    {
        app.Logger.LogError(e, "Fallo al crear pedido {ref}; transacción revertida y reserva liberada", reference);
        await Release();
        return Results.Json(new { error = "No se pudo crear el pedido" }, statusCode: 500);
    }
});

async Task<object?> Load(long id)
{
    var h = await db.QueryAsync("SELECT * FROM PEDIDO WHERE ID_PEDIDO=:i", ("i", id));
    if (h.Count == 0) return null;
    var d = await db.QueryAsync("SELECT ID_PRODUCTO,NOMBRE_PRODUCTO,PRECIO_UNITARIO,CANTIDAD FROM DETALLE_PEDIDO WHERE ID_PEDIDO=:i", ("i", id));
    var x = h[0];
    return new
    {
        id, referencia = x["REF"], idCliente = Convert.ToInt64(x["ID_CLIENTE"]), estado = x["ESTADO"],
        subtotal = Convert.ToInt64(x["SUBTOTAL"]), costoEnvio = Convert.ToInt64(x["COSTO_ENVIO"]), total = Convert.ToInt64(x["TOTAL"]),
        direccion = x["DIRECCION_ENTREGA"], creado = x["CREADO"],
        items = d.Select(r => new { idProducto = Convert.ToInt64(r["ID_PRODUCTO"]), nombre = r["NOMBRE_PRODUCTO"],
            precioUnitario = Convert.ToInt64(r["PRECIO_UNITARIO"]), cantidad = Convert.ToInt32(r["CANTIDAD"]) })
    };
}

app.MapGet("/orders/me", async (HttpContext ctx, int? page, int? size) =>
{
    if (!ctx.InRole("CLIENTE") || ctx.UserId() is not { } cid) return Ext.Forbidden();
    var s = Math.Clamp(size ?? 20, 1, 50); var p = Math.Max(1, page ?? 1);
    var rows = await db.QueryAsync("SELECT ID_PEDIDO,REF,ESTADO,TOTAL,CREADO FROM PEDIDO WHERE ID_CLIENTE=:c ORDER BY CREADO DESC OFFSET :o ROWS FETCH NEXT :s ROWS ONLY",
        ("c", cid), ("o", (p - 1) * s), ("s", s));
    return Results.Ok(rows.Select(r => new { id = Convert.ToInt64(r["ID_PEDIDO"]), referencia = r["REF"], estado = r["ESTADO"], total = Convert.ToInt64(r["TOTAL"]), creado = r["CREADO"] }));
});

app.MapGet("/orders/{id:long}", async (HttpContext ctx, long id) =>
{
    // Sin usuario solo pueden consultar Payments y Delivery (antes: cualquier servicio interno).
    var systemCall = ctx.UserId() is null && ctx.CalledBy("payments", "delivery");
    if (ctx.UserId() is null && !systemCall) return Results.Unauthorized();
    var o = await Load(id);
    if (o is null) return Results.NotFound();
    var owner = (long)o.GetType().GetProperty("idCliente")!.GetValue(o)!;
    // El GraphQL reenvía el usuario, así que para él siempre se valida propiedad.
    if (!systemCall && !Owns(ctx, owner)) return Results.NotFound(); // no revelar existencia
    return Results.Ok(o);
});

app.MapPatch("/orders/{id:long}/cancel", async (HttpContext ctx, long id, CancelReq c) =>
{
    if (string.IsNullOrWhiteSpace(c.Motivo)) return Results.BadRequest(new { error = "Motivo requerido" });
    var h = await db.QueryAsync("SELECT ID_CLIENTE,ESTADO FROM PEDIDO WHERE ID_PEDIDO=:i", ("i", id));
    if (h.Count == 0 || !Owns(ctx, Convert.ToInt64(h[0]["ID_CLIENTE"]))) return Results.NotFound();
    // Mejora C8: un pedido ya pagado no lo anula el cliente (no hay reembolso automático ni devolución de stock);
    // lo gestiona el staff. Antes el cliente podía anular un pedido PAGADO y quedaba cobrado y anulado a la vez.
    if (ctx.InRole("CLIENTE") && (string?)h[0]["ESTADO"] != "PENDIENTE_PAGO")
        return Results.Conflict(new { error = "El pedido ya fue pagado: solicita la anulación a la tienda" });
    try
    {
        var o = await db.CallAsync("SP_ANULAR_PEDIDO", [("p_id", id), ("p_motivo", c.Motivo)], [("o_ref", OracleDbType.Varchar2, 40)]);
        try { await http.CreateClient().SendAsync(Req(HttpMethod.Delete, $"{invUrl}/stock/reservations/{o["o_ref"]}", ctx)); }
        catch (Exception e) { app.Logger.LogWarning("Reserva {r} no liberada ahora; el job la recuperará: {m}", o["o_ref"], e.Message); }
        return Results.Ok(new { id, estado = "ANULADO" });
    }
    catch (OracleException e) when (e.Message.Contains("ESTADO_NO_ANULABLE")) { return Results.Conflict(new { error = "El pedido no puede anularse en su estado actual" }); }
});

// Interno: otros servicios cambian estado (transiciones válidas)
var allowed = new Dictionary<string, string[]>
{
    ["PENDIENTE_PAGO"] = ["PAGADO"], ["PAGADO"] = ["EN_PREPARACION", "EN_DESPACHO"],
    ["EN_PREPARACION"] = ["EN_DESPACHO"], ["EN_DESPACHO"] = ["ENTREGADO"]
};
// Mejora C5 (mínimo privilegio): cada estado solo lo puede fijar el servicio dueño de ese paso.
// Antes cualquier servicio con clave (incluido GraphQL) podía marcar un pedido como PAGADO.
var setBy = new Dictionary<string, string>
{
    ["PAGADO"] = "payments", ["EN_PREPARACION"] = "delivery", ["EN_DESPACHO"] = "delivery", ["ENTREGADO"] = "delivery"
};
app.MapPatch("/orders/{id:long}/status", async (HttpContext ctx, long id, StatusReq s) =>
{
    if (!ctx.IsInternal()) return Ext.Forbidden();
    if (!setBy.TryGetValue(s.Estado ?? "", out var owner) || !ctx.CalledBy(owner))
    {
        app.Logger.LogWarning("IDENTIDAD: el servicio '{c}' NO puede fijar el estado {e} (solo '{o}') -> 403", ctx.Caller(), s.Estado, owner ?? "-");
        return Ext.Forbidden($"El servicio '{ctx.Caller()}' no puede fijar el estado {s.Estado}");
    }
    var h = await db.QueryAsync("SELECT ESTADO FROM PEDIDO WHERE ID_PEDIDO=:i", ("i", id));
    if (h.Count == 0) return Results.NotFound();
    var cur = (string)h[0]["ESTADO"]!;
    if (cur == s.Estado) return Results.Ok(new { id, estado = cur }); // idempotente
    if (!allowed.TryGetValue(cur, out var nx) || !nx.Contains(s.Estado))
        return Results.Conflict(new { error = $"Transición {cur}->{s.Estado} no permitida" });
    await db.ExecAsync("UPDATE PEDIDO SET ESTADO=:e WHERE ID_PEDIDO=:i", ("e", s.Estado), ("i", id));
    app.Logger.LogInformation("PEDIDO {id}: {a} -> {b} (fijado por el servicio '{c}')", id, cur, s.Estado, ctx.Caller());
    return Results.Ok(new { id, estado = s.Estado });
});

app.Run();

record Item(long IdProducto, int Cantidad);
record CreateOrder(Item[] Items, string Direccion, double? DistanciaKm, bool ConfirmaMayorEdad);
record CancelReq(string Motivo);
record StatusReq(string? Estado);
record Elig(bool Elegible, string? Nombre, string? Telefono, string? Direccion, string? Correo);
record ResItem(long IdProducto, string Nombre, long PrecioUnitario, int Cantidad);
record ReserveRes(string Reserva, ResItem[] Items);
public partial class Program { }
