param([string]$PythonExecutable = 'python')
$ErrorActionPreference = 'Stop'
$researchRoot = $PSScriptRoot
$researchEnv = Join-Path $researchRoot '.runtime\research'
& $PythonExecutable -m venv $researchEnv
if ($LASTEXITCODE -ne 0) { throw 'Unable to create research Python environment.' }
$researchPython = Join-Path $researchEnv 'Scripts\python.exe'
& $researchPython -m pip install -r (Join-Path $researchRoot 'research-requirements.lock.txt')
if ($LASTEXITCODE -ne 0) { throw 'Research dependency installation failed.' }
& $researchPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Research dependencies are incompatible.' }
Write-Host 'Research environment installed. Model and embedding credentials remain unconfigured.'
