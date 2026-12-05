#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Store,
    [Parameter(Mandatory)][string]$PythonExecutable,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$TrustSha256,
    [string]$PublicModulus,
    [string]$PublicModulusBase64,
    [string]$PackageDirectory,
    [ValidateSet('Install','Recover','Rollback','Status')][string]$Operation = 'Install'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ([bool]$PublicModulus -eq [bool]$PublicModulusBase64) { throw 'Informe uma única origem de chave pública.' }
if (-not [IO.Path]::IsPathFullyQualified($PythonExecutable)) { throw 'Informe o interpretador aprovado por caminho absoluto.' }
$python = Get-Item -LiteralPath $PythonExecutable
if ($python.PSIsContainer -or ($python.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Interpretador inválido.' }
$controller = Join-Path $PSScriptRoot '../app/core/release_slots.py'
$arguments = @('-B', $controller, '--operation', $Operation, '--store', $Store, '--trust-sha256', $TrustSha256,
               '--powershell', (Get-Process -Id $PID).Path)
if ($PublicModulus) { $arguments += @('--public-modulus', $PublicModulus) }
else { $arguments += @('--public-modulus-base64', $PublicModulusBase64) }
if ($Operation -eq 'Install') {
    if (-not $PackageDirectory) { throw 'Informe o diretório do pacote final assinado.' }
    $arguments += @('--package', $PackageDirectory)
}
# O bootstrap e o pin são externos ao pacote; nenhum pip, setup, rede ou privilégio é utilizado.
& $python.FullName @arguments
if ($LASTEXITCODE -ne 0) { throw 'Instalação/distribuição recusada; consulte a transação antes de iniciar.' }
