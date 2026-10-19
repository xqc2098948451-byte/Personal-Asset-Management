$ErrorActionPreference='Stop'
$taskPrefix='FUND-SP500-DIRECT-SALES-EVIDENCE-CORRECTION-20261018'
$taskBase=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "$taskPrefix-baseline.json") | ConvertFrom-Json
$taskDest=Join-Path $PSScriptRoot "$taskPrefix-resolve-dnsname-raw.json"
if (Test-Path -LiteralPath $taskDest) {throw 'DO_NOT_REPEAT_CAPTURE'}
$taskDns=@()
foreach ($taskHost in $taskBase.target_official_hosts) {
  if ($taskHost -notin @('cdn-thweb.tianhongjijin.com.cn','www.thfund.com.cn')) {throw 'OUT_OF_SCOPE_HOST'}
  foreach ($taskType in @('A','AAAA')) {
    $taskRow=[ordered]@{host=$taskHost;query_type=$taskType;checked_at=[DateTimeOffset]::UtcNow.ToString('o');records=@();error=$null}
    try {$taskRow.records=@(Resolve-DnsName -Name $taskHost -Type $taskType -ErrorAction Stop | Select-Object Name,Type,IPAddress,NameHost,TTL)} catch {$taskRow.error=$_.Exception.Message}
    $taskDns += [pscustomobject]$taskRow
  }
}
$taskDns | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 -LiteralPath $taskDest
