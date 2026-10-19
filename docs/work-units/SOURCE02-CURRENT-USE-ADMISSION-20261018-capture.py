"""Bounded admission research only. Fixed derived queues; no production imports."""
import csv
import hashlib
import ipaddress
import json
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

D = Path(__file__).resolve().parent
P = "SOURCE02-CURRENT-USE-ADMISSION-20261018"
E = D / "evidence" / P
LOG = D / (P + "-request-manifest.jsonl")
MAX_ATTEMPTS = 120
MAX_BYTES = 8 * 1024 * 1024
TERMS = ("免责声明", "法律声明", "版权声明", "使用条款", "网站声明", "网站使用", "terms of use", "legal", "disclaimer", "copyright")


def now():
    return datetime.now(timezone.utc).isoformat()


def load(name):
    return json.loads((D / name).read_text(encoding="utf-8-sig"))


def write(name, value):
    (D / name).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def logs():
    return [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()] if LOG.exists() else []


def public(ips):
    return bool(ips) and all(ipaddress.ip_address(ip).is_global and not ipaddress.ip_address(ip).is_multicast for ip in ips)


def decode(body, content_type=""):
    import re
    match = re.search(r"charset\s*=\s*['\"]?([\w-]+)", content_type, re.I)
    encodings = [match.group(1)] if match else []
    encodings += ["utf-8", "gb18030"]
    for encoding in encodings:
        try:
            return body.decode(encoding)
        except (UnicodeError, LookupError):
            pass
    return body.decode("utf-8", errors="replace")


def prepare():
    inventory = load(P + "-source-inventory.json")
    active = {r["official_host"]: r for r in inventory if r["current_role_candidate"]}
    # Index only retained receipts with verified existing bytes, not author summaries.
    reuse = []
    for path in sorted(D.glob("*-request-manifest.jsonl")):
        if path.name.startswith(P):
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            url = row.get("url", row.get("URL", ""))
            if urlsplit(url).hostname not in active:
                continue
            raw = row.get("raw_path", row.get("body_path", ""))
            digest = row.get("body_sha256") or row.get("body_hash") or row.get("content_hash") or row.get("sha256", "")
            if not isinstance(raw, str) or not raw:
                continue
            candidate = Path(raw)
            if raw and not candidate.is_absolute():
                candidate = D / raw
            if not raw or not candidate.is_file() or hashlib.sha256(candidate.read_bytes()).hexdigest() != digest:
                continue
            reuse.append(dict(url=url, receipt_file=path.name, record=row, raw_path=str(candidate), sha256=digest))
    write(P + "-reuse-index.json", reuse)
    v10 = load("SOURCE02-direct-sales-assessment-20261014-v10.json")
    known_terms = {r["host"]: r["raw_evidence"]["url"] for r in v10["source_use_assessment"]["terms"]}
    queue = []
    for host, source in sorted(active.items()):
        sid = source["source_id"]
        queue.append(dict(source_id=sid, purpose="CURRENT_OFFICIAL_LANDING_AND_TERMS_LINK_DISCOVERY", url="https://" + host + "/", method="GET"))
        queue.append(dict(source_id=sid, purpose="CURRENT_ROBOTS_OBSERVATION_ONLY", url="https://" + host + "/robots.txt", method="GET"))
        if host in known_terms:
            queue.append(dict(source_id=sid, purpose="CURRENT_OFFICIAL_TERMS_CHECK", url=known_terms[host], method="GET"))
        # One accepted literal representative path; its data is not reclassified.
        options = [u for u in source["current_urls"] if urlsplit(u).scheme == "https" and not any(x in u.lower() for x in ("net_value", "netvalue", "/nav", "login", "account", "subscribe", "buyfund"))]
        options.sort(key=lambda u: (u.lower().endswith(".pdf"), len(u)))
        if options and options[0] not in {x["url"] for x in queue}:
            queue.append(dict(source_id=sid, purpose="ACCEPTED_LITERAL_PATH_ACCESS_CAPABILITY_ONLY_NO_BUSINESS_RECLASSIFICATION", url=options[0], method="GET"))
    write(P + "-queue-initial.json", queue)
    print(json.dumps(dict(current_hosts=len(active), verified_reused_receipts=len(reuse), initial_attempt_ceiling=len(queue), global_ceiling=MAX_ATTEMPTS)))


def fetch(queue_name):
    assert queue_name in (P + "-queue-initial.json", P + "-queue-terms-followup.json", P + "-queue-alternate-paths.json", P + "-queue-capability-final.json")
    queue = load(queue_name)
    inventory = {r["source_id"]: r for r in load(P + "-source-inventory.json")}
    approved_hosts = {r["official_host"] for r in inventory.values() if r["current_role_candidate"]}
    E.mkdir(parents=True, exist_ok=True)
    (E / ".gitattributes").write_bytes(b"* -text\n*.body -diff\n")
    history = logs()
    for item in queue:
        if any(r["url"] == item["url"] and r["purpose"] == item["purpose"] for r in history):
            continue
        assert len(history) < MAX_ATTEMPTS, "BOUNDED_ADMISSION_REQUEST_CEILING"
        source = inventory[item["source_id"]]
        url = item["url"]
        parsed = urlsplit(url)
        host = parsed.hostname
        assert source["current_role_candidate"] and host in approved_hosts
        assert parsed.scheme == "https" and parsed.port in (None, 443) and not parsed.username and not parsed.password and not parsed.fragment
        assert item["method"] in ("GET", "HEAD")
        if item["method"] == "HEAD":
            assert item["purpose"] == "CURRENT_OFFICIAL_CATALOG_RESOURCE_HEAD_NO_BODY" and host == "www.csrc.gov.cn"
        prior = [r for r in history if r["host"] == host and "finished_at" in r]
        required_interval = 5.1
        robots_before_request = [r for r in prior if urlsplit(r["url"]).path == "/robots.txt" and r.get("robots_rules_valid")]
        if robots_before_request:
            robot_budget = RobotFileParser()
            robot_budget.parse((D / robots_before_request[-1]["raw_path"]).read_text(encoding="utf-8-sig", errors="replace").splitlines())
            delay = robot_budget.crawl_delay("*")
            rate = robot_budget.request_rate("*")
            required_interval = max(required_interval, float(delay or 0), float(rate.seconds) / rate.requests if rate else 0)
        if prior:
            end = datetime.fromisoformat(prior[-1]["finished_at"])
            remaining = required_interval - (datetime.now(timezone.utc) - end).total_seconds()
            if remaining > 0:
                time.sleep(remaining)
        sequence = max([int(r["request_id"][2:]) for r in history if r["request_id"].startswith("CU")], default=0)+1
        row = dict(item, request_id=f"CU{sequence:04d}", host=host, started_at=now(), status=None,
                   retrieved_at=None, sha256=None, body_sha256=None, http_sent=False, method=item["method"],
                   retries=0, redirects_followed=0, cookies_reused=False, environment_proxy=False,
                   financial_login=False, security_guard_bypass=False, tls_verification=True,
                   enforced_minimum_host_interval_seconds=required_interval)
        try:
            # Honor actual robots rules before any subsequent page/path request.
            robots = [r for r in prior if urlsplit(r["url"]).path == "/robots.txt" and r.get("robots_rules_valid")]
            if robots and parsed.path != "/robots.txt":
                robot = RobotFileParser()
                robot.parse((D / robots[-1]["raw_path"]).read_text(encoding="utf-8-sig", errors="replace").splitlines())
                if not robot.can_fetch("*", url):
                    raise ValueError("EXPLICIT_ROBOTS_DISALLOW_FOR_THIS_PATH; NO_REQUEST_SENT")
            if any(r.get("explicit_automation_prohibition_markers") for r in prior):
                raise ValueError("EXPLICIT_AUTOMATION_RESTRICTION_OBSERVED; NO_FURTHER_REQUEST_SENT")
            ips = sorted({x[4][0] for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
            row["resolved_ips"] = ips
            if not public(ips):
                raise ValueError("NON_PUBLIC_DNS_PREFLIGHT_REJECTION")
            if prior and prior[-1].get("status") == 429:
                raise ValueError("HOST_429_NO_FURTHER_ATTEMPTS_THIS_SCOPE")
            with httpx.Client(verify=True, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(12, connect=5), limits=httpx.Limits(max_connections=1, max_keepalive_connections=0)) as client:
                with client.stream(item["method"], url, headers={"Accept": "text/html,text/plain,application/json,application/pdf,application/xml,*/*"}) as response:
                    row.update(http_sent=True, status=response.status_code, retrieved_at=now(),
                               content_type=response.headers.get("content-type", ""), location=response.headers.get("location"),
                               retry_after=response.headers.get("retry-after"))
                    stream = response.extensions.get("network_stream")
                    peer = stream.get_extra_info("server_addr") if stream else None
                    if not peer and stream:
                        sock = stream.get_extra_info("socket")
                        peer = sock.getpeername() if sock else None
                    row["remote_address"] = list(peer) if peer else None
                    if not peer or not public([peer[0]]):
                        raise ValueError("PUBLIC_PEER_NOT_VERIFIED")
                    body = bytearray()
                    started = time.monotonic()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BYTES or time.monotonic() - started > 30:
                            raise ValueError("BOUNDED_BODY_LIMIT")
            data = bytes(body)
            digest = hashlib.sha256(data).hexdigest()
            raw = E / (digest + ".body")
            raw.write_bytes(data)
            row.update(sha256=digest, body_sha256=digest, raw_path=raw.relative_to(D).as_posix(), bytes=len(data), complete_response=True)
            if not data.startswith(b"%PDF"):
                decoded = decode(data, row["content_type"])
                soup = BeautifulSoup(decoded, "html.parser")
                text = soup.get_text("\n", strip=True)
                tp = E / (digest + ".txt")
                tp.write_bytes(text.encode("utf-8"))
                row["text_path"] = tp.relative_to(D).as_posix()
                row["terms_links"] = [dict(text=a.get_text(" ", strip=True), url=urljoin(url, a["href"])) for a in soup.select("a[href]")
                                      if any(term in (a.get_text(" ", strip=True) + " " + a["href"]).lower() for term in TERMS)]
                row["waf_indicator"] = any(term in decoded.lower() for term in ("cf_app_waf", "aliyun_waf_", "aliyuncaptcha", "acw_sc__v2", "hashcash_challenge")) or any(term in text.lower() for term in ("access denied", "访问验证", "请完成安全验证", "访问过于频繁"))
                if parsed.path == "/robots.txt":
                    row["robots_rules_valid"] = row["status"] == 200 and not row["waf_indicator"] and "user-agent:" in decoded.lower() and "<html" not in decoded.lower()
                if "TERMS" in row["purpose"]:
                    row["explicit_automation_prohibition_markers"] = [phrase for phrase in ("禁止自动访问", "禁止程序抓取", "禁止自动化访问", "不得使用网络爬虫", "不得使用爬虫", "automated access is prohibited") if phrase in text.lower()]
            else:
                row["waf_indicator"] = False
            row["access_result"] = ("WAF_OR_ACCESS_CONTROL" if row["waf_indicator"] else "ROBOTS_NOT_AVAILABLE" if parsed.path == "/robots.txt" and row["status"] == 404
                                    else "ACCESSIBLE_ANONYMOUS_TLS_VERIFIED" if row["status"] == 200
                                    else "REDIRECT_NOT_FOLLOWED" if 300 <= row["status"] < 400 else "HTTP_STATUS_UNUSABLE")
        except Exception as exc:
            row.update(access_result="DNS_TLS_TRANSPORT_OR_POLICY_FAILURE", error_type=type(exc).__name__, error=str(exc))
            if isinstance(exc, httpx.TransportError) and row["http_sent"] is False:
                row["http_sent"] = "UNKNOWN_NO_RESPONSE_HEADERS"
        row["finished_at"] = now()
        with LOG.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        history.append(row)
        print(json.dumps({k: row.get(k) for k in ("request_id", "source_id", "url", "status", "access_result", "error")}, ensure_ascii=True), flush=True)


def followup():
    inventory = load(P + "-source-inventory.json")
    active = {r["official_host"]: r for r in inventory if r["current_role_candidate"]}
    queue, seen = [], {r["url"] for r in logs()}
    for row in logs():
        if row.get("access_result") != "ACCESSIBLE_ANONYMOUS_TLS_VERIFIED":
            continue
        host = row["host"]
        links = sorted(row.get("terms_links", []), key=lambda x: (not any(t in x["text"] for t in ("法律声明", "免责声明", "使用条款")), len(x["url"])))
        for link in links:
            url, parsed = link["url"], urlsplit(link["url"])
            if parsed.hostname != host or parsed.scheme != "https" or parsed.fragment or url in seen:
                continue
            if not any(x["source_id"] == row["source_id"] for x in queue):
                queue.append(dict(source_id=row["source_id"], purpose="CURRENT_OFFICIAL_TERMS_LINK_FROM_RETAINED_PAGE", url=url, method="GET", discovered_from_request_id=row["request_id"], link_text=link["text"]))
                seen.add(url)
    write(P + "-queue-terms-followup.json", queue)
    print(json.dumps(dict(terms_followup_attempts=len(queue), cumulative_attempt_ceiling=len(logs()) + len(queue))))


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "followup":
        followup()
    elif sys.argv[1] == "fetch":
        fetch(sys.argv[2])
    else:
        raise ValueError("Unknown bounded admission operation")
