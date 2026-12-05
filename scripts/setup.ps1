param([string]$PythonExecutable = 'py', [string]$SignedPackageDirectory,
      [string]$DistributionStore, [string]$TrustSha256, [string]$PublicModulusBase64,
      [switch]$CreateDistributionShortcuts)
$ErrorActionPreference = 'Stop'
if ($SignedPackageDirectory) {
    if (-not $DistributionStore -or -not $TrustSha256 -or -not $PublicModulusBase64) {
        throw 'Instalação assinada exige store, pin e chave pública aprovados.'
    }
    if (-not [IO.Path]::IsPathFullyQualified($DistributionStore) -or $DistributionStore.StartsWith('\\')) {
        throw 'Store de distribuição deve ser local e absoluto.'
    }
    $configuration = Join-Path $DistributionStore 'launch.json'
    $settings = @{ schema=1; store=[IO.Path]::GetFullPath($DistributionStore); python=[IO.Path]::GetFullPath($PythonExecutable);
                   pin=$TrustSha256.ToLowerInvariant(); modulus=$PublicModulusBase64 }
    if (Test-Path -LiteralPath $configuration) {
        $file = Get-Item -LiteralPath $configuration
        if ($file.Length -gt 16384 -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Configuração redirecionada ou inválida.' }
        $previous = [IO.File]::ReadAllText($configuration) | ConvertFrom-Json -AsHashtable
        if (@($previous.Keys).Count -ne $settings.Count) { throw 'Configuração de inicialização incompatível.' }
        foreach ($key in $settings.Keys) {
            if ($previous[$key] -cne $settings[$key]) { throw 'Confiança ou interpretador diferentes: revisão explícita necessária.' }
        }
    }
    # Caminho de distribuição usa dependências já aprovadas. Não executa pip/npm nem baixa arquivos.
    & (Join-Path $PSScriptRoot 'install_release.ps1') -Store $DistributionStore -PythonExecutable $PythonExecutable `
        -TrustSha256 $TrustSha256 -PublicModulusBase64 $PublicModulusBase64 -PackageDirectory $SignedPackageDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Pacote assinado recusado.' }
    if (-not (Test-Path -LiteralPath $configuration)) {
        $settings | ConvertTo-Json | Set-Content -LiteralPath $configuration -Encoding utf8NoBOM
    }
    if ($CreateDistributionShortcuts) {
        & $PythonExecutable (Join-Path $PSScriptRoot '../app/scripts/install_shortcuts.py') --distribution-config $configuration
        if ($LASTEXITCODE -ne 0) { throw 'Distribuição instalada; atalhos não criados.' }
    }
    Write-Output "Distribuição autenticada instalada. Inicialização: scripts/launch_installed.ps1 -Configuration $configuration"
    return
}
$repoRoot = Split-Path -Parent $PSScriptRoot
$venvPath = Join-Path $repoRoot '.venv'
$venvPython = Join-Path $venvPath 'Scripts/python.exe'
$lockPath = Join-Path $repoRoot 'app/requirements-windows-py311.lock.txt'
if (-not (Test-Path -LiteralPath $venvPython)) {
    if ($PythonExecutable -eq 'py') {
        & $PythonExecutable -3.11 -m venv $venvPath
    } else {
        & $PythonExecutable -m venv $venvPath
    }
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar ambiente virtual.' }
}
& $venvPython -c 'import sys; assert sys.version_info[:2] == (3,11), "Use Python 3.11 para o ambiente validado."'
if ($LASTEXITCODE -ne 0) { throw 'Versao Python diferente da validada.' }
& $venvPython -m pip install -r $lockPath
if ($LASTEXITCODE -ne 0) { throw 'Falha na instalacao das dependencias.' }
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependencias inconsistentes.' }
& $venvPython (Join-Path $PSScriptRoot '..\app\scripts\install_shortcuts.py')
if ($LASTEXITCODE -ne 0) { Write-Warning 'Atalhos nao criados; o app ainda abre por iniciar.cmd.' }
# Interface do app (ui/dist ja vem pronta no repositorio). Com Node instalado, gera de novo a partir do codigo.
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location (Join-Path $repoRoot 'ui')
    try {
        npm ci --no-fund --no-audit
        if ($LASTEXITCODE -eq 0) { npm run build }
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Nao deu para gerar a interface; o app usa a ui/dist do repositorio.' }
    } finally {
        Pop-Location
    }
}
Write-Output 'Ambiente preparado. Configure .env e abra o Creative AIx pelo atalho na Area de Trabalho.'
