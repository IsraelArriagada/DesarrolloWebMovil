using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using CraftBeer.Shared;
using Oracle.ManagedDataAccess.Client;

var b = WebApplication.CreateBuilder(args);
var db = new Db(Conn.For("payments", "DB_PAYMENTS_PWD"));
b.AddCommon(db); // ningún servicio llama a Payments: solo entra tráfico del Gateway
// Mejora C8: outbox transaccional + worker que entrega los efectos del pago con reintentos
b.Services.AddSingleton<OutboxProcessor>();
b.Services.AddHostedService(sp => sp.GetRequiredService<OutboxProcessor>());
var app = b.Build();
app.UseCommon();

var ordersUrl = Environment.GetEnvironmentVariable("ORDERS_URL") ?? "http://orders:8080";
var invUrl = Environment.GetEnvironmentVariable("INVENTORY_URL") ?? "http://inventory:8080";
var myKey = Secrets.Get("SVC_PAYMENTS_KEY");
var webhookSecret = Secrets.Get("WEBHOOK_SECRET");
var http = app.Services.GetRequiredService<IHttpClientFactory>();
var outbox = app.Services.GetRequiredService<OutboxProcessor>();
string[] metodos = ["SERVIPAG", "WEBPAY"];
var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);

HttpRequestMessage Req(HttpMethod m, string url, HttpContext ctx, object? body = null)
{
    var r = new HttpRequestMessage(m, url);
    r.Headers.Add("X-Service-Key", myKey);
    if (ctx.Items["X-Correlation-Id"] is string cid) r.Headers.Add("X-Correlation-Id", cid);
    if (body != null) r.Content = JsonContent.Create(body);
    return r;
}

// Adaptador del proveedor de pago. "fake" = modo de prueba sin red externa.
// Para Servipag/Webpay real se reemplaza esta función (misma firma) sin tocar el resto.
Task<string> CreateCheckout(string provider, long orderId, long amount) =>
    Task.FromResult(provider == "fake" ? $"fake-checkout-{orderId}-{amount}" : throw new NotSupportedException(provider));

static string Hmac(string secret, string body)
{
    using var h = new HMACSHA256(Encoding.UTF8.GetBytes(secret));
    return Convert.ToHexString(h.ComputeHash(Encoding.UTF8.GetBytes(body))).ToLower();
}

app.MapPost("/payments", async (HttpContext ctx, PayReq p) =>
{
    if (!ctx.InRole("CLIENTE") || ctx.UserId() is not { } cid) return Ext.Forbidden();
    var metodo = (p.Metodo ?? "SERVIPAG").ToUpperInvariant();
    if (!metodos.Contains(metodo)) return Results.BadRequest(new { error = "Método de pago no soportado" }); // antes: 500 si superaba 15 caracteres
    HttpResponseMessage r;
    try { r = await http.CreateClient().SendAsync(Req(HttpMethod.Get, $"{ordersUrl}/orders/{p.IdPedido}", ctx)); }
    catch { return Results.Json(new { error = "Pedidos no disponible" }, statusCode: 503); }
    if (!r.IsSuccessStatusCode) return Results.NotFound();
    var o = (await r.Content.ReadFromJsonAsync<OrderDto>(json))!;
    if (o.IdCliente != cid) return Results.NotFound();
    if (o.Estado != "PENDIENTE_PAGO") return Results.Conflict(new { error = "Pedido no está pendiente de pago" });
    // El monto lo define el servidor (total del pedido), nunca el frontend.
    var checkout = await CreateCheckout(Environment.GetEnvironmentVariable("PAYMENT_PROVIDER") ?? "fake", o.Id, o.Total);
    // Idempotente: reintentar el inicio de pago no crea otro PAGO pendiente (antes: una fila nueva por intento).
    var prev = await db.QueryAsync("SELECT ID_PAGO FROM PAGO WHERE ID_PEDIDO=:p AND ESTADO='PENDIENTE'", ("p", o.Id));
    if (prev.Count == 0)
        await db.ExecAsync("INSERT INTO PAGO(ID_PEDIDO,REF_PEDIDO,MONTO,METODO) VALUES(:p,:r,:m,:me)",
            ("p", o.Id), ("r", o.Referencia), ("m", o.Total), ("me", metodo));
    // URL de la pasarela (sandbox) a la que el navegador redirige. El frontend no decide el pago:
    // la confirmación llega solo por el webhook firmado (HMAC) del proveedor.
    var checkoutBase = Environment.GetEnvironmentVariable("PAYMENT_CHECKOUT_URL") ?? "http://localhost:5100";
    app.Logger.LogInformation("PAGO iniciado: pedido {r} cliente {c} monto {m} (definido por el servidor) método {me}", o.Referencia, cid, o.Total, metodo);
    return Results.Ok(new { idPedido = o.Id, monto = o.Total, checkoutId = checkout, reutilizado = prev.Count > 0,
        checkoutUrl = $"{checkoutBase}/checkout?id={Uri.EscapeDataString(checkout)}" });
});

// Webhook del proveedor: firma HMAC, idempotente, monto verificado contra el pedido.
// Mejora C8: el pago y sus efectos (pedido PAGADO, confirmar stock, despacho, boleta) se guardan en UNA
// transacción (tabla OUTBOX_EVENTO). Si un servicio está caído, el efecto queda pendiente y se reintenta;
// antes se perdía y el job de expiración terminaba ANULANDO un pedido ya pagado.
app.MapPost("/payments/webhook", async (HttpContext ctx) =>
{
    using var sr = new StreamReader(ctx.Request.Body);
    var body = await sr.ReadToEndAsync();
    var sig = ctx.Request.Headers["X-Signature"].FirstOrDefault() ?? "";
    var expected = Hmac(webhookSecret, body);
    if (!CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(sig), Encoding.UTF8.GetBytes(expected)))
    {
        app.Logger.LogWarning("SECRETOS: webhook RECHAZADO: la firma X-Signature no coincide con HMAC-SHA256(WEBHOOK_SECRET de Vault) -> 401");
        return Results.Json(new { error = "Firma inválida" }, statusCode: 401);
    }
    app.Logger.LogInformation("SECRETOS: webhook ACEPTADO: firma HMAC-SHA256 verificada con WEBHOOK_SECRET (Vault)");
    Webhook? w;
    try { w = JsonSerializer.Deserialize<Webhook>(body, json); }
    catch (JsonException) { return Results.BadRequest(new { error = "JSON inválido" }); }
    if (w is null || string.IsNullOrWhiteSpace(w.TxId) || w.TxId.Length > 60) return Results.BadRequest(new { error = "Webhook incompleto" });
    if (w.Status != "APPROVED") return Results.Ok(new { ignorado = true });

    HttpResponseMessage r;
    try { r = await http.CreateClient().SendAsync(Req(HttpMethod.Get, $"{ordersUrl}/orders/{w.OrderId}", ctx)); }
    catch { return Results.Json(new { error = "Pedidos no disponible, el proveedor debe reintentar" }, statusCode: 503); }
    if (!r.IsSuccessStatusCode) return Results.NotFound();
    var o = (await r.Content.ReadFromJsonAsync<OrderDto>(json))!;
    if (w.Amount != o.Total)
    {
        app.Logger.LogWarning("PAGO rechazado: el proveedor informa {a} y el pedido {r} vale {t} -> 422", w.Amount, o.Referencia, o.Total);
        return Results.Json(new { error = "Monto no coincide" }, statusCode: 422);
    }
    if (o.Estado == "ANULADO") return Results.Conflict(new { error = "Pedido anulado" });

    var detalle = JsonSerializer.Serialize(new { o.Referencia, o.Items, o.Subtotal, o.CostoEnvio, o.Total });
    var cid = ctx.Items["X-Correlation-Id"] as string;
    var res = await db.InTransactionAsync(async tx =>
    {
        var x = await tx.CallAsync("SP_CONFIRMAR_PAGO",
            [("p_pedido", o.Id), ("p_ref", o.Referencia), ("p_monto", o.Total), ("p_metodo", "SERVIPAG"), ("p_tx", w.TxId),
             ("p_cliente", o.IdCliente), ("p_detalle", detalle)],
            [("o_dup", OracleDbType.Int32, 0), ("o_boleta", OracleDbType.Varchar2, 20)]);
        if (x["o_dup"] != "1")
        {
            var payload = JsonSerializer.Serialize(new EvPayload(o.Id, o.Referencia, o.IdCliente, o.Direccion, o.Total, x["o_boleta"]), json);
            foreach (var tipo in OutboxProcessor.EfectosDelPago)
                await tx.ExecAsync("INSERT INTO OUTBOX_EVENTO(ID_PEDIDO,TIPO,PAYLOAD,CORRELATION_ID) VALUES(:p,:t,:pl,:c)",
                    ("p", o.Id), ("t", tipo), ("pl", payload), ("c", cid));
        }
        return x;
    });
    if (res["o_dup"] == "1")
    {
        app.Logger.LogInformation("PAGO duplicado ignorado (tx {tx} ya registrada): no hay doble cobro", w.TxId);
        return Results.Ok(new { duplicado = true, boleta = res["o_boleta"] });
    }
    app.Logger.LogInformation("PAGO confirmado: pedido {r} monto {m} boleta {b}; 4 efectos guardados en OUTBOX_EVENTO", o.Referencia, o.Total, res["o_boleta"]);

    // Ya está todo guardado: se intenta entregar de inmediato; lo que falle lo reintenta el worker.
    try { await outbox.RunOnceAsync(esperar: true, soloPedido: o.Id); }
    catch (Exception e) { app.Logger.LogWarning("Entrega inmediata del outbox falló; la reintentará el worker: {m}", e.Message); }
    var pend = await db.QueryAsync("SELECT COUNT(*) N FROM OUTBOX_EVENTO WHERE ID_PEDIDO=:p AND ESTADO<>'ENVIADO'", ("p", o.Id));
    return Results.Ok(new { confirmado = true, boleta = res["o_boleta"], efectosPendientes = Convert.ToInt32(pend[0]["N"]) });
});

app.MapGet("/receipts/{orderId:long}", async (HttpContext ctx, long orderId) =>
{
    if (ctx.UserId() is null) return Results.Unauthorized();
    var r = await db.QueryAsync("SELECT NUMERO,ID_CLIENTE,TOTAL,DETALLE_JSON,EMITIDA FROM BOLETA WHERE ID_PEDIDO=:i", ("i", orderId));
    if (r.Count == 0) return Results.NotFound();
    var owner = Convert.ToInt64(r[0]["ID_CLIENTE"]);
    if (!(ctx.InRole("ADMIN", "CAJERO", "DUENO") || (ctx.InRole("CLIENTE") && ctx.UserId() == owner))) return Results.NotFound();
    return Results.Ok(new { numero = r[0]["NUMERO"], total = Convert.ToInt64(r[0]["TOTAL"]), emitida = r[0]["EMITIDA"],
        detalle = JsonSerializer.Deserialize<JsonElement>(r[0]["DETALLE_JSON"]!.ToString()!) });
});

app.MapPost("/receipts/{orderId:long}/resend", async (HttpContext ctx, long orderId) =>
{
    if (!ctx.InRole("ADMIN", "CAJERO")) return Ext.Forbidden();
    var r = await db.QueryAsync("SELECT NUMERO,ID_CLIENTE,TOTAL FROM BOLETA WHERE ID_PEDIDO=:i", ("i", orderId));
    if (r.Count == 0) return Results.NotFound();
    // Mejora: también pasa por el outbox (antes: NullReference si Clients no respondía).
    var payload = JsonSerializer.Serialize(new EvPayload(orderId, "", Convert.ToInt64(r[0]["ID_CLIENTE"]), "",
        Convert.ToInt64(r[0]["TOTAL"]), r[0]["NUMERO"]?.ToString()), json);
    await db.ExecAsync("INSERT INTO OUTBOX_EVENTO(ID_PEDIDO,TIPO,PAYLOAD,CORRELATION_ID) VALUES(:p,'BOLETA_REENVIAR',:pl,:c)",
        ("p", orderId), ("pl", payload), ("c", ctx.Items["X-Correlation-Id"] as string));
    try { await outbox.RunOnceAsync(esperar: true, soloPedido: orderId); }
    catch (Exception e) { app.Logger.LogWarning("Reenvío quedó en el outbox: {m}", e.Message); }
    return Results.Accepted();
});

// Visibilidad del outbox para administración (y para la demo): estado de cada efecto del pago.
app.MapGet("/admin/outbox", async (HttpContext ctx, long? pedido, string? estado) =>
{
    if (!ctx.InRole("ADMIN")) return Ext.Forbidden();
    var rows = await db.QueryAsync(@"SELECT ID_EVENTO,ID_PEDIDO,TIPO,ESTADO,INTENTOS,ULTIMO_ERROR,CREADO,ENVIADO FROM OUTBOX_EVENTO
        WHERE (:p IS NULL OR ID_PEDIDO=:p) AND (:e IS NULL OR ESTADO=:e) ORDER BY ID_EVENTO DESC FETCH FIRST 50 ROWS ONLY",
        ("p", pedido), ("e", estado));
    return Results.Ok(rows.Select(x => new { id = Convert.ToInt64(x["ID_EVENTO"]), idPedido = Convert.ToInt64(x["ID_PEDIDO"]),
        tipo = x["TIPO"], estado = x["ESTADO"], intentos = Convert.ToInt32(x["INTENTOS"]), ultimoError = x["ULTIMO_ERROR"],
        creado = x["CREADO"], enviado = x["ENVIADO"] }));
});

app.MapGet("/reports/sales", async (HttpContext ctx, DateTime? desde, DateTime? hasta) =>
{
    if (!ctx.InRole("ADMIN", "DUENO")) return Ext.Forbidden();
    var d = desde ?? DateTime.Today.AddDays(-30); var h = hasta ?? DateTime.Today;
    if (h < d || (h - d).TotalDays > 366) return Results.BadRequest(new { error = "Rango inválido" });
    var rows = await db.QueryAsync("SELECT TRUNC(FECHA) DIA, COUNT(*) CANTIDAD, SUM(TOTAL) TOTAL FROM VENTA WHERE FECHA>=:d AND FECHA<:h+1 GROUP BY TRUNC(FECHA) ORDER BY 1",
        ("d", d), ("h", h));
    return Results.Ok(rows.Select(x => new { dia = x["DIA"], cantidad = Convert.ToInt32(x["CANTIDAD"]), total = Convert.ToInt64(x["TOTAL"]) }));
});

app.Run();

record PayReq(long IdPedido, string? Metodo);
record Webhook(long OrderId, string TxId, long Amount, string Status);
record OItem(long IdProducto, string Nombre, long PrecioUnitario, int Cantidad);
record OrderDto(long Id, string Referencia, long IdCliente, string Estado, long Subtotal, long CostoEnvio, long Total, string Direccion, OItem[] Items);
record Elig(bool Elegible, string? Correo, string? Telefono);
record EvPayload(long IdPedido, string Referencia, long IdCliente, string Direccion, long Total, string? Boleta);
public partial class Program { }

/// <summary>
/// Entrega los efectos del pago guardados en OUTBOX_EVENTO. Garantía "al menos una vez":
/// los destinos son idempotentes (estado igual = OK, despacho único por pedido, confirmar reserva repetida = OK).
/// Reintento con espera exponencial (5 s, 10 s, 20 s ... máx. 5 min); tras 10 intentos o un error
/// definitivo (4xx) el evento queda FALLIDO y visible en /admin/outbox.
/// </summary>
class OutboxProcessor(Db db, IHttpClientFactory http, ILogger<OutboxProcessor> log) : BackgroundService
{
    public static readonly string[] EfectosDelPago = ["PEDIDO_PAGADO", "RESERVA_CONFIRMAR", "DESPACHO_CREAR", "BOLETA_NOTIFICAR"];
    const int MaxIntentos = 10;
    static readonly JsonSerializerOptions J = new(JsonSerializerDefaults.Web);
    readonly SemaphoreSlim _lock = new(1, 1);
    readonly string ordersUrl = Environment.GetEnvironmentVariable("ORDERS_URL") ?? "http://orders:8080";
    readonly string invUrl = Environment.GetEnvironmentVariable("INVENTORY_URL") ?? "http://inventory:8080";
    readonly string delUrl = Environment.GetEnvironmentVariable("DELIVERY_URL") ?? "http://delivery:8080";
    readonly string notUrl = Environment.GetEnvironmentVariable("NOTIFICATIONS_URL") ?? "http://notifications:8080";
    readonly string cliUrl = Environment.GetEnvironmentVariable("CLIENTS_URL") ?? "http://clients:8080";
    readonly string myKey = Secrets.Get("SVC_PAYMENTS_KEY");

    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            try { await RunOnceAsync(); }
            catch (Exception e) { log.LogWarning("Outbox: {m}", e.Message); }
            try { await Task.Delay(TimeSpan.FromSeconds(3), ct); } catch (OperationCanceledException) { }
        }
    }

    /// <summary>Procesa los eventos pendientes cuya hora de reintento ya llegó. Un solo procesamiento a la vez.
    /// El worker no espera (si está ocupado, pasa); el webhook sí espera su turno para entregar al instante.</summary>
    public async Task RunOnceAsync(bool esperar = false, long? soloPedido = null)
    {
        if (!await _lock.WaitAsync(esperar ? TimeSpan.FromSeconds(10) : TimeSpan.Zero)) return;
        try
        {
            const string sql = @"SELECT ID_EVENTO,TIPO,PAYLOAD,CORRELATION_ID FROM OUTBOX_EVENTO
                WHERE ESTADO='PENDIENTE' AND PROXIMO_INTENTO<=SYSTIMESTAMP AND (:p IS NULL OR ID_PEDIDO=:p)
                ORDER BY ID_EVENTO FETCH FIRST 20 ROWS ONLY";
            // El sondeo periódico del worker no se registra (sería una línea cada 3 s); la entrega desde el webhook sí.
            var rows = soloPedido is null ? await db.QuietQueryAsync(sql, ("p", soloPedido)) : await db.QueryAsync(sql, ("p", soloPedido));
            foreach (var r in rows)
            {
                var id = Convert.ToInt64(r["ID_EVENTO"]);
                var tipo = (string)r["TIPO"]!;
                // Cada efecto se registra con el cid de la compra que lo originó (guardado en OUTBOX_EVENTO).
                using var scope = r["CORRELATION_ID"] is string ecid && soloPedido is null ? log.BeginScope("cid={Cid}", ecid) : null;
                try
                {
                    var p = JsonSerializer.Deserialize<EvPayload>((string)r["PAYLOAD"]!, J)!;
                    var resp = await Deliver(tipo, p, r["CORRELATION_ID"] as string);
                    var code = (int)resp.StatusCode;
                    if (resp.IsSuccessStatusCode)
                    {
                        await db.ExecAsync("UPDATE OUTBOX_EVENTO SET ESTADO='ENVIADO', INTENTOS=INTENTOS+1, ENVIADO=SYSTIMESTAMP, ULTIMO_ERROR=NULL WHERE ID_EVENTO=:i", ("i", id));
                        log.LogInformation("Outbox {id} {tipo} entregado (HTTP {code}, firmado con X-Service-Key de payments)", id, tipo, code);
                    }
                    else if (code >= 400 && code < 500 && code != 408 && code != 429)
                        await Fail(id, tipo, $"HTTP {code} (definitivo)", permanent: true);
                    else
                        await Fail(id, tipo, $"HTTP {code}", permanent: false);
                }
                catch (Exception e) { await Fail(id, tipo, e.GetType().Name + ": " + e.Message, permanent: false); }
            }
        }
        finally { _lock.Release(); }
    }

    async Task Fail(long id, string tipo, string error, bool permanent)
    {
        if (error.Length > 300) error = error[..300];
        log.LogWarning("Outbox {id} {tipo} falló: {e}", id, tipo, error);
        await db.ExecAsync(@"UPDATE OUTBOX_EVENTO SET INTENTOS=INTENTOS+1, ULTIMO_ERROR=:e,
            ESTADO=CASE WHEN :perm=1 OR INTENTOS+1>=:tope THEN 'FALLIDO' ELSE 'PENDIENTE' END,
            PROXIMO_INTENTO=SYSTIMESTAMP + NUMTODSINTERVAL(LEAST(POWER(2,INTENTOS)*5,300),'SECOND')
            WHERE ID_EVENTO=:i", ("e", error), ("perm", permanent ? 1 : 0), ("tope", MaxIntentos), ("i", id));
    }

    HttpRequestMessage Req(HttpMethod m, string url, string? cid, object? body = null)
    {
        var r = new HttpRequestMessage(m, url);
        r.Headers.Add("X-Service-Key", myKey);
        if (cid != null) r.Headers.Add("X-Correlation-Id", cid);
        if (body != null) r.Content = JsonContent.Create(body);
        return r;
    }

    async Task<Elig> Contacto(long idCliente, string? cid)
    {
        var e = await http.CreateClient().SendAsync(Req(HttpMethod.Get, $"{cliUrl}/clients/{idCliente}/eligibility", cid));
        e.EnsureSuccessStatusCode(); // si Clients no responde, se reintenta más tarde
        return (await e.Content.ReadFromJsonAsync<Elig>(J))!;
    }

    async Task<HttpResponseMessage> Deliver(string tipo, EvPayload p, string? cid)
    {
        var cl = http.CreateClient();
        switch (tipo)
        {
            case "PEDIDO_PAGADO":
                return await cl.SendAsync(Req(HttpMethod.Patch, $"{ordersUrl}/orders/{p.IdPedido}/status", cid, new { Estado = "PAGADO" }));
            case "RESERVA_CONFIRMAR":
                return await cl.SendAsync(Req(HttpMethod.Post, $"{invUrl}/stock/reservations/{Uri.EscapeDataString(p.Referencia)}/confirm", cid));
            case "DESPACHO_CREAR":
            {
                var c = await Contacto(p.IdCliente, cid);
                return await cl.SendAsync(Req(HttpMethod.Post, $"{delUrl}/dispatch-orders", cid,
                    new { IdPedido = p.IdPedido, IdCliente = p.IdCliente, Direccion = p.Direccion, Telefono = c.Telefono }));
            }
            case "BOLETA_NOTIFICAR":
            case "BOLETA_REENVIAR":
            {
                var c = await Contacto(p.IdCliente, cid);
                if (string.IsNullOrEmpty(c.Correo)) throw new InvalidOperationException("Cliente sin correo");
                var asunto = $"Boleta {p.Boleta}" + (tipo == "BOLETA_REENVIAR" ? " (reenvío)" : "");
                return await cl.SendAsync(Req(HttpMethod.Post, $"{notUrl}/notifications", cid,
                    new { Tipo = "BOLETA", Destinatario = c.Correo, Asunto = asunto, Cuerpo = $"Pago recibido por ${p.Total}. Pedido {p.Referencia}." }));
            }
            default:
                throw new NotSupportedException("Tipo de evento desconocido: " + tipo);
        }
    }
}
