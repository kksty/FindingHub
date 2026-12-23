$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Invoke-HubCompose {
    docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Compose failed: $args" }
}
Invoke-HubCompose config --quiet
Invoke-HubCompose build hub
Invoke-HubCompose up -d --wait db
Invoke-HubCompose stop backup hub
try {
    Invoke-HubCompose run --rm --no-deps backup upgrade
} catch {
    Invoke-HubCompose start hub
    throw
}
Invoke-HubCompose up -d --wait
Invoke-RestMethod -Uri "http://127.0.0.1:18766/health"
