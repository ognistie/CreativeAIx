#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Store,
    [Parameter(Mandatory)][string]$PythonExecutable,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$TrustSha256,
    [string]$PublicModulus,
    [string]$PublicModulusBase64
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ([bool]$PublicModulus -eq [bool]$PublicModulusBase64) { throw 'Informe uma única origem de chave pública.' }
if (-not [IO.Path]::IsPathFullyQualified($PythonExecutable)) { throw 'Informe o interpretador aprovado por caminho absoluto.' }
$python = Get-Item -LiteralPath $PythonExecutable
if ($python.PSIsContainer -or ($python.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Interpretador inválido.' }
$arguments = @('-B', (Join-Path $PSScriptRoot '../app/core/release_slots.py'), '--operation', 'Launch',
               '--store', $Store, '--trust-sha256', $TrustSha256, '--powershell', (Get-Process -Id $PID).Path)
if ($PublicModulus) { $arguments += @('--public-modulus', $PublicModulus) }
else { $arguments += @('--public-modulus-base64', $PublicModulusBase64) }
# Mantém o supervisor vivo: a execução conserva a exclusão mútua com instalação/rollback.
& $python.FullName @arguments
if ($LASTEXITCODE -ne 0) { throw 'Execução da distribuição falhou ou foi recusada.' }
