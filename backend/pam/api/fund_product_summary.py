from .common import owner_get, AssetReadError
from django.utils import timezone
from pam.market.fund_product_summary_store import read_product_summary
from pam.market.fund_fee_contracts import fee_codes


@owner_get(selectors=('code',))
def fund_product_summary(owner_id,query):
    code=query.get('code')
    if code is None:
        return dict(schema_version='fund-product-summary-v1', data={'admitted_codes': sorted(fee_codes())})
    if code not in fee_codes(): raise AssetReadError('FEE_CODE_NOT_ADMITTED',400)
    return dict(schema_version='fund-product-summary-v1',data=read_product_summary(code,at=timezone.now()))
