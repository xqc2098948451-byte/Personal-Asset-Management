import hashlib
import json
from unittest.mock import patch
from uuid import UUID


def publication_digest(capture, calculation):
    from pam.calculation.publication import _prepare

    # All publishable fields, including metric evidence, risk rules and both forecasts.
    # A fresh run identifier is the one intentionally nondeterministic field.
    with patch('pam.calculation.publication.uuid4', return_value=UUID(int=1)):
        payload = _prepare(calculation, capture)
    data = json.dumps(payload, sort_keys=True, separators=(',', ':'), default=str).encode()
    return hashlib.sha256(data).hexdigest()
