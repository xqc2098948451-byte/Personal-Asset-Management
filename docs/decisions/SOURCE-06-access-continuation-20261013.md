# SOURCE-06 access and continuation decision

Received: 2026-10-13 (Asia/Shanghai). Authority: the user's CURRENT DECISION
in the current standing-execution session. This is an execution-boundary and
status record, not a BCR, ACR, IPCR, new WU or source-checkpoint approval.

## User decision, preserved

1. Treat the DNS problem as RESOLVED.
   Do not keep retrying or modifying Clash/DNS for these four bond-source hosts.

2. SOURCE-06 remains NOT_VALIDATED.
   The blocker is now official-source access / evidence availability:
   - ADBC: HTTP 503
   - CDB: HTTP 412
   - treasury/MOF path: HTTP/404 downgrade redirect or 404
   No SSRF/TLS/redirect/security bypass is authorized.

3. Do not:
   - weaken PublicHTTP/SSRF checks;
   - follow HTTPS -> HTTP downgrade redirects;
   - spoof cookies/login/session;
   - add anti-bot bypass logic;
   - rotate fake browser fingerprints merely to defeat 412/503;
   - substitute an unofficial source and call SOURCE-06 passed;
   - invent bond conventions/contracts from market convention assumptions.

4. WU-018 remains incomplete where SOURCE-06 evidence is required.
   Any WU whose frozen predecessor/checkpoint requires SOURCE-06 stays blocked.

5. Continue all independently eligible work whose frozen dependencies are satisfied.
   WU-030 is already merged and may be treated as completed.
   Do not stop the entire implementation program because SOURCE-06 is blocked.

6. If an official, anonymous, HTTPS-accessible document or endpoint is discovered
   through the already-authorized official domains/pages, it may be assessed
   normally under the existing PublicHTTP/security boundary.
   Discovery is allowed; security circumvention is not.

7. If completing WU-018 would require:
   - a different source class,
   - an unofficial source,
   - authenticated access,
   - paid access,
   - a relaxed security contract,
   - or a change to the frozen source/checkpoint requirements,
   STOP and report it as an architecture/plan boundary rather than silently changing scope.

8. Preserve current evidence exactly.
   Failed source attempts are evidence of NOT_VALIDATED, not evidence that the issuer
   does not publish the data.

9. Production cleanup remains disabled.
   Release/source/deployment Gates remain unclaimed.
   Gate status must not be inferred from unit/browser/backend test success.

10. Continue-by-default rule remains active:
    ordinary bugs/review findings are fixed and execution continues;
    stop only at a material frozen boundary or after the same root cause fails 3 times.
    Repeated 503/412 from an unchanged external source is an external-state block,
    not three implementation failures to brute-force.

## Application to current authority

The resolved four hosts are `www.adbc.com.cn`, `www.cdb.com.cn`,
`www.mof.gov.cn` and `zwgls.mof.gov.cn`. No standalone DNS recheck or Clash/DNS
modification is required. The unchanged PublicHTTP public-address check remains
mandatory for each newly reviewed request; it is not a configuration retry.
Old failed paths are not retried to manufacture success. New exact official
HTTPS document targets may be discovered and assessed without changing the
source class, trust or frozen contract. No HTTP downgrade is followed.

Main at receipt is `4520e296e92b38078050fb178bc675e8491232c2`.
The frozen DAG, Mermaid and WU contracts independently agree on 44 nodes and
100 direct edges, with no cycle. Sixteen WUs are complete: WU-001 through
WU-012, WU-019, WU-028, WU-029 and WU-030. The only unfinished WUs whose direct
technical predecessors are all complete are WU-013, WU-014, WU-015, WU-017 and
WU-018. Each depends on WU-012, not on WU-018; their checkpoint gaps must be
handled independently. There is presently no additional non-source WU with all
predecessors complete. This is the existing DAG, not a newly imposed restriction.

| Eligible WU | Checkpoint and current evidence gap |
| --- | --- |
| WU-013 | SOURCE-01: six-fund exact identity/NAV/date/unit, per-fund calendars/disclosure rules, permission and multiple actual collection cycles; South legacy XLS fields remain unparsed |
| WU-014 | SOURCE-02: separate complete S&P 500/Nasdaq 100 mainland OTC universes, eligibility/share-class/currency/benchmark and current coverage; product names alone are insufficient |
| WU-015 | SOURCE-03: reference identity/variant/date/unit/permission and conditional FX applicability/reliability; T2 may be explicitly unavailable under the frozen contract, without a new mandatory T2-success gate |
| WU-017 | SOURCE-05: unchanged legacy TLS/access boundary plus eleven quote fields, sides/basis/face unit/date and real cycles; no TLS relaxation or source substitution |
| WU-018 | SOURCE-06: same-instrument official contracts, precise conventions and five-category coverage; new lawful HTTPS discovery is permitted while unsupported fields remain unavailable |

WU-016 waits for WU-013/014. WU-020 waits for all its source predecessors
WU-013 through WU-018 and WU-019. The later publication, API and business-page
chain retains its frozen dependencies. Completed WU-030 does not itself satisfy
the missing read APIs for WU-032 through WU-035. A SOURCE-06 stop is never
propagated to an otherwise independent WU as an invented dependency.

All original request records, body bytes, failed-phase manifests and reviewed
implementation history are retained. Discovery leads, directory metadata,
individual successful responses and this decision cannot produce SOURCE PASS,
WU completion or a release/deployment Gate. Frozen baselines, DAG, manifests,
retention policy and the separate Gate8/Gate9 authority remain unchanged.
