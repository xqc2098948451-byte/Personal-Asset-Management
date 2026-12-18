"""Manual, ephemeral statement preview. The owner middleware checks CSRF and account binding."""
import base64
from dataclasses import asdict

from django.http import JsonResponse
from django.http.request import UnreadablePostError

from pam.accounts.api import endpoint
from pam.accounts.errors import ConfirmationError
from pam.accounts.statements.contracts import CHANNEL
from pam.accounts.statements.extract import ExtractionError, MAX_BYTES, extract_statement
from pam.accounts.statements.reconciler import reconcile
from pam.accounts.statements.registry import DEFAULT_REGISTRY, RegistryError

MAX_ENCODED = 4 * ((MAX_BYTES + 2) // 3)


def _upload(request):
    # DRF's parser classes are intentionally empty. Never access request.data/body.
    raw = request._request
    if raw.content_type == 'multipart/form-data':
        files = raw.FILES.getlist('file')
        if len(files) != 1 or set(raw.FILES) != {'file'} or raw.POST.keys() - {'csrfmiddlewaretoken'}:
            raise ConfirmationError('INVALID_UPLOAD')
        if files[0].size > MAX_BYTES:
            raise ConfirmationError('STATEMENT_TOO_LARGE', 413)
        return files[0].read(MAX_BYTES + 1)
    if raw.content_type in ('application/pdf', 'text/csv', 'application/csv', 'text/plain'):
        return raw.read(MAX_BYTES + 1)
    if raw.content_type == 'application/x-pam-pdf-base64':
        encoded = raw.read(MAX_ENCODED + 1)
        if len(encoded) > MAX_ENCODED:
            raise ConfirmationError('STATEMENT_TOO_LARGE', 413)
        try:
            return base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ConfirmationError('INVALID_PDF') from None
    raise ConfirmationError('INVALID_CONTENT_TYPE', 415)


@endpoint('POST')
def preview(request):
    query = request.GET.getlist('channel')
    header = request.headers.get('X-PAM-Statement-Channel')
    if set(request.GET) - {'channel'} or len(query) > 1 or (query and header is not None and query[0] != header):
        raise ConfirmationError('INVALID_CHANNEL')
    channel = query[0] if query else header if header is not None else 'PDF_UPLOAD'
    if channel not in CHANNEL:
        raise ConfirmationError('INVALID_CHANNEL')
    try:
        document = extract_statement(_upload(request), channel=channel)
        parsed = DEFAULT_REGISTRY.select(document).parse(document)
    except ExtractionError as exc:
        raise ConfirmationError(exc.code, 413 if exc.code == 'STATEMENT_TOO_LARGE' else 400) from None
    except RegistryError as exc:
        raise ConfirmationError(exc.code) from None
    except (ValueError, UnreadablePostError):
        raise ConfirmationError('INVALID_STATEMENT') from None
    draft = parsed.draft
    result = reconcile(draft, owner_id=request.user.pk, fund_names=parsed.fund_names,
                       agency_labels=parsed.agency_labels)
    generation = result.pop('data_generation')
    result.update(parser_id=draft.parser_id, channel=channel, account_alias=draft.account_alias,
                  period_start=draft.period_start, period_end=draft.period_end, agency_labels=parsed.agency_labels,
                  warnings=[asdict(w) for w in draft.warnings],
                  reported_totals=asdict(draft.reported_totals) if draft.reported_totals else None)
    response = JsonResponse(dict(schema_version='fund-statement-preview-v1', request_id=request.request_id,
                                 data_generation=generation, data=result))
    response['Cache-Control'] = 'no-store'
    return response
