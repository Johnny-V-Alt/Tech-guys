# Lightweight, proxy-independent liveness. Never query jobs/SQLite/providers here.
function Test-TechWebReady {
    param([Parameter(Mandatory=$true)][string]$BaseUrl)
    Add-Type -AssemblyName System.Net.Http
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(2)
    try {
        $response = $client.GetAsync("$BaseUrl/api/content/health").GetAwaiter().GetResult()
        try {
            if (-not $response.IsSuccessStatusCode) { return $false }
            $value = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
            return ($value.service -eq 'tech-guys' -and $value.status -eq 'ok')
        } finally { $response.Dispose() }
    } catch { return $false } finally { $client.Dispose() }
}
