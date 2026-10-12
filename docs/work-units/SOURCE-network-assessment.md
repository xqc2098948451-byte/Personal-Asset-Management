# Public-source preflight — local DNS boundary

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
