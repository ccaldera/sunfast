<#
Despliega Sunfast en Azure App Service (Linux, Python 3.12, B1, una instancia).
Uso: .\deploy\azure.ps1 -Name <nombre> -WebhookUrl <url> [-Margen 0.12] [-RedeployOnly]
No escribe secretos en archivos.
#>
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$ResourceGroup = "sunfast-rg",
    [string]$Location = "centralus",
    [Parameter(Mandatory = $true)][string]$WebhookUrl,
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
    Write-Host "1. Desplegando codigo (az webapp up)..."
    Invoke-Az webapp up --runtime PYTHON:3.12 --sku B1 --name $Name --resource-group $ResourceGroup --location $Location

    if ($RedeployOnly) {
        Write-Host "Redeploy listo: https://$Name.azurewebsites.net/mcp"
        return
    }

    Write-Host "2. Comando de inicio y Always On..."
    Invoke-Az webapp config set --name $Name --resource-group $ResourceGroup --startup-file "uvicorn app:app --host 0.0.0.0 --port 8000" --always-on true

    Write-Host "3. TOKEN_SECRET (se conserva si ya existe)..."
    $existente = & az webapp config appsettings list --name $Name --resource-group $ResourceGroup --query "[?name=='TOKEN_SECRET'].value | [0]" -o tsv
    if ($LASTEXITCODE -ne 0) { throw "az fallo al leer app settings" }
    if ([string]::IsNullOrWhiteSpace($existente)) {
        $bytes = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        $rng.GetBytes($bytes)
        $secret = [Convert]::ToBase64String($bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    } else {
        $secret = $existente.Trim()
    }

    Write-Host "4. App Settings..."
    Invoke-Az webapp config appsettings set --name $Name --resource-group $ResourceGroup --output none --settings `
        "BASE_URL=https://$Name.azurewebsites.net" `
        "MARGEN=$Margen" `
        "WEBHOOK_URL=$WebhookUrl" `
        "TOKEN_SECRET=$secret" `
        "DB_PATH=/home/data/sunfast.db" `
        "SCM_DO_BUILD_DURING_DEPLOYMENT=true" `
        "WEBSITES_PORT=8000"

    Write-Host "5. Logs..."
    Invoke-Az webapp log config --name $Name --resource-group $ResourceGroup --application-logging filesystem --docker-container-logging filesystem --level information

    Write-Host "6. Una sola instancia..."
    $planId = & az webapp show --name $Name --resource-group $ResourceGroup --query appServicePlanId -o tsv
    if ($LASTEXITCODE -ne 0) { throw "az fallo al leer el plan" }
    Invoke-Az appservice plan update --ids $planId.Trim() --number-of-workers 1 --output none

    Write-Host ""
    Write-Host "Listo. URL del conector: https://$Name.azurewebsites.net/mcp"
    Write-Host "Logs: az webapp log tail --name $Name --resource-group $ResourceGroup"
}
finally {
    Pop-Location
}
