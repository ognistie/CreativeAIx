#requires -Version 7.4
# Verifica assinatura de avaliação com chave pública fixada pelo operador; não cria nem persiste chaves.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$inputData = [Console]::In.ReadToEnd()
if ($inputData.Length -gt 100000) { throw 'Atestado excede o limite.' }
$value = $inputData | ConvertFrom-Json -AsHashtable
$body = [Convert]::FromBase64String($value.body)
$signature = [Convert]::FromBase64String($value.signature)
$modulus = [Convert]::FromBase64String($value.modulus)
if ($body.Length -gt 65536 -or $signature.Length -gt 1024 -or $modulus.Length -lt 256 -or $modulus.Length -gt 512) {
    throw 'Parâmetros de assinatura fora dos limites.'
}
$pin = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($modulus)).ToLowerInvariant()
if ($pin -cne $value.pin) { throw 'Autoridade de avaliação diferente da aprovada.' }
$rsa = [Security.Cryptography.RSA]::Create()
try {
    $parameters = [Security.Cryptography.RSAParameters]::new()
    $parameters.Modulus = $modulus
    $parameters.Exponent = [byte[]](1,0,1)
    $rsa.ImportParameters($parameters)
    if (-not $rsa.VerifyData($body, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256,
                            [Security.Cryptography.RSASignaturePadding]::Pss)) {
        throw 'Assinatura de avaliação inválida.'
    }
    '{"ok":true}'
} finally { $rsa.Dispose() }
