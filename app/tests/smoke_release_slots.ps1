#requires -Version 7.4
param([Parameter(Mandatory)][string]$Root)
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot '../../scripts/release_slots.ps1'
$store = Join-Path $Root 'slots'
$null = [IO.Directory]::CreateDirectory($store)
$rsa = [Security.Cryptography.RSA]::Create(2048)
try {
    $pub = Join-Path $Root 'pub.bin'
    [IO.File]::WriteAllBytes($pub, $rsa.ExportParameters($false).Modulus)
    $pin = (Get-FileHash -LiteralPath $pub).Hash
    function Make-Package([int]$Seq) {
        $path = Join-Path $Root "pkg-$Seq"
        $null = [IO.Directory]::CreateDirectory($path)
        $zip = Join-Path $path 'release.zip'
        [IO.File]::WriteAllText($zip, "fixture-$Seq")
        $payload = @{ product='Creative AIx'; schema=1; sequence=$Seq; sha256=(Get-FileHash -LiteralPath $zip).Hash.ToLowerInvariant() }
        $body = [Text.Encoding]::UTF8.GetBytes(($payload | ConvertTo-Json -Compress))
        [IO.File]::WriteAllBytes((Join-Path $path 'manifest.json'), $body)
        [IO.File]::WriteAllBytes((Join-Path $path 'manifest.sig'),
            $rsa.SignData($body, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pss))
        $path
    }
    function Slots($Op, $Path) {
        & $script -Operation $Op -Store $store -PublicModulus $pub -TrustSha256 $pin -PackageDirectory $Path | ConvertFrom-Json
    }
    function Expect-Refused([scriptblock]$Block, [string]$Reason) {
        try { & $Block | Out-Null } catch {
            if ($_.Exception.Message -notmatch $Reason) { throw }
            return
        }
        throw 'A operação inválida foi aceita.'
    }
    $first = Make-Package 1
    $second = Make-Package 2
    $third = Make-Package 3
    $a = Slots Activate $first
    $b = Slots Activate $second
    if ($b.previous -ne $a.active -or $b.highest -ne 2) { throw 'Ativação incorreta.' }
    [IO.File]::AppendAllText((Join-Path $third 'release.zip'), 'modificado')
    Expect-Refused { Slots Activate $third } 'divergente'
    [IO.File]::AppendAllText((Join-Path $third 'manifest.json'), ' ')
    Expect-Refused { Slots Activate $third } 'Assinatura'
    [IO.File]::AppendAllText((Join-Path (Join-Path $store $b.active) 'release.zip'), 'release ativo corrompido')
    $rolled = Slots Rollback $null
    if ($rolled.active -ne $a.active -or $rolled.highest -ne 2) { throw 'Rollback incorreto.' }
    Expect-Refused { Slots Activate $second } 'antiga'
    [IO.File]::AppendAllText((Join-Path (Join-Path $store $a.active) 'release.zip'), 'modificado')
    Expect-Refused { Slots Status $null } 'divergente'
    'Autenticação, adulteração, rollback e sequência validados.'
} finally { $rsa.Dispose() }
