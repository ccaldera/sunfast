<#
Despliega Sunfast en Azure App Service (Linux, Python 3.12, B1, una instancia, Always On).
Uso:
  .\deploy\azure.ps1 -Name <nombre-unico> [-WebhookUrl <url>] [-Margen 0.12]
  .\deploy\azure.ps1 -Name <nombre-unico> -RedeployOnly     # solo sube el código del último commit
Sube un zip de `git archive HEAD` (solo archivos versionados: nunca .env, .venv ni bases locales).
No escribe secretos en archivos: TOKEN_SECRET se genera y vive solo en App Settings.
#>
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$ResourceGroup = "sunfast-rg",
    [string]$Location = "westus2",
    [string]$WebhookUrl = "",
    [string]$Margen = "0.12",
    [switch]$RedeployOnly
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Az {
    & az @args
    if ($LASTEXITCODE -ne 0) { throw "az fallo: az $($args -join ' ')" }
}

Push-Location $root
try {
    if (-not $RedeployOnly) {
        Write-Host "1. Grupo, plan B1 (1 instancia) y web app..."
        Invoke-Az group create -n $ResourceGroup -l $Location -o none
        Invoke-Az appservice plan create -g $ResourceGroup -n "$Name-plan" --is-linux --sku B1 --number-of-workers 1 -l $Location -o none
        Invoke-Az webapp create -g $ResourceGroup -p "$Name-plan" -n $Name --runtime "PYTHON:3.12" -o none

        Write-Host "2. TOKEN_SECRET (se conserva si ya existe)..."
        $existente = & az webapp config appsettings list -g $ResourceGroup -n $Name --query "[?name=='TOKEN_SECRET'].value | [0]" -o tsv
        if ($LASTEXITCODE -ne 0) { throw "az fallo al leer app settings" }
        if ([string]::IsNullOrWhiteSpace($existente)) {
            $bytes = New-Object byte[] 32
            [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
            $secret = [Convert]::ToBase64String($bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
        } else {
            $secret = $existente.Trim()
        }

        Write-Host "3. App Settings..."
        Invoke-Az webapp config appsettings set -g $ResourceGroup -n $Name -o none --settings `
            "BASE_URL=https://$Name.azurewebsites.net" `
            "MARGEN=$Margen" `
            "WEBHOOK_URL=$WebhookUrl" `
            "TOKEN_SECRET=$secret" `
            "DB_PATH=/home/data/sunfast.db" `
            "SCM_DO_BUILD_DURING_DEPLOYMENT=true" `
            "WEBSITES_PORT=8000"

        Write-Host "4. Inicio, Always On, HTTPS y logs..."
        Invoke-Az webapp config set -g $ResourceGroup -n $Name -o none --startup-file "uvicorn app:app --host 0.0.0.0 --port 8000" --always-on true
        Invoke-Az webapp update -g $ResourceGroup -n $Name --https-only true -o none
        Invoke-Az webapp log config -g $ResourceGroup -n $Name --application-logging filesystem --docker-container-logging filesystem --level information -o none
    }

    Write-Host "5. Subiendo el código del último commit..."
    $zip = Join-Path ([System.IO.Path]::GetTempPath()) "sunfast-app.zip"
    git archive --format=zip -o $zip HEAD
    if ($LASTEXITCODE -ne 0) { throw "git archive fallo" }
    Invoke-Az webapp deploy -g $ResourceGroup -n $Name --src-path $zip --type zip --async false -o none

    Write-Host ""
    Write-Host "Listo. URL del conector: https://$Name.azurewebsites.net/mcp"
    Write-Host "Logs: az webapp log tail -g $ResourceGroup -n $Name"
}
finally {
    Pop-Location
}
