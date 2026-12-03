#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Provision','ProbeEvaluator','ProbeAuthor')][string]$Operation,
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$AuthorSid,
    [Parameter(Mandatory)][string]$EvaluatorSid
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not $IsWindows) { throw 'O isolamento usa ACLs NTFS no Windows.' }
$author = [Security.Principal.SecurityIdentifier]::new($AuthorSid)
$evaluator = [Security.Principal.SecurityIdentifier]::new($EvaluatorSid)
if ($author -eq $evaluator -or -not $author.IsAccountSid() -or -not $evaluator.IsAccountSid()) {
    throw 'Use duas identidades de conta distintas.'
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Use processos sem elevação para validar a fronteira.'
}
$here = $identity.User
$rootPath = [IO.Path]::GetFullPath($Root)
if ($rootPath.StartsWith('\\')) { throw 'Use armazenamento NTFS local.' }
$marker = Join-Path $rootPath '.holdout-boundary'
$payload = 'creative-aix-holdout-acl-v1'
if ($Operation -eq 'ProbeAuthor') {
    if ($here -ne $author) { throw 'A sondagem requer a identidade autora.' }
    $readDenied = $false
    $writeDenied = $false
    try { $null = [IO.File]::ReadAllText($marker) }
    catch [UnauthorizedAccessException] { $readDenied = $true }
    try {
        $stream = [IO.File]::Open($marker, 'Open', 'Write', 'ReadWrite')
        $stream.Dispose()
    } catch [UnauthorizedAccessException] { $writeDenied = $true }
    if (-not ($readDenied -and $writeDenied)) {
        throw 'O autor obteve acesso de leitura ou escrita ao marcador.'
    }
    '{"role":"author","read_denied":true,"write_denied":true}'
    return
}
if ($here -ne $evaluator) { throw 'Execute a operação com a identidade avaliadora.' }
if ($Operation -eq 'Provision') {
    if (Test-Path -LiteralPath $rootPath) { throw 'Escolha um diretório dedicado ainda inexistente.' }
    $parent = [IO.DirectoryInfo]::new([IO.Path]::GetDirectoryName($rootPath))
    if (-not $parent.Exists) { throw 'A pasta pai de confiança deve existir.' }
    for ($p = $parent; $null -ne $p; $p = $p.Parent) {
        if ($p.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Diretório redirecionado.' }
    }
    $inheritance = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $acl = [Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner($evaluator)
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        $evaluator, 'FullControl', $inheritance, 'None', 'Allow'))
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        $author, 'FullControl', $inheritance, 'None', 'Deny'))
    # Cria a pasta já protegida antes de gravar qualquer conteúdo reservado.
    $null = [System.IO.FileSystemAclExtensions]::Create([IO.DirectoryInfo]::new($rootPath), $acl)
    [IO.File]::WriteAllText($marker, $payload, [Text.Encoding]::UTF8)
}
$item = Get-Item -LiteralPath $rootPath
if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Diretório redirecionado.' }
$current = Get-Acl -LiteralPath $rootPath
$rules = $current.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
if (-not $current.AreAccessRulesProtected -or $current.GetOwner([Security.Principal.SecurityIdentifier]) -ne $evaluator -or
    $rules.Count -ne 2 -or
    -not ($rules | Where-Object { $_.IdentityReference -eq $author -and $_.AccessControlType -eq 'Deny' -and
                               $_.FileSystemRights -eq 'FullControl' -and -not $_.IsInherited }) -or
    -not ($rules | Where-Object { $_.IdentityReference -eq $evaluator -and $_.AccessControlType -eq 'Allow' -and
                               $_.FileSystemRights -eq 'FullControl' -and -not $_.IsInherited }) -or
    [IO.File]::ReadAllText($marker) -cne $payload) { throw 'Fronteira do avaliador divergente.' }
'{"role":"evaluator","read_ok":true,"acl_protected":true}'
