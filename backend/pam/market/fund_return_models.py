"""Append-only public performance evidence and comparison publications."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel, UTCDateTimeField


class ReturnValidated(ImmutableModel):
    class Meta:
        abstract=True

    def clean(self):
        from . import fund_return_store as store
        try:getattr(store,'validate_'+self._meta.model_name.removeprefix('fundreturn'))(self)
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            raise ValidationError('Invalid fund return evidence.') from exc


class FundReturnEvidence(ReturnValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    request_url=models.CharField(max_length=4096)
    body=models.ForeignKey('market.RawBody',on_delete=models.PROTECT)
    captured_at=UTCDateTimeField()
    class Meta:
        app_label='market'
        constraints=[models.UniqueConstraint(fields=('request_url','body'),name='fund_return_body_identity')]


class FundReturnInput(ReturnValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    kind=models.CharField(max_length=12)
    identity=models.CharField(max_length=16)
    period=models.CharField(max_length=6)
    payload=models.JSONField()
    payload_hash=models.CharField(max_length=64,unique=True)
    evidence=models.ForeignKey(FundReturnEvidence,on_delete=models.PROTECT)
    observed_at=UTCDateTimeField()
    class Meta:
        app_label='market'
        indexes=[models.Index(fields=('kind','identity','period','observed_at'),name='fund_return_input_latest')]


class FundReturnComparison(ReturnValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    index=models.CharField(max_length=12)
    period=models.CharField(max_length=6)
    payload=models.JSONField()
    payload_hash=models.CharField(max_length=64,unique=True)
    observed_at=UTCDateTimeField()
    class Meta:
        app_label='market'
        indexes=[models.Index(fields=('index','period','observed_at'),name='fund_return_comparison_latest')]


class FundReturnAttempt(ReturnValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    request_key=models.CharField(max_length=160)
    slot_at=UTCDateTimeField()
    claimed_at=UTCDateTimeField()
    class Meta:
        app_label='market'
        constraints=[models.UniqueConstraint(fields=('request_key','slot_at'),name='fund_return_spent_slot')]


class FundReturnResult(ReturnValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    attempt=models.OneToOneField(FundReturnAttempt,on_delete=models.PROTECT)
    status=models.CharField(max_length=12)
    reason=models.CharField(max_length=64)
    evidence=models.ForeignKey(FundReturnEvidence,null=True,blank=True,on_delete=models.PROTECT)
    completed_at=UTCDateTimeField()
    retry_at=UTCDateTimeField(null=True,blank=True)
    class Meta:
        app_label='market'
