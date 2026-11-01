"""Additive observed-reference model, also loadable by the sealed test overlay."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel,UTCDateTimeField
from .models import MarketSource,RawMarketEvidence


class BondReferenceSnapshot(ImmutableModel):
    """Observed detail response; never a dated current legal contract."""
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    source=models.ForeignKey(MarketSource,on_delete=models.PROTECT)
    evidence=models.OneToOneField(RawMarketEvidence,on_delete=models.PROTECT)
    code=models.CharField(max_length=16)
    payload=models.JSONField()
    payload_hash=models.CharField(max_length=64)
    observed_at=UTCDateTimeField()

    class Meta:
        app_label='market'
        indexes=[models.Index(fields=('code','observed_at'),name='market_bond_reference_code')]

    def clean(self):
        from hashlib import sha256
        from .bond_reference import reference_spec,validate_payload,PARSER,PATH
        from .contracts import canonical
        try:
            self.source.clean();self.evidence.clean()
            validate_payload(self.payload,self.code,self.evidence.body_id)
            if (self.source.spec!=reference_spec(self.code) or self.evidence.source_id!=self.source_id
                    or self.evidence.parser_version!=PARSER or self.evidence.request_path!=PATH
                    or self.evidence.as_of_date is not None or self.evidence.fetched_at!=self.observed_at
                    or self.payload_hash!=sha256(canonical(self.payload).encode()).hexdigest()):
                raise ValueError('Reference provenance mismatch.')
        except (ValueError,TypeError,KeyError,AttributeError)as exc:
            raise ValidationError('Invalid observed bond reference.')from exc
