"""Immutable public bundles preserve raw data and revalidate all 40 points."""
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import connection, DatabaseError
import pytest


FIXTURES = Path(__file__).parent / "fixtures" / "weighted_yield"
CAPTURED = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
CODES = ("CYCC000", "CYCC021", "CYCC023", "CYCC024", "CYCC84A")


def actual_bundle():
    metadata = (FIXTURES / "metadata-20261102.json").read_bytes()
    captures = []
    for code in CODES:
        manifest = json.loads((FIXTURES / f"{code}-20261102.manifest.json").read_text(encoding="utf-8"))
        captures.append((manifest["request_url"], (FIXTURES / f"{code}-20261102.json").read_bytes()))
    return metadata, captures


def test_actual_bundle_calculation_binds_metadata_and_all_five_raw_responses():
    from pam.market.yield_store import build_bundle_payload
    payload = build_bundle_payload(*actual_bundle())
    assert payload["business_date"] == "2026-11-02"
    assert Decimal(payload["benchmark"]["rate_fraction"]) == Decimal(".01362847")
    assert payload["benchmark"]["provenance"]["point_count"] == 40
    assert payload["metadata"]["business_date"] == "2026-11-02"
    assert payload["date_binding"] == "OFFICIAL_METADATA_AND_EXACT_REQUEST_CONTEXT"
    assert len(payload["captures"]) == 5
    assert {item["parsed"]["curve_id"] for item in payload["captures"]} == set(CODES)
    assert all(item["parsed"]["identity_binding"] == "REQUEST_URL_NOT_RESPONSE_ECHO"
               for item in payload["captures"])


@pytest.mark.parametrize("change", [
    lambda m: m["data"].pop("interestRateDateCN"),
    lambda m: m["data"].__setitem__("interestRateDateCN", "2026-11-01"),
    lambda m: m["data"].__setitem__("interestRateDateCN", "20261102"),
    lambda m: m["data"].__setitem__("maturityYield", "0"),
    lambda m: m["head"].__setitem__("rep_code", "500"),
])
def test_absent_conflicting_or_non_ytm_official_metadata_fails(change):
    from pam.market.yield_store import build_bundle_payload
    raw, captures = actual_bundle()
    metadata = json.loads(raw)
    change(metadata)
    with pytest.raises(ValueError, match="YIELD_|CURVE_"):
        build_bundle_payload(json.dumps(metadata).encode(), captures)


def test_mismatched_capture_url_date_is_not_authorized_by_metadata():
    from pam.market.yield_store import build_bundle_payload
    metadata, captures = actual_bundle()
    url, body = captures[0]
    captures[0] = (url.replace("2026-11-02", "2026-11-01"), body)
    with pytest.raises(ValueError, match="PROVENANCE"):
        build_bundle_payload(metadata, captures)


def test_publication_is_atomic_idempotent_and_advances_market_generation(strategy_disk):
    from pam.market.models import MarketState, YieldBenchmarkSnapshot
    from pam.market.yield_store import publish_bundle, current_benchmark
    generation = MarketState.objects.get(pk=1).data_generation
    row = publish_bundle(*actual_bundle(), captured_at=CAPTURED)
    assert YieldBenchmarkSnapshot.objects.count() == 1
    row.clean()
    assert MarketState.objects.get(pk=1).data_generation == generation + 1
    assert publish_bundle(*actual_bundle(), captured_at=CAPTURED).pk == row.pk
    assert MarketState.objects.get(pk=1).data_generation == generation + 1
    selected = current_benchmark(date(2026, 11, 3))
    assert selected["status"] == "STALE"
    assert selected["business_date"] == "2026-11-02"
    assert Decimal(selected["rate_fraction"]) == Decimal(".01362847")
    assert current_benchmark(date(2026, 11, 1))["status"] == "MISSING"
    assert MarketState.objects.get(pk=1).data_generation == generation + 1


def test_same_date_revisions_are_preserved_and_latest_capture_selected(strategy_disk):
    from pam.market.models import YieldBenchmarkSnapshot
    from pam.market.yield_store import publish_bundle, current_benchmark
    original = publish_bundle(*actual_bundle(), captured_at=CAPTURED)
    metadata, captures = actual_bundle()
    url, body = captures[0]
    captures[0] = (url, body.replace(b">1.1644<", b">1.2644<", 1))
    revised = publish_bundle(metadata, captures, captured_at=CAPTURED.replace(hour=11))
    assert YieldBenchmarkSnapshot.objects.count() == 2
    assert revised.pk != original.pk
    assert Decimal(current_benchmark(date(2026, 11, 3))["rate_fraction"]) == Decimal(".01364847")
    assert current_benchmark(date(2026, 11, 3))["snapshot_id"] == str(revised.pk)


def test_corrupted_payload_and_future_capture_date_are_rejected(strategy_disk):
    from pam.market.models import YieldBenchmarkSnapshot
    from pam.market.yield_store import publish_bundle
    metadata, captures = actual_bundle()
    with pytest.raises(ValueError, match="COMPLETE"):
        publish_bundle(metadata, captures[:-1], captured_at=CAPTURED)
    with pytest.raises(ValueError, match="DATE"):
        publish_bundle(metadata, captures, captured_at=datetime(2026, 11, 1, 10, tzinfo=timezone.utc))
    assert YieldBenchmarkSnapshot.objects.count() == 0
    row = publish_bundle(metadata, captures, captured_at=CAPTURED)
    row.payload["benchmark"]["rate_fraction"] = "0"
    with pytest.raises(ValidationError):
        row.clean()


def test_database_rejects_snapshot_update_delete_and_replace(strategy_disk):
    from pam.market.yield_store import publish_bundle
    row = publish_bundle(*actual_bundle(), captured_at=CAPTURED)
    with connection.cursor() as cursor:
        for statement in (
            "UPDATE market_yieldbenchmarksnapshot SET payload_hash=payload_hash WHERE id=%s",
            "DELETE FROM market_yieldbenchmarksnapshot WHERE id=%s",
            "INSERT OR REPLACE INTO market_yieldbenchmarksnapshot SELECT * FROM market_yieldbenchmarksnapshot WHERE id=%s",
        ):
            with pytest.raises(DatabaseError, match="IMMUTABLE"):
                cursor.execute(statement, [row.pk.hex])


def test_current_missing_is_explicit_and_read_only(strategy_disk):
    from pam.market.models import MarketState
    from pam.market.yield_store import current_benchmark
    generation = MarketState.objects.get(pk=1).data_generation
    result = current_benchmark(date(2026, 11, 3))
    assert result == {"status": "MISSING", "business_date": None, "rate_fraction": None,
                      "reason": "YIELD_NO_COMPLETE_BUNDLE"}
    assert MarketState.objects.get(pk=1).data_generation == generation
