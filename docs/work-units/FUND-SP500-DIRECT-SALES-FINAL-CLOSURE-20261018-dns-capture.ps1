param([ValidateSet('A','B')][string]$Stage='A')
$ErrorActionPreference='Stop'
$taskPrefix=if ($Stage -eq 'A') {'FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'} else {'FUND-NASDAQ100-RESIDUAL-REVIEW-20261018'}
$taskBase=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "$taskPrefix-baseline.json") | ConvertFrom-Json
$taskDest=Join-Path $PSScriptRoot "$taskPrefix-resolve-dnsname-raw.json"
if (Test-Path -LiteralPath $taskDest) {throw 'DO_NOT_REPEAT_CAPTURE'}
$taskDns=@()
foreach ($taskHost in $taskBase.target_official_hosts) {
  foreach ($taskType in @('A','AAAA')) {
    $taskRow=[ordered]@{host=$taskHost;query_type=$taskType;checked_at=[DateTimeOffset]::UtcNow.ToString('o');records=@();error=$null}
    try {$taskRow.records=@(Resolve-DnsName -Name $taskHost -Type $taskType -ErrorAction Stop | Select-Object Name,Type,IPAddress,NameHost,TTL)} catch {$taskRow.error=$_.Exception.Message}
    $taskDns += [pscustomobject]$taskRow
  }
}
$taskDns | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 -LiteralPath $taskDest
