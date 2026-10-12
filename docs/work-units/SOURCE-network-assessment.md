# Public-source preflight — current assessment and retained DNS failures

## Current assessment — 2026-10-13

The user's later [CURRENT DECISION](../decisions/SOURCE-06-access-continuation-20261013.md)
marks the four bond-source hosts' DNS RESOLVED. Do not repeat standalone DNS
probes or modify Clash/DNS for them. SOURCE-06 remains NOT_VALIDATED due to
official-source access/evidence availability. Original 503/412/HTTP-downgrade
targets stay stopped; newly discovered anonymous official HTTPS documents on
already-authorized domains/pages may be assessed under unchanged PublicHTTP.
Normal per-request public-DNS/security verification remains mandatory.
Unchanged external 503/412 is an external-state block, not an implementation
root cause to brute-force three times. Failed attempts prove the checkpoint
unvalidated, not that the issuer publishes no data. All prior evidence is retained.

Independent frozen-DAG revalidation confirms 44 WUs and 100 matching direct
edges. WU-013/014/015/017/018 are independently eligible after completed WU-012;
SOURCE-06 is not a new predecessor of the other four. No additional non-source
WU currently has all predecessors complete. WU-030 remains completed;
production cleanup stays disabled and no SOURCE or release/deployment Gate is
inferred from tests, discovery, DNS or HTTP success.

The user enabled and reloaded DNS overrides. A fresh read-only check at
`2026-10-12T18:00:40.638284Z` resolved all ten supplied official hosts wholly to
public addresses. The original DNS block is resolved for those hosts. Every
actual `PublicHTTP` request still performs its own normal public-DNS check;
this result does not approve new hosts or constitute a source checkpoint PASS.

The initial failed request/DNS files listed below are preserved. Separate
post-restoration evidence is ignored in the owning worktrees; raw files are
private local evidence and are not published in Git.

| Scope | Actual post-restoration evidence | Remaining checkpoint gap |
| --- | --- | --- |
| SOURCE-01 / WU-013 | Anonymous official fund HTML; Morgan public week/month NAV XML; some official share-class/currency/disclosure PDF bodies with hashes and original dates | All six funds' permitted collection, exact units/calendars/disclosure cycles and repeated real collection remain unvalidated. Historical rows in one response do not prove repeated collection. |
| SOURCE-02 / WU-014 | CSRC terms, directory HTML and the linked 2026-06-30 product-index XLSX | Product rows do not provide share class, currency, benchmark or mainland OTC eligibility. Current complete coverage is unproven; name search and directory length cannot prove it. |
| SOURCE-03 / WU-015 | Seven actual anonymous access attempts; only Nasdaq/PBOC robots bodies succeeded | Reference-value/date/unit evidence is absent; access and use-permission gaps remain. T2 can be unavailable under the frozen contract. Conditional FX applicability is unknown, never inferred not applicable or rate 1. |
| SOURCE-05 / WU-017 | Five actual failed anonymous requests, retaining per-attempt DNS/TLS outcomes | ABC main site has non-public DNS; the public quote host passes DNS but default TLS rejects unsafe legacy renegotiation before HTTP. All eleven fields, sides, basis, face unit, quote date and stability are unvalidated. |
| SOURCE-06 / WU-018 | Initial eleven calls, then three newly discovered official HTTPS notice targets returned bounded HTML bodies: one directory plus three notices retained | Original ADBC 503/CDB 412/HTTP-404 redirect paths stay stopped. Partial issue terms do not yet establish official code binding, complete conventions, permission or five-category coverage. Successful exact status codes were not retained by the wrapper. |

SOURCE-01, SOURCE-02, SOURCE-03, SOURCE-05 and SOURCE-06 remain NOT_VALIDATED. There is
no business-source registry entry, accepted observation, business database,
source adapter implementation commit or release Gate PASS. The fund-code list
does not create holdings, quantities, balances or financial-account access.

### CSRC directory structure and redirect

The unchanged `PublicHTTP` fetched directory HTML
`b8aabe0a1545f229851f23e6ebe230db3ae8b588d9e0fe75a6eab5133824f590`
and a 1,062,379-byte XLSX
`0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`.
Its published cached cells contain 14,170 product rows. The four columns are
sequence, fund code, fund short name and establishment date. Formula cells were
not evaluated and external links were not followed; the workbook's own published
cached values were inspected separately. Forty-two name matches were discovery
candidates only, with no eligibility or complete-universe claim.

The official robots request returned a redirect to `http://www.csrc.gov.cn`.
The existing client rejected that redirect; no HTTP downgrade was followed and
no permission was inferred from it. New request records and structure checks are
under WU-014 `.venv/source02-public-dns-evidence` and
`.venv/source02-directory-structure-assessment.json`, separate from the initial
failed phase.

A new discovery-only request followed the directory's official breadcrumb to
`https://www.csrc.gov.cn/csrc/c101900/zfxxgk_zdgk.shtml`. Unchanged PublicHTTP
returned a 152,427-byte HTML body at `2026-10-12T19:11:42.946833Z`, SHA-256
`2c9bf220c5572c1ab9ef8bf57fc6fc4ffd26a72cb51284cb790750252b02dd30`.
A read-only transport observer independently retained HTTP 200 and the exact
HTTPS target, with no auth/cookie or redirect. This is a government-information
guide/container, not a newly verified product universe: bounded visible-text
and anchor inspection found no fund-directory date/qualification rows. No
script was executed, fund eligibility inferred or bulk collection licence
accepted. The new ignored evidence is WU-014
`.venv/source02-discovery-20261013`; old directory/request files are unchanged.

### Additional CDN host and bounded user authorization

The actual E Fund HTML links its public product-summary PDFs on
`cdn.efunds.com.cn`. The normal guard rejected the new host before HTTP because
it resolved to `198.18.0.22`; the original failure is retained under WU-013.
The user gave one bounded local-network authorization: append only this exact
host to the existing blacklist, preserve all entries and routing/security
settings, reload, and perform necessary DNS cache clearing and verification.

Read-only inspection confirmed the current profile's independent DNS override
is enabled and both readable YAML candidates have 20 existing blacklist entries.
The global `enable_dns_settings:false` alone cannot determine the current
profile's state; it must not be changed on that basis. The running SYSTEM service
uses a production control pipe, while the readable compiled YAML names the old
sidecar pipe. Its actual protected runtime directory and process command line
cannot be read with current permissions. The controller GET exposes only basic
runtime settings; PUT reapplies a complete configuration and PATCH does not
support DNS. Consequently the exact loaded YAML could not be bound safely.

The user's explicit safe-location stop condition was applied: no YAML, ACL,
controller binding, rules, proxy mode, TLS trust, SSRF rule or cache state was
modified, and no uncertain full-config reload was attempted. A manual exact-host
append/application/reload through the current owner's official UI was requested;
that request was subsequently completed by the user. Fresh normal resolution at
`2026-10-12T18:32:35.487681Z` returned eight wholly public addresses
`120.220.58.35` through `120.220.58.42`; evidence is WU-014
`.venv/efunds-cdn-after-user-manual-reload.json`. The CDN DNS hold is resolved;
subsequent actual requests used the original per-request guard. Other domains are outside
that one-host modification authorization.
This is a tool/permission limitation, not automatic approval-review rejection.

The CDN robots request actually returned HTTP 404. The two already-linked public
summaries then succeeded: 000307 at `2026-10-12T18:39:07.249185Z`, 837,470 bytes,
SHA-256 `bc5c9f6ee293cd4ddc0b16aed65cf2fe4121485c2a841c3be1e328dc1466fc9c`;
020602 at `2026-10-12T18:39:09.044621Z`, 862,912 bytes,
SHA-256 `c7cff21e0ca6b4eedef3208da14de2f3d52f42604cc6c568d6c9f540595b7553`.
Local PDF text/page inspection corroborated A-class/RMB and the stated target
ETF/benchmark: 000307 uses SGE Au99.99 closing-price return 95% plus after-tax
current-deposit rate 5%; 020602 uses CSI Dividend Low Volatility Index return 95%
plus after-tax current-deposit rate 5%. Their document compilation/distribution
dates are preserved; neither summary establishes a NAV disclosure deadline or
the market calendar. Public PDF access and robots 404 are not a collection
licence or SOURCE-01 PASS. Evidence is WU-013
`ops/local/.artifacts/wu-013/efunds-cdn-after-user-restore-20261013`.

A read-only Mihomo log observation did not capture a CDN connection event.
Actual DIRECT routing was therefore not independently verified. No agent route
or configuration change was made, and public DNS/PDF access must not be reported
as proof of a particular route.

### Exact public GET target assessment

The South fund's actual public HTML/JavaScript links an anonymous historical NAV
download with the fixed query `startDate=&endDate=&fundCode=016452`. Before the
supplement, WU-012 code rejected all queries. Independent read-only review found that frozen
MD-03/SEC-04 require reviewed anonymous GET and exact allowlisting but do not
prohibit every query. The separate ordinary implementation supplement
`24c05e0e5fc60137465be8d0b199146f2a8efd8b` passed independent review and was merged
as `1706784a26be910df90d0a51af2cfc8490149a32`. Fresh main original/new tests passed
92 cases; affected collector/security/dev-entrypoint tests passed 184 cases on
the sealed candidate. Complete literal request-target matching preserves the
original security and evidence boundaries. It is not a source substitution or
permission grant. SOURCE-01's actual response, NAV semantics, permission and
source checkpoint evidence remain separate requirements. See
[the supplement audit](WU-012-exact-public-query.md).

WU-013 then fast-forwarded cleanly to that reviewed main and made one bounded
anonymous exact-target request at `2026-10-12T18:57:27.789188Z`. The actual
HTTPX URL/raw target matched the reviewed literal byte-for-byte; fresh DNS was
wholly public. The response was HTTP 200,
`application/vnd.ms-excel;charset=UTF-8`, 97,280 bytes, fetched at
`2026-10-12T18:57:28.144209Z`, SHA-256
`ba43f551199d85be04379b295f0ab9cffc1ac166b234326a6be9244d3a06e5f9`.
It had no auth/cookie, no additional query parameters and no database/observation
registration. The original body and request/transport record are ignored under
WU-013 `ops/local/.artifacts/wu-013/southern-history-exact-query-after-reviewed-main-20261013`.
HTTP/MIME success does not establish file contents, NAV units/date, permission,
calendar, disclosure deadline or multiple actual collection cycles.
The file's eight-byte signature is OLE compound `d0cf11e0a1b11ae1`, consistent
with a legacy Excel `.xls` container. Existing own/bundled Python runtimes have
no installed read-only BIFF parser; the bundled documented artifact import API
supports XLSX, not a validated legacy import path. No dependency was installed,
macro/formula/external link executed or handwritten BIFF parser introduced.
South NAV rows/date/units/class/currency remain unparsed and pending; MIME or
container detection cannot substitute for field validation.

### Six-fund offline admission matrix

WU-013 independently continued with existing evidence only. The new ignored
`ops/local/.artifacts/wu-013/SOURCE01-admission-matrix-20261013-v2.md` and
`.json` map all six user-supplied funds across twelve fields each, preserving
original identifiers/names. Every corroborated fact binds its original body
SHA-256, physical PDF page or exact HTML/JSON/XML locator and dated document
version. Read-only offline validation checked all 32 unique original body
hashes and 35 preserved file hashes; the old request records, final addendum,
index and raw files remain unchanged. There were no new network requests,
dependencies, implementation edits, databases, observations, replay pins or
validation windows.

The 72 fields comprise 32 CORROBORATED dated facts, 34 PARTIAL, three UNKNOWN
and three UNPARSED fields; these assessment labels are not parser/source
admission. South's three NAV/date fields remain unparsed. Fund-specific
workday/open-day definitions are retained separately. Morgan 019172's
half-year/year-end disclosure uses two workdays, whereas 017641 uses two
valuation days; neither becomes a shared T+n/calendar rule. The saved Morgan
week/month XML addresses occur in a commented JavaScript section; the current
application references different, unrequested NAV endpoints. Accessible XML
and its five/fourteen historical rows do not prove an active current channel,
accepted parser semantics or multiple real collection cycles. CNY share-class
metadata does not prove that FX is irrelevant to the underlying assets.

Final JSON SHA-256:
`0f02b4bda06a5164d9e91b35b16d701333a8ba60481dd12beb2e4708e7744512`;
Markdown SHA-256:
`6b6f55a501097b1984ff2f567f795e3b771a1b6af07125b5639cbe9f9ae1908d`.
Owning source HEAD is `1706784a26be910df90d0a51af2cfc8490149a32`, tracked clean;
`validate-admission-matrix-20261013-v2.log` / `.exit` record offline checks,
exit 0. The initial builder's cross-page PDF-text assertion failed before any
source action; its log remains, followed by a corrected page-specific check.
Permission, complete current calendars/metadata and actual disclosure/collection
cycles remain unclosed. SOURCE-01 is NOT_VALIDATED and WU-013 remains incomplete.

### Bond issuer DNS restoration and actual access

WU-018 now has the user's six identifiers: 250420, 230407, 250220, 269953,
2604106 and 260016. The original `.20220 / 25国开20` and
`260010 / 26附息国债16` conflicts were preserved and explicitly clarified by
the user as `250220 / 25国开20` and `260016 / 26附息国债16`; there is no silent
correction or creation of holdings. An isolated same-instrument official-source
assessment has started. No convention, face value, schedule or eligibility is
invented, and five frozen categories are not declared covered from a three-type
user list.

The user appended only the four exact issuer domains to the current DNS
blacklist and applied/reloaded it. The first recheck at
`2026-10-12T18:43:32.071750Z` still resolved all four to `198.18.x.x`; that
negative evidence remains in `source06-after-user-dns-reload.json`. A separate
later check at `2026-10-12T18:45:41.083349Z` resolved all four wholly publicly:
ADBC `120.221.107.180`/`120.221.97.174`, CDB `117.128.46.3`, MOF/treasury
`112.17.51.156`/`112.48.136.151`. Both JSON files are ignored under WU-018
`backend/.venv-current`; the change's timing is recorded without assuming why
the first check failed. No agent configuration or cache write was made.

Post-restoration actual robots attempts at `2026-10-12T18:47:15Z` through
`18:47:18Z` gave ADBC 503, CDB 404, MOF 404 and a guard-rejected treasury redirect.
No redirect was followed or TLS setting weakened. Limited public terms
discovery then gave CDB HTTPS home 412 at `18:48:11Z` and MOF's known public
notification directory accepted body at `18:48:12Z`. Its exact successful HTTP
status was not retained; the old helper's constant `200` is corrected below.
The latter is the only successful
body among ten total calls including the initial four DNS refusals:
20,657 bytes, SHA-256
`184901af7db4d877312225c9933408fa507aaa53ae79d450f5121b32322196c3`.
Its notification links are leads only; no HTTP downgrade, alternate anti-bot
headers/cookies, contract request or source substitution followed the failures.
Footer copyright/attribution text does not close collection permission.

The final ignored records are WU-018
`backend/.venv-current/source06-assessment/phase-02-public-dns/ASSESSMENT-PHASE02.md`,
`requests.jsonl` and `evidence-hashes.json`. No complete six-bond announcement,
schedule, day-count variant, calendar, settlement, compounding or ex-coupon
contract has been accepted. Existing 20 boundary tests passed (0.22s), but that
is not a SOURCE-06 pass. ADBC/CDB/treasury affected access stays stopped; MOF's
partial directory success does not approve an adapter or complete coverage.

The first treasury redirect record omitted status/Location. A separately
bounded diagnostic repeated only its original HTTPS robots target once, at
`2026-10-12T18:58:01Z`, retaining the unchanged default TLS/UA and per-request
public-DNS guard. It observed HTTP 302 with
`Location: http://www.mof.gov.cn/404.htm` and HTTP Date
`Mon, 12 Oct 2026 18:58:01 GMT`; the original redirect refusal remained active.
There was one transport call, no follow-up and no diagnostic body read. Root
review found no legitimate contract continuation in that HTTP/404 target;
it was not followed. Through those first three phases there were eleven
cumulative calls, one successful directory body and zero full contracts.
The separate evidence is WU-018
`backend/.venv-current/source06-assessment/phase-03-redirect-diagnostic/diagnostic.json`.
The diagnostic's initial helper import-path error occurred before DNS/network,
was preserved separately, and was corrected only in the ignored helper. It is
not a second network attempt or hidden source success.

### New official HTTPS documents under the current decision

Three different notice paths on the same already-authorized treasury host were
discovered from the retained official directory and bounded official-domain
search metadata. The HTTPS targets were directly assessed once each under
unchanged PublicHTTP, rather than following the original HTTP links or repeating
the blocked robots/home targets. Search metadata remains discovery only; the
following facts bind actual locally retained bodies.

| New path on `https://zwgls.mof.gov.cn` | Fetched UTC on 2026-10-12 | Bytes / SHA-256 |
| --- | --- | --- |
| `/ywgg/202608/t20260819_3995798.htm` — 2026 fifty-third discount issue notice | 19:10:36.048063Z | 19,711 / `651d7756a306971b4df20282997c53adbab525e69e9e0a84c78858ea17b2768f` |
| `/ywgg/202608/t20260807_3995082.htm` — 2026 sixteenth coupon issue notice | 19:11:26.171015Z | 17,613 / `8ead5dc5f86c2038899b9d969c9d90c9f9d5ef9823936f9597d405184d08d5a3` |
| `/ywgg/202608/t20260814_3995472.htm` — issue-result announcement 134 | 19:11:34.397528Z | 16,205 / `17c9efbb6bbc91e0049384ae9f41b0c826ba806eb4918bbd574012a95bb5f995` |

All three returned accepted bounded `text/html` bodies through the normal TLS,
public-address, MIME, size and host-budget checks, with one attempt per target.
There was no standalone DNS/configuration action, credential, alternate
fingerprint, HTTP downgrade or different source class. Cumulative requests are
now fourteen; retained successful bodies are one directory and three notices.
Exact successful status codes and HTTP Date were not retained by this helper.

The actual issue paragraphs provide some tenor/accrual/coupon-frequency/payment
dates; the result notice distinguishes the final coupon from the original
auction-pending plan. Signature date, published date and fetched date are
separate. None of the three raw documents displays the user codes `269953` or
`260016`, so official code-to-issue binding remains pending. Tenor is not a
day-count convention; coupon frequency is not compounding; holiday postponement
is not a complete named calendar or settlement rule. Face/per-unit, explicit
currency, precise conventions and the complete calculation schedule remain
unverified. No normalized contract revision or calculation was published.

Limited ADBC/CDB metadata discovery yielded no qualified matching new document
in this assessment. Older CDB notices for other issues were excluded and not
requested. This is a bounded discovery outcome, not proof that matching
documents do not exist. Five-category coverage, long-term collector permission
and SOURCE-06 remain unvalidated. New evidence is ignored under WU-018
`backend/.venv-current/source06-assessment/phase-04-new-official-documents`.

### Successful-status provenance correction

Read-only review found that the phase02 MOF-directory helper and phase04 notice
helper wrote a constant `status=200` after PublicHTTP returned successfully.
The original wrapper returns bounded body/MIME/fetched-at but does not expose
exact successful status; its `raise_for_status` only establishes accepted 2xx.
Those script constants and prior 200 descriptions are therefore not actual
status observations. The bodies, hashes, byte counts and fetch times remain
valid; exact successful status and HTTP Date are explicitly unknown.
Original request/log/script/assessment bytes stay unchanged, with a separate
ignored correction addendum at WU-018
`backend/.venv-current/source06-assessment/status-provenance-correction.md`
and `.json` (JSON SHA-256
`0523536d75c35e9c08c2b1f9356701d886a69ed0acdce90fb0878e375e78e646`).
No repeat network request is made to fill this gap.
The phase03 independently observed 302 and the new CSRC guide/South query
transport-observed 200 statuses are unaffected. This is an ordinary evidence
metadata correction, not a source-checkpoint PASS or a security change.

Source failures stop
the affected implementation commits/dependencies as required by the frozen
local acceptance plan. Production cleanup and deployment remain disabled.

## Retained initial failed phase (historical, before restoration)

Date: 2026-10-13 (Asia/Shanghai). Implementation base:
`4e391ec4752623200dbe9bd847c4ec8801dc14eb`.

Status: SOURCE-01 / SOURCE-02 NOT_VALIDATED; affected real-source work STOPPED.
This is a local access assessment, not a source checkpoint PASS, source registry
approval, or evidence that an official website lacks the required data.

## Observed boundary

WU-014 used the reviewed `PublicHTTP` boundary for four anonymous CSRC paths:
the public terms page, robots.txt, public fund directory page, and the directory's
public XLSX link dated 2026-06-30. All four records have `access_success=false`
and `ValueError: Source DNS is not wholly public.` The guard rejected resolution
before an HTTP connection/body. The assessment script exited 0 because it
recorded the failures; that process result is not SOURCE-02 success.

Separate read-only socket resolution returned the following local results:

| Official host | Observed address | `ipaddress.is_global` |
| --- | --- | --- |
| www.csrc.gov.cn | 198.18.0.87 | false |
| www.efunds.com.cn | 198.18.0.88 | false |
| www.nffund.com | 198.18.0.86 | false |
| www.fullgoal.com.cn | 198.18.0.89 | false |
| www.cifm.com | 198.18.0.80 | false |
| ewealth.abchina.com | 198.18.0.85 | false |
| www.spglobal.com | 198.18.0.91 | false |
| indexes.nasdaq.com | 198.18.0.92 | false |
| www.chinamoney.com.cn | 198.18.0.93 | false |
| www.pbc.gov.cn | 198.18.0.94 | false |

[IANA's IPv4 special-purpose registry](https://www.iana.org/assignments/iana-ipv4-special-registry/)
classifies 198.18.0.0/15 as Benchmarking, with Globally Reachable false.
The frozen [SEC-04](../architecture/09-security.md#sec-04) requires public
collectors to prevent SSRF/local-network access. The user's standing execution
authorization sections 6.3/6.5 prohibit lowering security or changing the trust
or exposure boundary to proceed. No DNS/hosts/proxy/CA configuration was changed;
no non-public address was allowed, alternate DNS used, or guard bypassed.

## Retained evidence and actual scope

WU-014 tree: `D:/Asset Manage/Personal-Asset-Management-wu-014`.
All access evidence is local and ignored; no raw response body, database,
observation, replay pin, collector implementation, migration, or SOURCE PASS
was produced. SHA-256 values identify the retained assessment files:

| File under WU-014 | SHA-256 |
| --- | --- |
| `.venv/source02_preflight.py` | fd4b97f0a481133d1ee6285f90bcaf2c21a778e6bb16b50aec2c8170111656c7 |
| `.venv/source02-evidence/requests.json` | 137d46cda4e19e21d922af448ac22d10daba094eb44b138a770599b68080b2bc |
| `.venv/official-dns-assessment.json` | 3c56171aeafc480a3fedbddc4907f1008607afb827e133291324aba15f00bf70 |
| `.venv/reference-source-dns-assessment.json` | 28b7c8a4cce7376fe5338ab90fc93dd022657708b99d685e98dae50ce8111f5c |

The Python-written UTF-8 request JSON preserves the exact Unicode XLSX path.
The original PowerShell redirected console log has display encoding damage and
remains retained; it is not substituted for successful access evidence.

WU-013 tree: `D:/Asset Manage/Personal-Asset-Management-wu-013`.
Its ignored `ops/local/.artifacts/wu-013/SOURCE01-assessment.md` keeps the six
user-supplied codes/classes, official identity references, document dates, and
explicit pending fields. Web-tool metadata is preparation, not collector raw
body evidence. Raw hashes, disclosure-cycle checks, permission review and
SOURCE-01 remain pending. The author made no collector/DNS/HTTP requests,
business database, source registry or implementation commit. In particular,
the exact legal name/currency corroboration for 021707 remains pending.

Both source worktrees remain on the stated base with clean tracked trees.
Their own Python 3.13.16 environments completed binary-only, hash-locked
dependency installation; runtime setup is not a source checkpoint.

The user's complete input scope is retained: 016452 A, 000307 A, 020602 A,
021707 A, 019172 RMB A, and 017641 RMB A. No personal holdings, amounts,
quantities or financial-account credentials were created from this list.

## Continuation conditions

WU-013/014 have started isolated preflight only; real-source work is stopped.
WU-015/017/018 remain technically eligible but not started, with affected
source access pending. Dependent WUs are not started without their frozen
predecessors/checkpoints. Independent WU-030 work can continue.

The user was asked to restore real public DNS through their own network/proxy
configuration. Their reply requested the official domain list, which was
provided. This is not notification that the network is restored. Resume only
after an external-state change is reported and fresh resolution is wholly
public, followed by the normal anonymous access, terms, identity, date/unit,
coverage, evidence and protection checks. No cached snippet, fixture or local
network failure can substitute for those checks.

Production cleanup stays disabled; release/source/deployment Gates remain
unclaimed. This record changes no frozen baseline, retention rule or security
contract.
