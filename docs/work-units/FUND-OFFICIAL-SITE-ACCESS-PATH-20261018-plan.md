# Official site access path diagnostic plan

Spec: FUND-OFFICIAL-SITE-ACCESS-PATH-20261018-instruction.txt.
Goal: explain saved address preflight rejections using current ordinary DNS observations, then revalidate only admitted official hosts within the explicit budget.
Architecture: immutable historical input extraction; one bounded DNS capture; guarded ordinary GET only for admitted hosts; offline tables, validation, fresh independent review and local commit.
Tech stack: Python standard library ipaddress/csv/json/socket, Windows Resolve-DnsName, existing verified HTTP client if admitted.

## Constraints and rulings

- Base 8de5a7f58e20e109cfad69d21d626c41c01bca3e, business base f9528b1909f5771b1e3a529dc217c7b5a53b1ac7. Fetched origin/main matches expected f8755c497314995171a86ea1c009ebcef819b83c.
- Read-only environment observations; no DNS/hosts/network/security configuration writes, proxies, VPN, direct IP, resolver pinning, login or bypass.
- Ruling: execute the user's supplied procedure inline without a separate plan approval gate; the explicit instruction already authorizes execution and one fresh final reviewer.
- Ruling: CSV machine artifacts retain the prior research schema and exact share codes as strings; no XLSX conversion or unrelated workbook outputs.
- Ruling: only hosts extracted from historical NON_PUBLIC_DNS rejections are DNS targets. Other managers/shares retain explicitly labelled historical evidence where no current host is admitted; historical accessibility is never presented as a current successful fetch.
- DNS budget: six logical A/AAAA calls per extracted host (system, 1.1.1.1, 8.8.8.8) plus one standard-stack getaddrinfo observation per host. Actual DNS wire packet count is not observable from these APIs. No fallback to DoH or more resolvers.
- HTTP budget: at most two already known official URLs per admitted host, one initial GET each, one extra retry only for temporary 5xx/timeout. Redirects are recorded without following. Every preflight and actual request logged; rejected preflights are not HTTP requests.
- A standard-stack DNS answer containing any non-global address fails closed before HTTP. Public-recursive answers are diagnostic only and never supplied to the HTTP transport.
- Business changes require exact current official direct-sales evidence under existing Phase B/BCR-002 rules; otherwise preserve every R3 artifact and all 79 business rows.

## Tasks

- [x] 1. Pin the required diagnostic JSON/four CSVs and R3 unresolved/results, extract nine historical events, six hosts and affected shares, compare JSON/CSV mappings and select existing paths.
- [x] 2. Capture raw A/AAAA DNS results including errors/TTL for system and two public resolvers, standard-stack answers, and minimal read-only environment context. Classify all returned addresses with ipaddress, replay historical HTTP reachability, derive admission without overrides.
- [x] 3. Run only admitted-host bounded GETs; save raw bodies/hashes and semantic evaluation. If none admitted, write explicit zero-request manifest and retain current/historical distinctions in all 24 share rows.
- [x] 4. Build required JSON/Markdown/CSV tables, source pins, offline verifier and hash freeze. Validate classification edge cases, request budget, all source pins and unchanged upstream/runtime paths.
- [ ] 5. Obtain a fresh independent review of raw observations, source mappings, security boundaries and business decision. Correct findings, freeze final hashes, locally commit only this work unit; no push/merge.

## Review focus

- IPv4-mapped IPv6 must not disguise a private mapped address; multicast must be rejected even where ipaddress.is_global is true.
- A public resolver transport timeout is not a host NXDOMAIN; differing CDN public IPs alone are not a failure.
- All observed nonpublic answers from explicit public-server queries do not prove the replies came unmodified from that provider (no authenticated DNS transport was requested).
- Historical 200/3xx/security responses establish only historical HTTP reachability and do not close current status.
- A share may have both a current environment blocker on one host and historical accessible content on another; preserve secondary observations and use a documented primary-reason priority.
