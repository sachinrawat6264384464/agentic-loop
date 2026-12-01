param(
    [string]$SessionId
)
$Root = Split-Path -Parent $PSScriptRoot
Set-Location "$Root\backend"
$Py = "$Root\backend\.venv\Scripts\python.exe"
if ($SessionId) {
    & $Py -m app.cli logs $SessionId
} else {
    & $Py -m app.cli list-sessions
}
