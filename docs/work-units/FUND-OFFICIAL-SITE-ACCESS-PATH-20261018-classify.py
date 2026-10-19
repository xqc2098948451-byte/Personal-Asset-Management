"""Pure offline address and host classification. No network operations."""
import ipaddress

IP_CLASSES = ['PUBLIC_GLOBAL','PRIVATE_RFC1918','LOOPBACK','LINK_LOCAL','CGNAT_100_64_0_0_10','DOCUMENTATION_RANGE','BENCHMARK_RANGE','MULTICAST','RESERVED','UNSPECIFIED','IPV6_ULA','IPV6_LINK_LOCAL','IPV4_MAPPED_IPV6','OTHER_NON_GLOBAL']
HOST_CLASSES = ['CURRENTLY_PUBLICLY_RESOLVABLE','SYSTEM_RESOLVER_NONPUBLIC_BUT_PUBLIC_DNS_PUBLIC','ALL_OBSERVED_RESOLVERS_NONPUBLIC','RESOLUTION_INCONSISTENT','RESOLUTION_FAILED_NOW','INSUFFICIENT_DATA']

def in_ranges(ip, ranges):
    return any(ip.version==n.version and ip in n for n in map(ipaddress.ip_network,ranges))

def classify_ip(value):
    ip=ipaddress.ip_address(value)
    mapped=ip.ipv4_mapped if ip.version==6 else None
    if mapped: category='IPV4_MAPPED_IPV6'
    elif ip.is_unspecified: category='UNSPECIFIED'
    elif ip.is_loopback: category='LOOPBACK'
    elif ip.is_multicast: category='MULTICAST'
    elif ip.is_link_local: category='IPV6_LINK_LOCAL' if ip.version==6 else 'LINK_LOCAL'
    elif in_ranges(ip,['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']): category='PRIVATE_RFC1918'
    elif in_ranges(ip,['100.64.0.0/10']): category='CGNAT_100_64_0_0_10'
    elif in_ranges(ip,['192.0.2.0/24','198.51.100.0/24','203.0.113.0/24','2001:db8::/32','3fff::/20']): category='DOCUMENTATION_RANGE'
    elif in_ranges(ip,['198.18.0.0/15','2001:2::/48']): category='BENCHMARK_RANGE'
    elif in_ranges(ip,['fc00::/7']): category='IPV6_ULA'
    elif ip.is_reserved: category='RESERVED'
    elif ip.is_global: category='PUBLIC_GLOBAL'
    else: category='OTHER_NON_GLOBAL'
    safe=bool(ip.is_global and not ip.is_multicast and not ip.is_unspecified and not ip.is_loopback and not ip.is_link_local and not ip.is_reserved)
    mapped_class=None
    if mapped:
        m=classify_ip(str(mapped));mapped_class=m['ip_class'];safe=m['safe_public_global']
    return dict(ip=str(ip),version=ip.version,ip_class=category,stdlib_is_global=ip.is_global,safe_public_global=safe,mapped_ipv4=str(mapped) if mapped else None,mapped_ipv4_class=mapped_class)

def all_public(values):
    return bool(values) and all(classify_ip(x)['safe_public_global'] for x in values)

def host_class(system, public1, public2, stack):
    # Presence of a mixed/contradictory answer fails closed, including between APIs.
    observed=[x for group in [system,public1,public2,stack] for x in group]
    if not observed: return 'RESOLUTION_FAILED_NOW'
    sys_public=all_public(system) and all_public(stack)
    any_public=any(classify_ip(x)['safe_public_global'] for x in observed)
    any_nonpublic=any(not classify_ip(x)['safe_public_global'] for x in observed)
    sys_nonpublic=bool(system and stack) and not any(classify_ip(x)['safe_public_global'] for x in system+stack)
    if sys_nonpublic and (all_public(public1) or all_public(public2)):
        return 'SYSTEM_RESOLVER_NONPUBLIC_BUT_PUBLIC_DNS_PUBLIC'
    if any_public and any_nonpublic: return 'RESOLUTION_INCONSISTENT'
    if sys_public: return 'CURRENTLY_PUBLICLY_RESOLVABLE'
    if all([system,public1,public2,stack]) and not any_public:
        return 'ALL_OBSERVED_RESOLVERS_NONPUBLIC'
    return 'INSUFFICIENT_DATA'

def relationship(historical, system, public1, public2, conclusion):
    current=set(system+public1+public2);old=set(historical)
    if conclusion=='SYSTEM_RESOLVER_NONPUBLIC_BUT_PUBLIC_DNS_PUBLIC': return 'SYSTEM_NONPUBLIC_PUBLIC_RESOLVER_PUBLIC'
    if old and old<=current and all_public(list(old)):return 'MATCHES_CURRENT_PUBLIC'
    if old & current and not all_public(list(old & current)):return 'MATCHES_CURRENT_NONPUBLIC'
    if conclusion=='ALL_OBSERVED_RESOLVERS_NONPUBLIC':return 'ALL_RESOLVERS_NONPUBLIC'
    if old and not any(classify_ip(x)['safe_public_global'] for x in old) and conclusion=='CURRENTLY_PUBLICLY_RESOLVABLE':return 'HISTORICAL_NONPUBLIC_NOW_PUBLIC'
    return 'RESOLUTION_CHANGED' if current else 'INSUFFICIENT_DATA'
