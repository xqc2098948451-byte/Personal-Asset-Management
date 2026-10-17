"""One bounded serial official-public capture. Research only; never a runtime adapter."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import httpx

D = Path(__file__).resolve().parent
E = D / "evidence" / "FUND-OFFICIAL-SOURCE-CHANNEL-20261017"
TARGETS = [
    ("SP500_REFERENCE", "https://www.spglobal.com/spdji/en/indices/equity/sp-500/"),
    ("NASDAQ100_REFERENCE", "https://indexes.nasdaq.com/Index/Overview/NDX"),
    ("FX_REFERENCE", "https://www.chinamoney.com.cn/chinese/bkccpr/"),
    ("SOUTH_016452_EXISTING_NAV", "https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452"),
    ("MORGAN_EXISTING_NAV_XML", "https://www.cifm.com/images/week/net_value_week.xml"),
    ("EID_000834_EXISTING_REPORT", "http://eid.csrc.gov.cn/xbrl/REPORT/HTML/2026/FB020010/CN_50090000_000834_FB020010_20260005/CN_50090000_000834_FB020010_20260005.html"),
]
ALLOWED = {urlsplit(u).hostname for _, u in TARGETS}


def main():
    E.mkdir(parents=True, exist_ok=True)
    records = []
    for role, url in TARGETS:
        assert urlsplit(url).hostname in ALLOWED
        row = dict(role=role, url=url, method="GET", started_at=datetime.now(timezone.utc).isoformat(),
                   account_state="NONE", redirect_policy="DO_NOT_FOLLOW", retries=0)
        try:
            # A new stateless client for each request: no cross-request cookie jar.
            with httpx.Client(timeout=15, follow_redirects=False, trust_env=True) as client:
                with client.stream("GET", url, headers={"User-Agent":"PAM-Official-Channel-Research/1.0"}) as res:
                    row.update(status_code=res.status_code, content_type=res.headers.get("content-type", ""),
                               location=res.headers.get("location", ""))
                    chunks = []
                    size = 0
                    for b in res.iter_bytes():
                        size += len(b)
                        if size > 8 * 1024 * 1024:
                            raise ValueError("Bounded capture exceeds 8 MiB")
                        chunks.append(b)
            body = b"".join(chunks)
            digest = hashlib.sha256(body).hexdigest()
            target = E / (digest + ".body")
            target.write_bytes(body)
            row.update(sha256=digest, bytes=len(body), body_path=target.relative_to(D.parent.parent).as_posix(),
                       outcome="HTTP_SUCCESS_BODY_REQUIRES_SEMANTIC_CHECK" if res.status_code == 200 else "HTTP_FAILURE_OR_REDIRECT")
        except Exception as exc:
            row.update(outcome="NETWORK_OR_CAPTURE_FAILURE", error=type(exc).__name__ + ": " + str(exc))
        row["finished_at"] = datetime.now(timezone.utc).isoformat()
        records.append(row)
        print(role, row["outcome"], row.get("status_code", ""), row.get("bytes", ""), flush=True)
    (D / "FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json").write_text(json.dumps(dict(
        transport_requests=len(records), records=records, third_party_sources_used=0, financial_login_used=False,
        web_tool_operations=dict(open=3, find=3, distinct_official_urls=3,
          scope="Separate official-page content inspection; underlying HTTP count/cache behavior not exposed. Do not equate tool operations to HTTP requests."),
        authentication_used=False, account_cookies_used=False, captcha_bypass=False,
        rate_behavior="One sequential request per literal URL, no retry, no concurrency; provider rate limits not established by this bounded sample."
    ), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
