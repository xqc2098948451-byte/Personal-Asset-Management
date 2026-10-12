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
