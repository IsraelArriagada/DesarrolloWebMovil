using CraftBeer.Shared;
using GraphQLGateway;
using HotChocolate.Execution.Configuration;

var b = WebApplication.CreateBuilder(args);
b.Logging.ClearProviders();
b.Logging.AddSimpleConsole(o => { o.SingleLine = true; o.IncludeScopes = true; o.TimestampFormat = "HH:mm:ss.fff "; });
b.Logging.AddFilter("Microsoft", LogLevel.Warning);
b.Logging.AddFilter("System.Net.Http", LogLevel.Warning);
// Evaluación 3: los secretos se piden a Vault al arrancar (fallar temprano si la política no los permite).
Secrets.Get("GATEWAY_INTERNAL_TOKEN"); Secrets.Get("SVC_GRAPHQL_KEY");
GatewayTrustMiddleware.Callers = []; // solo acepta tráfico del API Gateway (X-Gateway-Token)
b.Services.AddHttpClient("orders", c => c.BaseAddress = new Uri(Environment.GetEnvironmentVariable("ORDERS_URL") ?? "http://orders:8080"));
b.Services.AddHttpClient("inventory", c => c.BaseAddress = new Uri(Environment.GetEnvironmentVariable("INVENTORY_URL") ?? "http://inventory:8080"));
b.Services.AddHttpContextAccessor();
b.Services.AddSingleton<GraphQLGateway.Upstream>();
b.Services.AddHealthChecks();
b.Services.AddAuthorization();
b.Services
    .AddGraphQLServer()
    .AddAuthorization()
    .AddQueryType<Query>()
    .AddType<ResumenPedidoType>()
    .AddType<ItemPedidoExt>()
    .AddType<ProductoExt>()
    .AddDataLoader<ProductoByIdDataLoader>()
    .AddMaxExecutionDepthRule(5)                                   // límite de profundidad
    .ModifyRequestOptions(o =>
    {
        // Límite de costo/complejidad con los costos por defecto de HotChocolate 13 (paginación multiplica por first/last).
        // El atributo [GraphQLComplexity] de la entrega original no existe en HC 13.9 y rompía la compilación.
        o.Complexity.Enable = true;
        o.Complexity.MaximumAllowed = 150;
        o.ExecutionTimeout = TimeSpan.FromSeconds(10);
    })
    .SetPagingOptions(new HotChocolate.Types.Pagination.PagingOptions { MaxPageSize = 20, DefaultPageSize = 10, IncludeTotalCount = true })
    .ModifyOptions(o => o.EnableOneOf = false)
    .AllowIntrospection(b.Environment.IsDevelopment());
var app = b.Build();
app.UseMiddleware<CorrelationMiddleware>();
app.UseMiddleware<GatewayTrustMiddleware>();
app.UseAuthorization();
app.MapHealthChecks("/health");
app.MapGraphQL("/graphql");
app.Run();
public partial class Program { }
