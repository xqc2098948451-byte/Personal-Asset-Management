# Read-only route context captured once. No DNS lookup, connection or configuration mutation.
$ErrorActionPreference = 'Stop'
$contextPath = Join-Path $PSScriptRoot 'FUND-OFFICIAL-SITE-ACCESS-PATH-20261018-route-context.json'
if (Test-Path -LiteralPath $contextPath) { throw 'Route context already captured; do not overwrite original observation.' }
$routeContext=[ordered]@{checked_at=[DateTimeOffset]::UtcNow.ToString('o');read_only=$true;route_observations=@()}
foreach ($remoteAddress in @('1.1.1.1','8.8.8.8','198.18.0.42')) {
    try {
        $selectedRoute=@(Find-NetRoute -RemoteIPAddress $remoteAddress -ErrorAction Stop | Select-Object IPAddress,InterfaceAlias,InterfaceIndex,DestinationPrefix,NextHop,RouteMetric)
        $routeContext.route_observations += [pscustomobject]@{remote_address=$remoteAddress;records=$selectedRoute;error=$null}
    } catch {
        $routeContext.route_observations += [pscustomobject]@{remote_address=$remoteAddress;records=@();error=$_.Exception.Message}
    }
}
[IO.File]::WriteAllText($contextPath, (($routeContext | ConvertTo-Json -Depth 15)+"`n"), [Text.UTF8Encoding]::new($false))
