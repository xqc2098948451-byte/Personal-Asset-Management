"""Exact SOURCE05 raw storage binding; no network or business normalization."""
import hashlib
import json
from pam.core.values import require_utc
from .official_profiles import quote_profile
from .official_transport import WireResponse
from .models import RawMarketEvidence
from .source05_security import validate_source05_response
from . import body_intents


def prepare_source05(response, *, quotation_date, request_bytes, request_sha256, method, host, path,
                     intent_id=None, profile_id=None):
    if type(response) is not WireResponse:
        raise ValueError('SOURCE05_STORAGE_PREWRITE_REJECTED')
    try:
        profile = quote_profile(profile_id=profile_id if profile_id is not None else response.profile_id)
    except ValueError:
        raise ValueError('SOURCE05_STORAGE_PREWRITE_REJECTED') from None
    exact = profile.request_body(quotation_date)
    if ((response.profile_id,response.profile_version,response.validator_binding) !=
            (profile.profile_id,profile.version,profile.validator_binding)
            or (method,host,path) != (profile.method,profile.host,profile.path)
            or type(request_bytes) is not bytes or request_bytes != exact
            or request_sha256 != hashlib.sha256(exact).hexdigest()
            or type(response.status) is not int or not 200 <= response.status < 300
            or type(response.body) is not bytes or len(response.body) > profile.max_bytes
            or response.sha256 != hashlib.sha256(response.body).hexdigest()
            # Do not widen legacy evidence metadata or persist an intent that
            # can never publish. Keep the exact MIME, without truncation.
            or type(response.mime_type) is not str
            or len(response.mime_type) > RawMarketEvidence._meta.get_field('mime_type').max_length):
        raise ValueError('SOURCE05_STORAGE_PREWRITE_REJECTED')
    require_utc(response.captured_at)
    verdict = validate_source05_response(response.body,endpoint=f'{profile.scheme}://{profile.host}{profile.path}',
        method=method,request=json.loads(exact),mime=response.mime_type,schema_version=response.validator_binding,
        profile_id=profile.profile_id)
    if not verdict.accepted:raise ValueError('SOURCE05_STORAGE_PREWRITE_REJECTED')
    return body_intents._prepare_verified(dict(profile_id=profile.profile_id,profile_version=profile.version,
        validator_binding=profile.validator_binding,http_method=method,host=host,path=path,
        request_sha256=request_sha256,request_context={'quotationDate':quotation_date},
        response_sha256=response.sha256,expected_size=len(response.body),mime_type=response.mime_type,
        captured_at=response.captured_at),intent_id=intent_id)


def store_source05(response, *, store, **context):
    intent = prepare_source05(response,**context)
    return body_intents.publish_intent(intent.pk,store,response.body)
