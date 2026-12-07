<#
.SYNOPSIS
  Start the triage app, run showcase requests, and open it in the browser.

.DESCRIPTION
  Run from the repo root after the README setup (venv + requirements):
    powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
  Uses the first free port from 8000 upward. Press Enter at the end to stop the server.

.PARAMETER NoBrowser
  Don't open the browser.
.PARAMETER NoWait
  Stop the server right after the showcase (for automated checks).
#>
param([switch]$NoBrowser, [switch]$NoWait)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "No virtual environment found. Follow the README setup first (python -m venv .venv ...)."
}

$port = 8000
while (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { $port++ }
$base = "http://127.0.0.1:$port"

Write-Host "Starting the app on $base ..." -ForegroundColor Cyan
$server = Start-Process -FilePath $python -WorkingDirectory $root -PassThru -WindowStyle Hidden `
    -ArgumentList "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "$port"

try {
    $health = $null
    for ($i = 0; $i -lt 60 -and -not $health; $i++) {
        Start-Sleep -Milliseconds 500
        try { $health = Invoke-RestMethod "$base/health" } catch { }
    }
    if (-not $health) { throw "The server did not start within 30 seconds." }
    if (-not $health.model_loaded) { throw "The server started but the model is not loaded (see README)." }
    Write-Host "Model ready: $($health.model_version)`n" -ForegroundColor Green

    function Show-Prediction($text, $r) {
        $flag = if ($r.needs_review) { "  -> HUMAN REVIEW FIRST" } else { "" }
        Write-Host ("  {0}" -f $text) -ForegroundColor White
        Write-Host ("    intent: {0}  ({1:P1})   queue: {2}{3}" -f $r.label, $r.score, $r.queue, $flag)
        $why = if ($r.evidence.Count) { $r.evidence -join " | " } else { "(no supporting terms)" }
        Write-Host ("    why:    {0}" -f $why) -ForegroundColor DarkGray
    }

    Write-Host "1) Single messages (POST /predict)" -ForegroundColor Cyan
    foreach ($text in @(
        "I was charged twice for the same coffee",
        "someone stole my phone",
        "Someone used my card in another country and I don't recognise the payment"
    )) {
        $body = @{ text = $text } | ConvertTo-Json -Compress
        Show-Prediction $text (Invoke-RestMethod "$base/predict" -Method Post -ContentType "application/json" -Body $body)
    }

    Write-Host "`n2) A batch (POST /predict/batch)" -ForegroundColor Cyan
    $texts = @("My card still hasn't arrived after two weeks", "How do I reset my PIN?", "Why was I charged a fee for withdrawing cash?")
    $batch = Invoke-RestMethod "$base/predict/batch" -Method Post -ContentType "application/json" `
        -Body (@{ texts = $texts } | ConvertTo-Json -Compress)
    for ($i = 0; $i -lt $texts.Count; $i++) { Show-Prediction $texts[$i] $batch.results[$i] }

    Write-Host "`n3) Input validation (empty message)" -ForegroundColor Cyan
    try {
        Invoke-RestMethod "$base/predict" -Method Post -ContentType "application/json" -Body '{"text": "   "}' | Out-Null
    } catch {
        $err = $_.ErrorDetails.Message | ConvertFrom-Json
        Write-Host ("    {0} -> {1}: {2}" -f [int]$_.Exception.Response.StatusCode, $err.error.code, $err.error.message)
    }

    if (-not $NoBrowser) { Start-Process $base }
    if (-not $NoWait) {
        Write-Host "`nThe app is running at $base (single messages at the top, Batch triage below)." -ForegroundColor Green
        Read-Host "Press Enter to stop the server" | Out-Null
    }
}
finally {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    Write-Host "Server stopped."
}
