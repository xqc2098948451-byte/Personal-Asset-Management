from django.utils import timezone
from .common import owner_get, AssetReadError
from pam.market.fund_fee_store import read_fund_fees
from pam.market.fund_fee_contracts import fee_url


@owner_get(selectors=('code',))
def fund_fees(owner_id, query):
    code=query.get('code')
    try: fee_url(code)
    except ValueError: raise AssetReadError('FEE_CODE_NOT_ADMITTED',400) from None
    return dict(schema_version='fund-fees-v1',data=read_fund_fees(code,at=timezone.now()))
