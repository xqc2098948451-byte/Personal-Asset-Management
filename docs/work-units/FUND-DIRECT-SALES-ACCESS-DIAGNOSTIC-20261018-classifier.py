"""Pure offline classification of saved observations; never probes a host."""
import re

CLASSES=['SUCCESS_HTTP','DNS_RESOLUTION_FAILURE','TCP_CONNECT_FAILURE','TLS_HANDSHAKE_OR_CERT_FAILURE','HTTP_401','HTTP_403','HTTP_405','HTTP_429','HTTP_4XX_OTHER','HTTP_5XX','CONNECT_TIMEOUT','READ_TIMEOUT','TOTAL_TIMEOUT','TIMEOUT_UNSPECIFIED','REDIRECT_LOOP_OR_INVALID_REDIRECT','AUTH_OR_LOGIN_REQUIRED','WAF_OR_ANTI_BOT_EXPLICIT','EMPTY_OR_INVALID_RESPONSE','CLIENT_METHOD_OR_PROTOCOL_ERROR','UNKNOWN_FAILURE']
BLOCKERS=['DNS_ONLY_OBSERVED','DNS_PLUS_OTHER_FAILURES','HTTP_403_DOMINANT','HTTP_405_DOMINANT','WAF_EXPLICIT','TLS_FAILURE','TIMEOUT_DOMINANT','MIXED_TECHNICAL_FAILURES','OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE','INSUFFICIENT_LOGGING_TO_DETERMINE']
WAF_PATTERNS=[r'cf_app_waf',r'aliyun_waf_',r'aliyunwaf',r'aliyuncaptcha',r'acw_sc__v2',r'web application firewall',r'cloudflare.{0,60}challenge',r'akamai.{0,40}(?:deny|challenge)',r'bot protection',r'captcha',r'access denied by security policy',r'\bwaf\b',r'访问请求可能对网站造成安全威胁[，,\s]*请求已被阻断',r'请求可能存在威胁[，,\s]*已被拦截']
DNS_PATTERN=r'getaddrinfo|name.?resolution|name or service not known|host not found|nxdomain|temporary failure in name resolution|dns[^\n]{0,50}(?:fail|error|unresolv)|resolver[^\n]{0,40}(?:fail|error)|gaierror'
def explicit_waf(body,headers,error):
    # Header values are inspected locally; cookie/auth fields are never returned.
    sources=[('error',error),('headers','\n'.join(k+': '+str(v) for k,v in headers.items() if k.lower() not in ['set-cookie','authorization','cookie']))]
    if body and not body.startswith(b'%PDF') and not body.startswith(bytes.fromhex('d0cf11e0')):
        sources.append(('body',body.decode('utf8',errors='replace')))
    hits=[]
    for source,t in sources:
        for p in WAF_PATTERNS:
            m=re.search(p,t,re.I)
            if m:hits.append(dict(source=source,pattern=p,quote=t[max(0,m.start()-35):m.end()+70]))
    return hits
def classify(r,body=b''):
    status=r.get('http_status');err=r.get('raw_error_text','');etype=r.get('error_type','');low=(etype+' '+err).lower()
    waf=explicit_waf(body,r.get('response_headers',{}),err)
    policy='non_public_dns' in low or 'non_public_address' in low or 'non_global_address' in low
    dns=not policy and status is None and bool(re.search(DNS_PATTERN,low))
    timeout='NONE';subtype='';basis='';kind=None
    if policy:
        kind='UNKNOWN_FAILURE';subtype='NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION'
        basis='Saved addresses were returned and the capture client rejected non-global addresses before HTTP. The supplied enum has no address-policy-preflight class; this is NOT a resolver failure. Underlying origin of that DNS answer remains unproven.'
    elif dns:kind='DNS_RESOLUTION_FAILURE';basis='Explicit resolver-layer error; no HTTP response logged.'
    elif re.search(r'connecttimeout|connect(?:ion)?[ _-]timeout|timed out (?:while|during) connect',low):kind='CONNECT_TIMEOUT';timeout='CONNECT_TIMEOUT'
    elif re.search(r'readtimeout|read[ _-]timeout|read operation timed out',low):kind='READ_TIMEOUT';timeout='READ_TIMEOUT'
    elif re.search(r'total[ _-]timeout|wall_timeout|total request.*timed out',low):kind='TOTAL_TIMEOUT';timeout='TOTAL_TIMEOUT'
    elif re.search(r'timeout|timed out',low):kind='TIMEOUT_UNSPECIFIED';timeout='TIMEOUT_UNSPECIFIED'
    elif re.search(r'certificate verify failed|ssl.*(?:handshake|eof|error)|\[ssl:|tls alert|certificate expired|hostname mismatch|cipher|protocol negotiation',low):kind='TLS_HANDSHAKE_OR_CERT_FAILURE';basis='Explicit SSL/TLS/certificate error, separate from timeout and generic ConnectError.'
    elif re.search(r'connection refused|econnrefused|network is unreachable|no route to host|winerror 10061|tcp.*connect.*fail',low):kind='TCP_CONNECT_FAILURE'
    elif re.search(r'too many redirects|redirect loop|invalid redirect|invalid.*location|missing.*redirect.*location',low):kind='REDIRECT_LOOP_OR_INVALID_REDIRECT'
    elif status in [401,403,405,429]:kind='HTTP_'+str(status)
    elif isinstance(status,int) and 400<=status<500:kind='HTTP_4XX_OTHER'
    elif isinstance(status,int) and 500<=status<600:kind='HTTP_5XX'
    elif re.search(r'login required|authentication required|auth_or_login_required|requires? (?:a )?login',low):kind='AUTH_OR_LOGIN_REQUIRED'
    elif status is not None and 200<=status<400:
        if waf:kind='WAF_OR_ANTI_BOT_EXPLICIT';basis='HTTP response has explicit saved security/challenge indicators; not a business-negative fact.'
        elif status==200 and r.get('bytes')==0 and r.get('complete_response') is True and r.get('method')!='HEAD':kind='EMPTY_OR_INVALID_RESPONSE'
        else:kind='SUCCESS_HTTP';basis='A2xx/3xx response was observed. This does not establish exact-share business usability; normal redirects are not redirect failures.'
    elif re.search(r'remoteprotocolerror|localprotocolerror|unsupportedprotocol|invalidurl|server disconnected without sending a response|method not allowed',low):kind='CLIENT_METHOD_OR_PROTOCOL_ERROR'
    else:kind='UNKNOWN_FAILURE';basis='Saved metadata does not identify a supported lower-layer failure class.'
    assert kind in CLASSES
    response=isinstance(status,int) and 100<=status<600
    # Any received HTTP response disproves DNS failure for that same attempt.
    if response:assert not dns
    return dict(normalized_failure_class=kind,dns_failure=dns,tcp_connect_failure=kind=='TCP_CONNECT_FAILURE',tls_failure=kind=='TLS_HANDSHAKE_OR_CERT_FAILURE',timeout_type=timeout,waf_indicator='EXPLICIT' if waf else 'NOT_PROVEN',waf_evidence=waf,diagnostic_subtype=subtype,classification_basis=basis or 'Explicit saved exception type/error or HTTP status; no active test.',dns_address_preflight_rejected=policy,dns_resolution_completed=response or bool(r.get('logged_dns_addresses')),any_http_response=response,method_not_allowed=status==405,diagnostic_confidence='HIGH' if response or err or etype else 'LOW')

def share_blocker(requests):
    failed=[r for r in requests if r['normalized_failure_class']!='SUCCESS_HTTP'];classes={r['normalized_failure_class'] for r in failed}
    if not failed:return 'OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE'
    if classes=={'DNS_RESOLUTION_FAILURE'}:return 'DNS_ONLY_OBSERVED'
    if 'DNS_RESOLUTION_FAILURE' in classes:
        return 'MIXED_TECHNICAL_FAILURES' if len(classes)>=3 else 'DNS_PLUS_OTHER_FAILURES'
    if len(classes)>1:return 'MIXED_TECHNICAL_FAILURES'
    one=next(iter(classes))
    if one=='HTTP_403':return 'HTTP_403_DOMINANT'
    if one=='HTTP_405':return 'HTTP_405_DOMINANT'
    if one=='WAF_OR_ANTI_BOT_EXPLICIT':return 'WAF_EXPLICIT'
    if one=='TLS_HANDSHAKE_OR_CERT_FAILURE':return 'TLS_FAILURE'
    if 'TIMEOUT' in one:return 'TIMEOUT_DOMINANT'
    if one=='UNKNOWN_FAILURE' and all(r['dns_address_preflight_rejected'] for r in failed) and any(r['normalized_failure_class']=='SUCCESS_HTTP' for r in requests):return 'OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE'
    return 'INSUFFICIENT_LOGGING_TO_DETERMINE' if one=='UNKNOWN_FAILURE' else 'MIXED_TECHNICAL_FAILURES'
