param(
    [ValidateSet('Probe','Evaluate','Compare')][string]$Action = 'Probe',
    [string]$ConfigPath,
    [string]$Dataset = '.cache\archive-benchmark-20261208',
    [string]$State = '.cache\real-research-acceptance',
    [string]$Output = 'docs\evaluation\local-acceptance',
    [ValidateSet('all','dev','validation')][string]$Split = 'all',
    [ValidateRange(1,20)][int]$K = 8,
    [switch]$AllowLive
)
$ErrorActionPreference = 'Stop'
$researchAppRoot = $PSScriptRoot
Push-Location $researchAppRoot
try {
    $researchExecutable = if ($env:RESEARCH_PYTHON) { $env:RESEARCH_PYTHON } else { Join-Path $researchAppRoot '.runtime\research\Scripts\python.exe' }
    if (-not (Test-Path -LiteralPath $researchExecutable)) { throw 'Run research-setup.ps1 first.' }
    $env:PYTHONUTF8 = '1'
    $env:PRAISONAI_TELEMETRY_DISABLED = 'true'
    $env:DO_NOT_TRACK = '1'
    $env:TEMP = Join-Path $researchAppRoot '.cache\acceptance-temp'
    $env:TMP = $env:TEMP
    New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
    if ($ConfigPath) {
        $researchConfig = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
        $researchAllowed = @('RESEARCH_MODEL','OPENAI_BASE_URL','OPENAI_API_KEY','RESEARCH_EMBEDDING_URL','RESEARCH_EMBEDDING_MODEL','RESEARCH_EMBEDDING_KEY','RESEARCH_EMBEDDING_REVISION','RESEARCH_RERANK_URL','RESEARCH_RERANK_MODEL','RESEARCH_RERANK_KEY','RESEARCH_ALLOW_LOCAL_HTTP','RESEARCH_PRICE_INPUT_PER_MILLION','RESEARCH_PRICE_OUTPUT_PER_MILLION')
        foreach ($property in $researchConfig.PSObject.Properties) {
            if ($property.Name -notin $researchAllowed -or $property.Value -isnot [string] -or $property.Value -match 'REPLACE_') { throw 'Config contains unsupported fields, non-string values or placeholders.' }
            [Environment]::SetEnvironmentVariable($property.Name, $property.Value, 'Process')
        }
    }
    # Loading a file alone never opts in to sending article text to a provider.
    $env:RESEARCH_LIVE = if ($AllowLive) { '1' } else { '0' }
    if ($Action -eq 'Probe') {
        & $researchExecutable -m research.live --output (Join-Path $Output 'provider-acceptance.json')
    } else {
        $researchArgs = @('-m','research.benchmark','--dataset',$Dataset,'--state',$State,'--output',$Output,'--split',$Split,'--k',"$K")
        if ($Action -eq 'Compare') {
            if ($AllowLive) { $researchArgs += '--run-models' }
        }
        & $researchExecutable @researchArgs
    }
    if ($LASTEXITCODE -ne 0) { throw 'Acceptance command failed; inspect the output and fix the cause before retrying.' }
} finally { Pop-Location }
