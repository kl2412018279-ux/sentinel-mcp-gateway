using System.Net.Http.Headers;
using ModelContextProtocol.Client;
using ModelContextProtocol.Protocol;

static async Task RunAsRoleAsync(string roleLabel, string bearerToken)
{
    Console.WriteLine($"\n=== Connecting C# MCP Client as {roleLabel} ===");

    using var httpClient = new HttpClient();
    httpClient.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", bearerToken);
    httpClient.DefaultRequestHeaders.Add("X-Client-App", "dotnet8-console-client");

    var transport = new HttpClientTransport(
        new HttpClientTransportOptions
        {
            Endpoint = new Uri("http://127.0.0.1:8000/mcp"),
            TransportMode = HttpTransportMode.StreamableHttp
        },
        httpClient
    );

    await using var mcpClient = await McpClient.CreateAsync(transport);

    var tools = await mcpClient.ListToolsAsync();
    Console.WriteLine($"Discovered {tools.Count} governed MCP tools: {string.Join(", ", tools.Select(t => t.Name))}");

    var result = await mcpClient.CallToolAsync(
        "search_m365_knowledge",
        new Dictionary<string, object?> { ["query"] = "" }
    );

    foreach (var block in result.Content)
    {
        if (block is TextContentBlock textBlock)
        {
            Console.WriteLine(textBlock.Text);
        }
    }
}

await RunAsRoleAsync("INTERN / VIEWER (sk-viewer-demo)", "sk-viewer-demo");
await RunAsRoleAsync("FINANCE ADMIN (sk-admin-demo)", "sk-admin-demo");