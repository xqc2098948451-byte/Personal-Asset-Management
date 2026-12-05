"""Closed v1 account schema. Public metadata and executable schedules are absent."""

from datetime import date
from decimal import DecimalException
import hashlib
import json
import re
from uuid import UUID

from pam.core.references import require_uuid
from pam.core.values import DecimalValue, ScaledInteger, ValueUnit, INT64_MAX
from .errors import ConfirmationError

UNITS = ValueUnit("fund_units", 6)
MONEY = ValueUnit.currency("CNY", minor_unit_scale=2)
FUND_MODULES = ("equity", "gold")
MODULES = FUND_MODULES + ("bond", "cash")
BUCKETS = ("sp500", "nasdaq100", "china_low_vol_dividend")
CADENCES = ("DAILY", "WORKDAY", "WEEKLY", "MONTHLY")
FLAGS = ("YES", "NO", "UNKNOWN")
ATTRIBUTIONS = ("HOLDING", "CASH", "UNKNOWN", "CONFLICT")
CODE = re.compile(r"[A-Z0-9][A-Z0-9._-]{0,31}\Z")
KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def exact_keys(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ConfirmationError()


def uuid_text(value, *, field=None):
    try:
        parsed = UUID(value) if isinstance(value, str) else None
        require_uuid(parsed)
        if str(parsed) != value:
            raise ValueError()
        return value
    except (ValueError, TypeError, AttributeError):
        raise ConfirmationError(details={"field": field} if field else None) from None


def business_date(value, *, field=None):
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError()
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError()
        return value
    except ValueError:
        raise ConfirmationError(details={"field": field} if field else None) from None


def module_period(module, period):
    if module not in MODULES or not isinstance(period, str) or not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", period):
        raise ConfirmationError()
    business_date(period + "-01")
    return module, period


def number(value, unit, *, field=None):
    details = {"field": field} if field else None
    if not isinstance(value, dict) or value.keys() != {"value", "unit", "scale"}:
        raise ConfirmationError(details=details)
    if value["unit"] != (unit.currency_code or unit.kind) or type(value["scale"]) is not int or value["scale"] != unit.scale:
        if details is not None:
            details.update(expected_unit=unit.currency_code or unit.kind, expected_scale=unit.scale)
        raise ConfirmationError(details=details)
    try:
        parsed = DecimalValue(value["value"], unit)
        if parsed.value < 0:
            raise ValueError()
        return {"value": parsed.canonical, "unit": value["unit"], "scale": unit.scale}
    except (ValueError, TypeError, DecimalException):
        raise ConfirmationError("INVALID_EXACT_VALUE", details=details) from None


def scaled(value, unit):
    return DecimalValue(value["value"], unit).to_scaled().integer


def encoded(integer, unit):
    return {"value": ScaledInteger(integer, unit).to_decimal().canonical,
            "unit": unit.currency_code or unit.kind, "scale": unit.scale}


def pending(value):
    if not isinstance(value, dict):
        raise ConfirmationError()
    if value.get("kind") == "NONE":
        exact_keys(value, ("kind",))
        return {"kind": "NONE"}
    exact_keys(value, ("kind", "value", "included_in_total_cost", "included_in_cash", "attribution"))
    if value["kind"] not in ("AMOUNT", "UNITS") or value["included_in_total_cost"] not in FLAGS or value["included_in_cash"] not in FLAGS or value["attribution"] not in ATTRIBUTIONS:
        raise ConfirmationError()
    return {**value, "value": number(value["value"], MONEY if value["kind"] == "AMOUNT" else UNITS)}


def conflict_status(value):
    if value["kind"] == "NONE":
        return "CLEAR"
    uncertain = (value["attribution"] in ("UNKNOWN", "CONFLICT")
        or "UNKNOWN" in (value["included_in_total_cost"], value["included_in_cash"])
        or value["included_in_total_cost"] == value["included_in_cash"] == "YES"
        or value["attribution"] == "HOLDING" and value["included_in_cash"] == "YES"
        or value["attribution"] == "CASH" and value["included_in_total_cost"] == "YES")
    return "CONFLICT" if uncertain else "CLEAR"


def normalize_candidate(value, *, archive=False):
    keys = {"schema_version", "module", "period", "as_of", "changes", "carry_forward", "dca_changes"}
    if isinstance(value, dict) and 'cash_settlement' in value:
        keys.add('cash_settlement')
    if isinstance(value, dict) and 'funding_source' in value:
        keys.add('funding_source')
    if isinstance(value, dict) and 'fund_check_basis' in value:
        keys.add('fund_check_basis')
        if (archive or value.get('module') not in FUND_MODULES or 'cash_settlement' in value
                or not isinstance(value['fund_check_basis'], str) or not HASH.fullmatch(value['fund_check_basis'])
                or not isinstance(value.get('changes'), list) or len(value['changes']) != 1
                or not isinstance(value['changes'][0], dict) or value['changes'][0].get('operation') != 'REVISE'
                or 'reported' not in value['changes'][0] or value.get('dca_changes') != [] or value.get('carry_forward') != []
                or not isinstance(value.get('as_of'), str) or value.get('period') != value['as_of'][:7]):
            raise ConfirmationError('INVALID_DATED_FUND_CHECK')
    exact_keys(value, keys)
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ConfirmationError()
    module_period(value["module"], value["period"])
    business_date(value["as_of"])
    result = {**value, "changes": [], "carry_forward": [], "dca_changes": []}
    for collection in ("changes", "carry_forward", "dca_changes"):
        if not isinstance(value[collection], list) or len(value[collection]) > 100:
            raise ConfirmationError()
    if 'funding_source' in value:
        from .holding_funding import normalize_source
        if archive or value['module'] == 'cash' or 'cash_settlement' in value:
            raise ConfirmationError('INVALID_FUNDING_SOURCE')
        result['funding_source'] = normalize_source(value['funding_source'])
        if 'fund_check_basis' in value and result['funding_source']['kind'] == 'CASH':
            raise ConfirmationError('INVALID_DATED_FUND_CHECK')
    if 'cash_settlement' in value:
        from .investment_settlement import normalize_settlement
        if archive or value['module'] == 'cash' or len(value['changes']) != 1 or value['carry_forward'] or value['dca_changes']:
            raise ConfirmationError('SINGLE_INVESTMENT_SETTLEMENT_REQUIRED')
        result['cash_settlement'] = normalize_settlement(value['cash_settlement'])
    if value["module"] == "cash":
        from .cash import normalize_candidate as normalize_cash
        return normalize_cash(value, archive=archive)
    if value["module"] == "bond" and value["dca_changes"]:
        raise ConfirmationError("BOND_DCA_NOT_SUPPORTED")
    holdings, plans, new_funds, new_plan_funds = set(), set(), set(), set()
    for change in value["changes"]:
        if not isinstance(change, dict):
            raise ConfirmationError()
        operation = change.get("operation")
        if archive:
            exact_keys(change, ("operation", "holding_id"))
            if operation != "ARCHIVE":
                raise ConfirmationError()
            normalized = dict(change)
        elif value["module"] == "bond":
            from .bonds import normalize_change
            normalized = normalize_change(change)
            if operation == "CREATE":
                if change["bond_code"] in new_funds:
                    raise ConfirmationError("HOLDING_IDENTITY_CONFLICT", 409)
                new_funds.add(change["bond_code"])
        else:
            keys = {"operation", "holding_id", "units", "in_transit"}
            if "total_cost" in change or "reported" not in change:
                keys.add("total_cost")
            if "reported" in change:
                keys.add("reported")
            if operation == "CREATE":
                keys |= {"fund_code", "bucket"}
            elif operation != "REVISE":
                raise ConfirmationError()
            exact_keys(change, keys)
            normalized = {**change, "units": number(change["units"], UNITS),
                "in_transit": pending(change["in_transit"])}
            if "reported" in change:
                from .fund_reconciliation import normalize_report_and_cost
                normalized["reported"], normalized["total_cost"] = normalize_report_and_cost(change["reported"])
                if "total_cost" in change and number(change["total_cost"], MONEY) != normalized["total_cost"]:
                    raise ConfirmationError("REPORTED_FUND_COST_MISMATCH")
                if normalized["reported"]["nav_date"] and normalized["reported"]["nav_date"] > value["as_of"]:
                    raise ConfirmationError("REPORTED_NAV_DATE_AFTER_FACT")
            else:
                normalized["total_cost"] = number(change["total_cost"], MONEY)
            if operation == "CREATE":
                if not isinstance(change["fund_code"], str) or not CODE.fullmatch(change["fund_code"]):
                    raise ConfirmationError("INVALID_FUND_IDENTITY")
                if change["fund_code"] in new_funds:
                    raise ConfirmationError("HOLDING_IDENTITY_CONFLICT", 409)
                new_funds.add(change["fund_code"])
                if (value["module"] == "equity" and change["bucket"] not in BUCKETS
                        or value["module"] == "gold" and change["bucket"] is not None):
                    raise ConfirmationError("INVALID_CLASSIFICATION")
        identity = uuid_text(change["holding_id"])
        if identity in holdings:
            raise ConfirmationError()
        holdings.add(identity)
        result["changes"].append(normalized)
    for selection in value["carry_forward"]:
        exact_keys(selection, ("holding_id", "confirmation_id", "include_dca"))
        identity = uuid_text(selection["holding_id"])
        uuid_text(selection["confirmation_id"])
        if identity in holdings or type(selection["include_dca"]) is not bool or archive or (value["module"] == "bond" and selection["include_dca"]):
            raise ConfirmationError()
        holdings.add(identity)
        result["carry_forward"].append(dict(selection))
        if selection["include_dca"]:
            plans.add(identity)
    for change in value["dca_changes"]:
        if isinstance(change, dict) and change.get("operation") == "REMOVE":
            exact_keys(change, ("operation", "plan_id"))
            if archive or holdings or len(value["dca_changes"]) != 1:
                raise ConfirmationError()
            plans.add(uuid_text(change["plan_id"]))
            result["dca_changes"].append(dict(change))
            continue
        standalone = "plan_id" in change if isinstance(change, dict) else False
        allowed = (("operation", "plan_id", "fund_code", "amount", "frequency", "active", "effective_date")
            if standalone and change.get("operation") == "CREATE" else
            ("operation", "plan_id", "amount", "frequency", "active", "effective_date") if standalone else
            ("operation", "holding_id", "amount", "frequency", "active", "effective_date"))
        has_terms = isinstance(change,dict) and 'purchase_terms' in change
        exact_keys(change, allowed + (('purchase_terms',) if has_terms else ()))
        identity = uuid_text(change["plan_id"] if standalone else change["holding_id"])
        if standalone and (value["module"] not in ("equity", "gold") or
            change["operation"] == "CREATE" and (not isinstance(change["fund_code"], str) or not CODE.fullmatch(change["fund_code"]))):
            raise ConfirmationError("INVALID_FUND_IDENTITY")
        if standalone and identity in holdings:
            raise ConfirmationError("DCA_IDENTITY_CONFLICT", 409)
        if standalone and change["operation"] == "CREATE":
            if change["fund_code"] in new_plan_funds:
                raise ConfirmationError("DCA_IDENTITY_CONFLICT", 409)
            new_plan_funds.add(change["fund_code"])
        exact_keys(change["frequency"], ("schema_version", "kind"))
        if change["operation"] not in ("CREATE", "REVISE") or identity in plans or archive or type(change["active"]) is not bool:
            raise ConfirmationError()
        frequency = change["frequency"]
        if type(frequency["schema_version"]) is not int or frequency["schema_version"] != 1 or frequency["kind"] not in CADENCES:
            raise ConfirmationError("INVALID_DCA_FREQUENCY")
        business_date(change["effective_date"])
        plans.add(identity)
        item = {**change, "amount": number(change["amount"], MONEY), "frequency": dict(frequency)}
        if has_terms:
            from .dca_purchase import normalize_terms, purchase_quote
            try:
                item['purchase_terms']=normalize_terms(change['purchase_terms'])
                purchase_quote(item['amount']['value'],item['purchase_terms'])
            except (ValueError,TypeError,KeyError,ArithmeticError):
                raise ConfirmationError('INVALID_DCA_PURCHASE_TERMS') from None
        result["dca_changes"].append(item)
    if not holdings and not plans or archive and (len(holdings) != 1 or plans):
        raise ConfirmationError("EMPTY_CONFIRMATION")
    for key in ("changes", "carry_forward", "dca_changes"):
        result[key].sort(key=lambda item: item.get("holding_id", item.get("plan_id", "")))
    return result


def normalize_bases(value, generation, *, module=None):
    if not isinstance(value, dict) or len(value) > 200:
        raise ConfirmationError(details={"field": "base_revisions"})
    if type(generation) is not int or not 0 <= generation <= INT64_MAX:
        raise ConfirmationError(details={"field": "base_generation"})
    if module == "cash":
        from .cash import normalize_bases as normalize_cash_bases
        return normalize_cash_bases(value)
    result = {}
    for key, revisions in value.items():
        uuid_text(key)
        exact_keys(revisions, ("holding_revision", "dca_revision"))
        if revisions["holding_revision"] is not None:
            uuid_text(revisions["holding_revision"])
        if revisions["dca_revision"] is not None:
            uuid_text(revisions["dca_revision"])
        result[key] = dict(revisions)
    return result
