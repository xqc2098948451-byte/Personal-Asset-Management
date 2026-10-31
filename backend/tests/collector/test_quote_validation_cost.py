from types import SimpleNamespace
from uuid import uuid4

import pytest


class Rows(list):
    def order_by(self,*args):return self
    def select_related(self,*args):return self


def synthetic_snapshot(mod, count=24):
    snapshot=SimpleNamespace(pk=uuid4(),manifest={'sides':[]},sides=Rows())
    for n in range(count):
        row=SimpleNamespace(pk=uuid4(),snapshot=snapshot,instrument_code=str(999000+n),bond_name='合成国债',
            source_bond_type='记账式国债',category='TREASURY',side='CLIENT_BUY',price='101',coupon='2.5',
            price_basis='DIRTY',currency='CNY',face_unit=100,remaining_maturity='9.5',original_tenor='10年',
            raw_quote_time='09:00:00',quote_timestamp=None,maturity_date=None,maturity_revision_id=None,
            ytm_value=None,ytm_origin='SYSTEM_CALCULATED',ytm_status='NOT_EVALUATED',ytm_reason='CURRENT_CONVENTIONS_UNPROVEN',
            field_provenance={})
        snapshot.sides.append(row);snapshot.manifest['sides'].append(mod._side_payload(row))
    return snapshot


def test_one_complete_validation_checks_snapshot_once_but_checks_every_side(monkeypatch):
    from pam.market import bond_quote_store as mod
    snapshot=synthetic_snapshot(mod);calls=[]
    monkeypatch.setattr(mod,'validate_snapshot',lambda value:calls.append(value.pk))
    monkeypatch.setattr(mod,'protected_bodies',lambda value:set())
    mod.validate_complete(snapshot)
    assert calls==[snapshot.pk]
    snapshot.sides[-1].price='999'
    with pytest.raises(ValueError,match='INCOMPLETE_QUOTE_PUBLICATION'):mod.validate_complete(snapshot)


def test_staging_scope_checks_all_sides_and_does_not_escape_its_snapshot(monkeypatch):
    from pam.market import bond_quote_store as mod
    snapshot=synthetic_snapshot(mod);other=synthetic_snapshot(mod,1);calls=[]
    monkeypatch.setattr(mod,'validate_snapshot',lambda value:calls.append(value.pk))
    with mod._validated_staging(snapshot):
        for row in snapshot.sides:mod.validate_side(row)
        mod.validate_side(other.sides[0])
        snapshot.sides[-1].price='999'
        with pytest.raises(ValueError,match='SIDE_NOT_IN_EXACT_SNAPSHOT'):mod.validate_side(snapshot.sides[-1])
    mod.validate_side(snapshot.sides[0])
    assert calls==[snapshot.pk,other.pk,snapshot.pk]


def test_quote_reader_validates_each_snapshot_once_and_rejects_wrong_current_binding(monkeypatch):
    from pam.api import bonds
    class SideRows(Rows):
        def all(self):return self
    snapshot=SimpleNamespace(pk=uuid4(),sides=SideRows())
    pointers=[]
    for n in range(24):
        row=SimpleNamespace(pk=uuid4(),snapshot=snapshot,snapshot_id=snapshot.pk,side='CLIENT_BUY',instrument_code=str(n))
        snapshot.sides.append(row)
        pointers.append(SimpleNamespace(quote=row,quote_id=row.pk,side=row.side,instrument_code=row.instrument_code))
    calls=[]
    def accepted(identity):calls.append(identity);return snapshot.sides[0]
    monkeypatch.setattr(bonds,'accepted_quote',accepted)
    assert list(bonds._current_quote_rows(pointers))==snapshot.sides
    assert calls==[pointers[0].quote_id]
    pointers[-1].side='CLIENT_SELL'
    with pytest.raises(ValueError,match='Inconsistent current'):list(bonds._current_quote_rows(pointers))
