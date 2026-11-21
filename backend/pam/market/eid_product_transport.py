"""Bounded EID legal-document requests; shares are verified inside each PDF."""
from dataclasses import dataclass
from datetime import date
import json
from urllib.parse import urlencode

from .eid_transport import EIDRequest, FC_PATH, PREFIX
from .eid_product_summaries import document_url, REPORT_TYPE
from .fund_fee_contracts import fee_codes


@dataclass(frozen=True)
class ProductSummaryRequest(EIDRequest):
    def __post_init__(self):
        from .confirmed_funds import catalog
        if self.code not in set(fee_codes()) | set(catalog()['parents']):
            raise ValueError('EID_SUMMARY_SCOPE')
        if self.kind == 'document':
            document_url(str(self.offset))
            if type(self.offset) is not int or self.start is not None or self.end is not None:
                raise ValueError('EID_SUMMARY_DOCUMENT_PARAMETERS')
        elif (self.kind not in ('summary','prospectus') or type(self.start) is not date or type(self.end) is not date
              or not 0 <= (self.end-self.start).days <= 366 or type(self.offset) is not int
              or not 0 <= self.offset <= 380 or self.offset % 20):
            raise ValueError('EID_SUMMARY_QUERY_PARAMETERS')

    @property
    def path(self):
        return FC_PATH if self.kind in ('summary','prospectus') else PREFIX+'instance_show_pdf_id.do'

    @property
    def query(self):
        if self.kind == 'document': return 'instanceid='+str(self.offset)
        # Reuse the observed public UI query shape, with the product-summary
        # subtype instead of transaction notices. No speculative endpoint.
        columns=('fundCode','fundId','reportName','organName','reportDesp','reportSendDate')
        values=[('sEcho',1),('iColumns',6),('sColumns',''),('iDisplayStart',self.offset),('iDisplayLength',20)]
        values += [('mDataProp_'+str(i),value) for i,value in enumerate(columns)]
        values += [('fundType',''),('reportType',getattr(self, 'report_type', REPORT_TYPE) if self.kind=='summary' else 'FA010'),('reportYear',''),('fundCompanyShortName',''),
                   ('fundCode',self.code),('fundShortName',''),('startUploadDate',self.start.isoformat()),
                   ('endUploadDate',self.end.isoformat())]
        return urlencode({'aoData':json.dumps([{'name':k,'value':v} for k,v in values],ensure_ascii=False,separators=(',',':'))})
