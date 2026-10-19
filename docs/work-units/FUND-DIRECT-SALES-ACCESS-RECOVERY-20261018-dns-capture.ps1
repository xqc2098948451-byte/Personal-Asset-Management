# Research-only ordinary Windows DNS queries. No resolver override or configuration edit.
$ErrorActionPreference = 'Stop'
$taskPrefix = 'FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018'
$taskBase = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot "$taskPrefix-baseline.json") | ConvertFrom-Json
$taskDestination = Join-Path $PSScriptRoot "$taskPrefix-resolve-dnsname-raw.json"
if (Test-Path -LiteralPath $taskDestination) { throw 'DO_NOT_REPEAT_CAPTURE' }
$taskDns = @()
foreach ($taskHost in $taskBase.target_official_hosts) {
    foreach ($taskType in @('A', 'AAAA')) {
        $taskRow = [ordered]@{host=$taskHost; query_type=$taskType; checked_at=[DateTimeOffset]::UtcNow.ToString('o'); records=@(); error=$null}
        try {
            $taskAnswers = @(Resolve-DnsName -Name $taskHost -Type $taskType -ErrorAction Stop)
            $taskRow.records = @($taskAnswers | Select-Object Name,Type,IPAddress,NameHost,TTL)
        } catch { $taskRow.error = $_.Exception.Message }
        $taskDns += [pscustomobject]$taskRow
    }
}
$taskDns | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 -LiteralPath $taskDestination
