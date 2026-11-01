"""Only reviewed source identities and complete literal GET targets are requestable."""
from dataclasses import asdict, dataclass
import ipaddress
import re
from zoneinfo import ZoneInfo

# Real business source adapters are registered by their owning WUs, never by fixtures.
BUSINESS_SOURCES = ()


@dataclass(frozen=True)
class SourceSpec:
    identifier: str
    version: str
    host: str
    paths: tuple[str, ...]
    mime_types: tuple[str, ...]
    max_bytes: int
    terms_review: str
    min_interval_seconds: float
    calendar_id: str
    timezone: str

    def __post_init__(self):
        if not self.identifier or not self.version or not self.terms_review or not self.calendar_id:
            raise ValueError("Source approval/version/calendar is required.")
        if not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)+", self.host) or self.host.endswith(".local"):
            raise ValueError("Only a reviewed public DNS host is allowed.")
        try:
            ipaddress.ip_address(self.host)
        except ValueError:
            pass
        else:
            raise ValueError("IP literal sources are forbidden.")
        ZoneInfo(self.timezone)
        if not self.paths or not self.mime_types or type(self.max_bytes) is not int or not 1 <= self.max_bytes <= 16 * 1024 * 1024:
            raise ValueError("Bounded source resource policy is required.")
        if not 0 < self.min_interval_seconds <= 86400:
            raise ValueError("Invalid host budget.")
        for target in self.paths:
            if not target.startswith("/") or target.startswith("//") or any(x in target for x in ("#", "..", "\\", "%")):
                raise ValueError("Only exact public targets may be reviewed.")
            path, separator, query = target.partition("?")
            if separator:
                # A query is part of this reviewed literal, never a set of caller
                # parameters. ASCII unreserved values preserve HTTPX's raw target.
                keys = [pair.partition("=")[0] for pair in query.split("&")]
                if (not re.fullmatch(r"/[A-Za-z0-9/._~-]*", path) or "." in path.split("/")
                        or not re.fullmatch(r"[A-Za-z0-9._~-]+=[A-Za-z0-9._~-]*(?:&[A-Za-z0-9._~-]+=[A-Za-z0-9._~-]*)*", query)
                        or len(set(keys)) != len(keys)):
                    raise ValueError("Only complete unambiguous ASCII query targets may be reviewed.")


class SourceRegistry:
    def __init__(self, specs):
        self.specs = {spec.identifier: spec for spec in specs}
        if len(self.specs) != len(specs):
            raise ValueError("Ambiguous source identity.")

    def resolve(self, identifier, url):
        spec = self.specs[identifier]
        # Do not parse/decode/reorder a URL into the allowlist: even harmless URL
        # normalization must not turn an unreviewed target into an approved one.
        if url not in (f"https://{spec.host}{target}" for target in spec.paths):
            raise ValueError("Request is outside the approved source boundary.")
        return spec


def source05_raw_evidence_spec():
    """Storage provenance only; no timezone, calendar, licence or admission claim."""
    from .official_profiles import registered_profile
    profile = registered_profile('CHINABOND_ABC_0002')
    if (profile.source_id, profile.version, profile.validator_binding, profile.max_bytes) != (
            'SOURCE05', '1', 'S05-REAL-OBSERVED-STRICT-v2', 2097152):
        raise ValueError('Unreviewed raw-evidence profile revision.')
    return dict(spec_kind='RAW_EVIDENCE_V1', identifier=profile.source_id, version='2',
        profile_id=profile.profile_id, profile_version=profile.version, validator_binding=profile.validator_binding,
        scheme=profile.scheme, host=profile.host, port=profile.port, method=profile.method, path=profile.path,
        max_bytes=profile.max_bytes, mime_types=['application/json'],
        terms_review='UDR-005_BOUNDED_NONCOMMERCIAL_RESIDUAL_UNCERTAINTY')


def validate_market_source_spec(spec):
    """Accept exact historical v1 and current v2 raw provenance without rewriting."""
    if type(spec) is not dict:
        raise ValueError('A source specification must be an object.')
    if spec.get('spec_kind') == 'BOND_REFERENCE_FORM_V1':
        from .bond_reference import checked_spec
        return checked_spec(spec)
    if spec.get('spec_kind') != 'RAW_EVIDENCE_V1':
        return SourceSpec(**spec)
    expected = source05_raw_evidence_spec()
    historical = {**expected, 'version': '1', 'validator_binding': 'S05-REAL-OBSERVED-STRICT-v1'}
    if (spec not in (historical, expected) or set(spec) != set(expected)
            or any(type(spec[key]) is not type(value) for key, value in expected.items())):
        raise ValueError('Raw-evidence profile identity mismatch.')
    return spec


def raw_evidence_json_mime(mime):
    # Identical to the existing strict-v1 validator's JSON MIME contract.
    return (type(mime) is str and len(mime) <= 128 and re.fullmatch(
        r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*',
        mime, re.I | re.ASCII) is not None)


def register_source(spec):
    from .models import MarketSource
    payload = asdict(spec)
    payload["paths"], payload["mime_types"] = list(spec.paths), list(spec.mime_types)
    current = MarketSource.objects.filter(identifier=spec.identifier, version=spec.version).first()
    if current:
        if current.spec != payload:
            raise ValueError("Source revisions are immutable.")
        return current
    return MarketSource.objects.create(identifier=spec.identifier, version=spec.version, spec=payload,
                                       validation_status="NOT_VALIDATED")
