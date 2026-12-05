#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Activate','Rollback','Status','Inspect')][string]$Operation,
    [string]$Store,
    [string]$PublicModulus,
    [string]$PublicModulusBase64,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$TrustSha256,
    [string]$PackageDirectory
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Read-LocalFile([string]$Path, [long]$Maximum) {
    $item = Get-Item -LiteralPath $Path
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $item.Length -gt $Maximum) { throw 'Arquivo de release fora dos limites.' }
    return ,([IO.File]::ReadAllBytes($item.FullName))
}

function Get-Digest([byte[]]$Bytes) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Bytes)).ToLowerInvariant()
}

function Assert-LocalDirectory([string]$Path) {
    $info = [IO.DirectoryInfo]::new([IO.Path]::GetFullPath($Path))
    if ($info.FullName.StartsWith('\\')) { throw 'Use armazenamento local.' }
    if (-not $info.Exists) { throw 'O diretório de releases precisa existir.' }
    for ($parent = $info; $null -ne $parent; $parent = $parent.Parent) {
        if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Diretório redirecionado.' }
    }
    $info.FullName
}

function Inspect-Package([string]$Directory) {
    $Directory = Assert-LocalDirectory $Directory
    $bytes = Read-LocalFile (Join-Path $Directory 'manifest.json') 65536
    $signature = Read-LocalFile (Join-Path $Directory 'manifest.sig') 1024
    if (-not $rsa.VerifyData($bytes, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256,
                            [Security.Cryptography.RSASignaturePadding]::Pss)) {
        throw 'Assinatura de release inválida.'
    }
    $manifest = [Text.UTF8Encoding]::new($false, $true).GetString($bytes) | ConvertFrom-Json -AsHashtable
    if ($manifest['product'] -cne 'Creative AIx' -or $manifest['schema'] -notin @(1, 2) -or
        ($manifest['sequence'] -isnot [long] -and $manifest['sequence'] -isnot [int]) -or
        $manifest['sequence'] -lt 1 -or $manifest['sha256'] -cnotmatch '^[a-f0-9]{64}$') {
        throw 'Manifesto de release inválido.'
    }
    $payload = Join-Path $Directory 'release.zip'
    $file = Get-Item -LiteralPath $payload
    if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $file.Length -gt 2147483648 -or
        (Get-FileHash -LiteralPath $payload -Algorithm SHA256).Hash -ne $manifest['sha256']) {
        throw 'Conteúdo de release divergente.'
    }
    if ($manifest['schema'] -eq 2) {
        $sbom = Read-LocalFile (Join-Path $Directory 'sbom.json') 16777216
        if ($manifest['sbom_sha256'] -cnotmatch '^[a-f0-9]{64}$' -or
            (Get-Digest $sbom) -cne $manifest['sbom_sha256']) { throw 'SBOM divergente.' }
    }
    @{ id = Get-Digest $bytes; sequence = $manifest['sequence']; package = $payload; manifest = $manifest }
}

function Read-Slot([string]$Id) {
    if ($Id -cnotmatch '^[a-f0-9]{64}$') { throw 'Identificador de slot inválido.' }
    $slot = Inspect-Package (Join-Path $root $Id)
    if ($slot.id -cne $Id) { throw 'Manifesto diferente do slot registrado.' }
    $slot
}

function Write-State($State) {
    $tmp = Join-Path $root ('state-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    $bytes = [Text.Encoding]::UTF8.GetBytes(($State | ConvertTo-Json -Compress))
    $stream = [IO.File]::Open($tmp, 'CreateNew', 'Write', 'None')
    try {
        $stream.Write($bytes, 0, $bytes.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    if ([IO.File]::Exists($statePath)) { [IO.File]::Replace($tmp, $statePath, [NullString]::Value) }
    else { [IO.File]::Move($tmp, $statePath) }
}

if ([bool]$PublicModulus -eq [bool]$PublicModulusBase64) { throw 'Informe uma única origem de chave pública.' }
$modulus = if ($PublicModulus) { Read-LocalFile $PublicModulus 1024 }
           else { [Convert]::FromBase64String($PublicModulusBase64) }
if ((Get-Digest $modulus) -ne $TrustSha256 -or $modulus.Length -lt 256) {
    throw 'Chave pública fora da cadeia de confiança aprovada.'
}
$rsa = [Security.Cryptography.RSA]::Create()
$lease = $null
try {
    $public = [Security.Cryptography.RSAParameters]::new()
    $public.Modulus = $modulus
    $public.Exponent = [byte[]](1, 0, 1)
    $rsa.ImportParameters($public)
    if ($Operation -eq 'Inspect') {
        Inspect-Package $PackageDirectory | ConvertTo-Json -Depth 30 -Compress
        return
    }
    $root = Assert-LocalDirectory $Store
    $lockPath = Join-Path $root 'release.lock'
    if (Test-Path -LiteralPath $lockPath) { $null = Read-LocalFile $lockPath 0 }
    $lease = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
    $statePath = Join-Path $root 'state.json'
    $state = @{ active = $null; previous = $null; highest = 0 }
    if ([IO.File]::Exists($statePath)) {
        $state = [Text.Encoding]::UTF8.GetString((Read-LocalFile $statePath 65536)) | ConvertFrom-Json -AsHashtable
        if ($state.highest -lt 1 -or -not $state.active) { throw 'Estado de release inválido.' }
        if ($Operation -ne 'Rollback') {
            $current = Read-Slot $state.active
            if ($current.sequence -gt $state.highest) { throw 'Sequência de release inconsistente.' }
        }
    }
    if ($Operation -eq 'Activate') {
        $candidate = Inspect-Package $PackageDirectory
        if ($candidate.sequence -le $state.highest) { throw 'Sequência de atualização já utilizada ou antiga.' }
        $target = Join-Path $root $candidate.id
        if (-not (Test-Path -LiteralPath $target)) {
            $stage = Join-Path $root ('staging-' + [Guid]::NewGuid().ToString('N'))
            $null = [IO.Directory]::CreateDirectory($stage)
            $names = @('manifest.json', 'manifest.sig', 'release.zip')
            if ($candidate.manifest.schema -eq 2) { $names += 'sbom.json' }
            foreach ($name in $names) {
                [IO.File]::Copy((Join-Path $PackageDirectory $name), (Join-Path $stage $name), $false)
            }
            $staged = Inspect-Package $stage
            if ($staged.id -cne $candidate.id) { throw 'Pacote alterado durante o staging.' }
            [IO.Directory]::Move($stage, $target)
        }
        $null = Read-Slot $candidate.id
        $state = @{ active = $candidate.id; previous = $state.active; highest = $candidate.sequence }
        Write-State $state
    } elseif ($Operation -eq 'Rollback') {
        if (-not $state.previous) { throw 'Não há release anterior registrada.' }
        $previous = Read-Slot $state.previous
        if ($previous.sequence -ge $state.highest -or $previous.id -eq $state.active) {
            throw 'Rollback não aponta para um release anterior.'
        }
        $state = @{ active = $state.previous; previous = $null; highest = $state.highest }
        Write-State $state
    }
    $state | ConvertTo-Json -Compress
} finally {
    if ($null -ne $lease) { $lease.Dispose() }
    $rsa.Dispose()
}
