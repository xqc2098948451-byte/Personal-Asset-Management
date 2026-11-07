"""Exact gold originals, including both benchmark endpoints, resolved archive-locally."""
from uuid import UUID
from .restore import RestoreInvalid

TABLES={'market_goldfunddatarevision':tuple('id kind key payload payload_hash evidence_id observed_at'.split())}


def validate_objects(objects, cutoff):
    from pam.market.gold_store import archive_evidence_context
    evidence=objects['market_fundreturnevidence']
    with archive_evidence_context(evidence):
        for row in objects['market_goldfunddatarevision'].values():
            row.clean()
            if row.observed_at>cutoff or row.evidence_id.hex not in evidence:
                raise ValueError('GOLD_ARCHIVE_CLOSURE')
            if row.kind=='BENCHMARK' and UUID(row.payload['base_evidence_id']).hex not in evidence:
                raise ValueError('GOLD_ARCHIVE_BASE_CLOSURE')
        identities=[r for r in objects['market_goldfunddatarevision'].values()
                    if r.kind=='PROFILE' and r.payload.get('profile_type')=='SHARE_IDENTITY']
        for nav in objects['market_observation'].values():
            if not nav.source.identifier.startswith('official-gold-nav-'):continue
            code=nav.source.identifier.removeprefix('official-gold-nav-')
            # A cached detail may predate the report which established CNY.
            # Admission is at publication; preserve the original fetch timestamp.
            if not any(r.key=='share:'+code and r.payload['currency']=='CNY'
                       and r.observed_at<=nav.created_at for r in identities):
                raise ValueError('GOLD_NAV_CURRENCY_CLOSURE')


def validate_originals(objects, read_body):
    from pam.market.gold_store import archive_evidence_context, replay_revision
    texts={}
    try:
        with archive_evidence_context(objects['market_fundreturnevidence']):
            for row in objects['market_goldfunddatarevision'].values():
                replay_revision(row,read_body,texts=texts)
    except (ValueError,TypeError,KeyError,ArithmeticError,StopIteration) as exc:
        raise RestoreInvalid('Gold revision original replay differs') from exc
