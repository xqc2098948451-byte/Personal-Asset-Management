"""Semantic regressions using retained official evidence and generated cells."""
from pathlib import Path
import json

D=Path(__file__).resolve().parent
P='SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'

def check():
    cells=json.loads((D/(P+'-legal-cells.json')).read_text('utf-8'))
    lookup={(c['share_code'],c['field_group']):c for c in cells}
    # The retained 1585867 physical-page-2 table explicitly pairs these three
    # codes with A/C/I. A combined NAV label must not override its exact columns.
    for code,klass in (('019524','A'),('019525','C'),('022664','I')):
        c=lookup[(code,'LEGAL_IDENTITY')]
        assert c['normalized_output']['share_class']==klass,(code,'COMBINED_NAV_LABEL_OVERRIDES_EXACT_LEGAL_TABLE',c['normalized_output'])
        assert c['exact_scope_evidence']['eid_share_name'].endswith(klass)
        assert lookup[(code,'SHARE_CLASS')]['normalized_output']['share_class']==klass
    for c in cells:
        if c['field_group']=='LEGAL_IDENTITY' and c['assessment']=='FORMAL_V1':
            assert '/' not in c['normalized_output']['official_share_name'],(c['share_code'],'COMBINED_CLASS_IS_NOT_EXACT_SHARE_NAME')
    # The official Huaan prospectus describes CNY electronic subscriptions and
    # a separate personal-FX restriction on the same physical page. The latter
    # cannot prohibit these exact CNY shares.
    for code in ('040046','014978'):
        c=lookup[(code,'DIRECT_SALES_ELIGIBILITY')]
        assert c['normalized_output']['currency']=='CNY'
        assert c['normalized_output']['direct_sales_eligibility']=='ELIGIBLE', (code,'CNY_SHARE_CONTAMINATED_BY_FX_CLAUSE',c['normalized_output'])
        assert c['normalized_output']['qualification_semantics']!='EXPLICIT_PERSONAL_FX_DIRECT_EXCLUSION'
    # A counter/centre-only restriction cannot exclude all electronic channels.
    for code in ('003722','012871','040047','040048'):
        c=lookup[(code,'DIRECT_SALES_ELIGIBILITY')]
        assert c['assessment']=='EID_ONLY_MISSING' and c['missing_reason']=='SEMANTICS_AMBIGUOUS'
    for c in cells:
        out=c.get('normalized_output') or {}
        if out.get('qualification_semantics')=='EXPLICIT_PERSONAL_FX_DIRECT_EXCLUSION':
            assert out.get('currency')=='USD',(c['share_code'],'FX_EXCLUSION_APPLIED_TO_NON_FX_SHARE')
    print(json.dumps({'result':'PASS','cases':['three_exact_share_columns_override_combined_NAV_label','no_combined_class_in_exact_official_name','two_exact_CNY_shares_do_not_inherit_FX_restriction','four_FX_subchannel_observations_do_not_exclude_all_own_direct','FX_exclusion_requires_FX_currency']}))

if __name__=='__main__':check()
