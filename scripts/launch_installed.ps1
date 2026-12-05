#requires -Version 7.4
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Configuration)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$file = Get-Item -LiteralPath $Configuration
if ($file.PSIsContainer -or $file.Length -gt 16384 -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Configuração de distribuição inválida.'
}
$config = [IO.File]::ReadAllText($file.FullName) | ConvertFrom-Json -AsHashtable
if ($config.schema -ne 1 -or @($config.Keys | Where-Object { $_ -notin @('schema','store','python','pin','modulus') }).Count) {
    throw 'Contrato de inicialização inválido.'
}
& (Join-Path $PSScriptRoot 'launch_release.ps1') -Store $config.store -PythonExecutable $config.python `
    -TrustSha256 $config.pin -PublicModulusBase64 $config.modulus
if ($LASTEXITCODE -ne 0) { throw 'A distribuição autenticada não iniciou.' }
