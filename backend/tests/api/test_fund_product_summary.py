import json

import pytest
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from pam.api.fund_product_summary import fund_product_summary
from pam.market.fund_fee_contracts import fee_codes


@pytest.mark.django_db
def test_admission_list_preserves_explicit_code_errors():
    owner = get_user_model().objects.create(username='owner')

    def get(params):
        request = RequestFactory().get('/api/v1/fund-product-summary/', params)
        request.user, request.request_id = owner, 'summary-list'
        return fund_product_summary(request)

    response = get({})
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload['schema_version'] == 'fund-product-summary-v1'
    assert payload['data']['admitted_codes'] == sorted(fee_codes())
    for code in ('', 'invalid', '999999'):
        response = get({'code': code})
        assert response.status_code == 400
        assert json.loads(response.content)['code'] == 'FEE_CODE_NOT_ADMITTED'
