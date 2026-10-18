$ErrorActionPreference = 'Stop'
$prefix = 'FUND-OFFICIAL-SITE-ACCESS-PATH-20261018'
$source = Get-Content -LiteralPath (Join-Path $PSScriptRoot "$prefix-source-manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$outputPath = Join-Path $PSScriptRoot "$prefix-dns-raw.json"
if (Test-Path -LiteralPath $outputPath) { throw 'DNS capture already exists; do not repeat live queries.' }
$observations = @()
foreach ($targetHost in $source.non_public_dns_hosts) {
    foreach ($resolver in @('SYSTEM', '1.1.1.1', '8.8.8.8')) {
        foreach ($recordType in @('A', 'AAAA')) {
            $started = [DateTimeOffset]::UtcNow.ToString('o')
            $entry = [ordered]@{host=$targetHost;resolver=$resolver;query_type=$recordType;checked_at=$started;finished_at=$null;records=@();error=$null;options=@('DnsOnly','NoHostsFile','QuickTimeout');reply_provenance='UNAUTHENTICATED_DNS_QUERY_SERVER_REQUESTED_NOT_SERVER_ORIGIN_PROVEN'}
            try {
                $queryArgs = @{Name=$targetHost;Type=$recordType;DnsOnly=$true;NoHostsFile=$true;QuickTimeout=$true;ErrorAction='Stop'}
                if ($resolver -ne 'SYSTEM') { $queryArgs.Server = $resolver }
                $answer = @(Resolve-DnsName @queryArgs)
                $entry.records = @($answer | Select-Object Name,Type,TTL,Section,IPAddress,NameHost)
            } catch {
                $entry.error = [ordered]@{exception_type=$_.Exception.GetType().FullName;message=$_.Exception.Message;fully_qualified_error_id=$_.FullyQualifiedErrorId;category=[string]$_.CategoryInfo}
            }
            $entry.finished_at = [DateTimeOffset]::UtcNow.ToString('o')
            $observations += [pscustomobject]$entry
            $addresses = @($entry.records | Where-Object { $_.IPAddress } | ForEach-Object { $_.IPAddress }) -join ','
            Write-Output "$targetHost $resolver $recordType $addresses error=$($null -ne $entry.error)"
        }
    }
}
$context = [ordered]@{checked_at=[DateTimeOffset]::UtcNow.ToString('o');dns_servers=@();matching_hosts_entries=@();context_errors=@();proxy_environment_variables_present=@()}
try { $context.dns_servers = @(Get-DnsClientServerAddress | Where-Object { $_.ServerAddresses.Count -gt 0 } | Select-Object InterfaceAlias,InterfaceIndex,AddressFamily,ServerAddresses) } catch { $context.context_errors += $_.Exception.Message }
try {
    $hostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
    $context.hosts_file_sha256 = (Get-FileHash -LiteralPath $hostsPath -Algorithm SHA256).Hash.ToLower()
    foreach ($hostsLine in (Get-Content -LiteralPath $hostsPath)) {
        $activeLine = ($hostsLine -split '#',2)[0].Trim()
        if ($activeLine) {
            $tokens = $activeLine -split '\s+'
            if (@($tokens | Select-Object -Skip 1 | Where-Object { $_ -in $source.non_public_dns_hosts }).Count -gt 0) { $context.matching_hosts_entries += $activeLine }
        }
    }
} catch { $context.context_errors += $_.Exception.Message }
# Presence only, never save values/credentials. The HTTP client will use trust_env=False.
$context.proxy_environment_variables_present = @('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy' | Where-Object { [Environment]::GetEnvironmentVariable($_) })
$result = [ordered]@{tool='Windows Resolve-DnsName';logical_query_calls=$observations.Count;wire_query_count='NOT_OBSERVABLE';records=$observations;environment_context=$context}
$json = $result | ConvertTo-Json -Depth 20
[IO.File]::WriteAllText($outputPath, $json + "`n", [Text.UTF8Encoding]::new($false))
