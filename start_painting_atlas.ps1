$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$siteUrl = 'http://localhost:8501'

function Test-PaintingAtlas {
    try {
        $response = Invoke-WebRequest -Uri $siteUrl -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}
function Show-LaunchError($message) {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show($message, 'Painting Atlas', 'OK', 'Error') | Out-Null
}

if (Test-PaintingAtlas) {
    Start-Process $siteUrl
    exit 0
}

$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    Show-LaunchError "Project Python environment not found:`n$pythonPath"
    exit 1
}
$logDir = Join-Path $projectRoot 'blender_output\launcher_logs'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$stdoutPath = Join-Path $logDir 'streamlit.out.log'
$stderrPath = Join-Path $logDir 'streamlit.err.log'
$server = Start-Process -FilePath $pythonPath `
    -ArgumentList @('-m', 'streamlit', 'run', 'app.py', '--server.headless=true', '--server.port=8501') `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath

for ($attempt = 0; $attempt -lt 60; $attempt++) {
    if (Test-PaintingAtlas) {
        Start-Process $siteUrl
        exit 0
    }
    if ($server.HasExited) {
        Show-LaunchError "Painting Atlas did not start. Check the log files in:`n$logDir"
        exit 1
    }
    Start-Sleep -Seconds 1
}
Show-LaunchError "Painting Atlas is taking longer than expected to start. Try opening:`n$siteUrl`nLogs are in:`n$logDir"
