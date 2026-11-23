"""Contractual-date plain-bond model, independent of legal-effectivity admission.

The caller supplies an explicit verified schedule/redemption and quote date.
No calendar adjustment, source IO, portfolio amounts or implicit terms occur.
Rates are fractions; all prices/cashflows/DV01 here are per100 face.
"""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal,localcontext
from ..context import arithmetic, evaluate_decimal
from .budget import check_budget

VERSION='CN_CONTRACTUAL_DATE_CASHFLOW_V1'
PORTFOLIO_POLICY = 'BOND_PORTFOLIO_EFFECTIVE_ANNUAL_V1'
ZERO,ONE,HUNDRED=Decimal(0),Decimal(1),Decimal(100)
BP=Decimal('0.0001')


def add_months(day,months):
    year,month=divmod(day.year*12+day.month-1+months,12);month+=1
    return date(year,month,min(day.day,monthrange(year,month)[1]))


@dataclass(frozen=True)
class ContractualBond:
    code:str
    start:date
    maturity:date
    coupon_rate:Decimal
    period_months:int
    schedule:tuple[date,...]
    redemption_per_100:Decimal

    def __post_init__(self):
        if type(self.start)is not date or type(self.maturity)is not date or self.start>=self.maturity:
            raise ValueError('BOND_DATE_ORDER')
        for value in(self.coupon_rate,self.redemption_per_100):
            if type(value)is not Decimal or not value.is_finite():raise ValueError('BOND_EXACT_NUMBER')
        if not ZERO<=self.coupon_rate<=ONE or not ZERO<self.redemption_per_100<=Decimal('1e6'):
            raise ValueError('BOND_AMOUNT_RANGE')
        if type(self.period_months)is not int or self.period_months not in(0,6,12):raise ValueError('BOND_COUPON_PERIOD')
        if type(self.schedule)is not tuple or not 2<=len(self.schedule)<=1024 or any(type(d)is not date for d in self.schedule):
            raise ValueError('BOND_SCHEDULE')
        if self.schedule[0]!=self.start or self.schedule[-1]!=self.maturity or any(a>=b for a,b in zip(self.schedule,self.schedule[1:])):
            raise ValueError('BOND_SCHEDULE')
        if self.period_months==0:
            if self.coupon_rate!=0 or self.schedule!=(self.start,self.maturity)or(self.maturity-self.start).days>366:
                raise ValueError('BOND_DISCOUNT_TERM_UNSUPPORTED')
        elif any(d!=add_months(self.start,i*self.period_months)for i,d in enumerate(self.schedule)):
            raise ValueError('BOND_IRREGULAR_SCHEDULE_UNSUPPORTED')

    @property
    def cashflows(self):
        with localcontext()as c:
            c.prec=50
            coupon=HUNDRED*self.coupon_rate*Decimal(self.period_months)/12
            return tuple((day,coupon+(self.redemption_per_100 if day==self.maturity else ZERO))for day in self.schedule[1:])


def _timing(terms,settlement):
    if type(terms)is not ContractualBond or type(settlement)is not date:raise ValueError('BOND_TYPED_INPUT')
    if settlement<terms.start:raise ValueError('BOND_BEFORE_ACCRUAL')
    future=[(day,value)for day,value in terms.cashflows if day>settlement]
    if not future:raise ValueError('BOND_MATURED')
    if terms.period_months==0 or (terms.period_months==12 and len(future)==1):
        years=settlement.year-terms.start.year
        if add_months(terms.start,12*years)>settlement:years-=1
        annual_start=add_months(terms.start,12*years);annual_end=add_months(terms.start,12*(years+1))
        return 'SIMPLE',ONE,((Decimal((future[0][0]-settlement).days)/Decimal((annual_end-annual_start).days),future[0][1]),)
    frequency=Decimal(12//terms.period_months)
    next_day=future[0][0];index=terms.schedule.index(next_day);previous=terms.schedule[index-1]
    fraction=Decimal((next_day-settlement).days)/Decimal((next_day-previous).days)
    return 'COMPOUNDED',frequency,tuple((fraction+i,value)for i,(_,value)in enumerate(future))


def _price_and_sensitivity(mode,frequency,flows,yield_rate):
    if mode=='SIMPLE':
        time,value=flows[0];base=ONE+yield_rate*time
        if base<=0:raise ValueError('BOND_YIELD_DOMAIN')
        price=value/base
        return price,value*time/(base*base)
    base=ONE+yield_rate/frequency
    if base<=0:raise ValueError('BOND_YIELD_DOMAIN')
    price=sensitivity=ZERO
    for time,value in flows:
        check_budget()
        discount=base**(-time);present=value*discount
        price+=present;sensitivity+=present*time/(frequency*base)
    return price,sensitivity


def price_at_yield(terms,settlement,yield_rate):
    if type(yield_rate)is not Decimal or not yield_rate.is_finite():raise ValueError('BOND_EXACT_YIELD')
    with localcontext()as c:
        c.prec=50
        return _price_and_sensitivity(*_timing(terms,settlement),yield_rate)[0]


def effective_annual_metrics(terms, settlement, market):
    """Keep contractual discount timing and re-express the priced cashflows on one yield basis."""
    with arithmetic():
        mode, frequency, flows = _timing(terms, settlement)
        if mode != market['compounding'] or frequency != Decimal(market['frequency']):
            raise ValueError('BOND_PORTFOLIO_CONVENTION_MISMATCH')
        ytm = Decimal(market['ytm'])
        if mode == 'COMPOUNDED' and frequency == ONE:
            return dict(ytm=ytm, modified_duration=Decimal(market['modified_duration']),
                        dv01_per_100=Decimal(market['dv01_per_100']))
        base = ONE + ytm / frequency
        if mode == 'SIMPLE':
            years, _ = flows[0]
            base = ONE + ytm * years
            exponent = ONE / years
        else:
            exponent = frequency
            flows = tuple((periods / frequency, amount) for periods, amount in flows)
        effective, _ = evaluate_decimal(lambda: base ** exponent - ONE)
        # A rate rounded down to -100% cannot reproduce a positive dirty price.
        if effective is None or effective <= -ONE:
            return dict(ytm=None, modified_duration=None, dv01_per_100=None)

        def duration():
            price, sensitivity = _price_and_sensitivity('COMPOUNDED', ONE, flows, effective)
            return sensitivity / price

        def dv01():
            down_rate, up_rate = effective - BP, effective + BP
            if not -ONE < down_rate < effective < up_rate:
                raise ValueError('BOND_ANNUAL_DV01_DOMAIN')
            down, _ = _price_and_sensitivity('COMPOUNDED', ONE, flows, down_rate)
            up, _ = _price_and_sensitivity('COMPOUNDED', ONE, flows, up_rate)
            return (down - up) / 2

        return dict(ytm=effective, modified_duration=evaluate_decimal(duration)[0], dv01_per_100=evaluate_decimal(dv01)[0])


def calculate_market_metrics(terms,settlement,dirty_price):
    if type(dirty_price)is not Decimal or not dirty_price.is_finite()or not ZERO<dirty_price<=Decimal('1e6'):
        raise ValueError('BOND_PRICE_RANGE')
    with localcontext()as c:
        c.prec=50
        mode,frequency,flows=_timing(terms,settlement)
        if mode=='SIMPLE':
            time,value=flows[0];ytm=(value/dirty_price-ONE)/time
        else:
            lower=-frequency+Decimal('1e-12');upper=ONE
            for _ in range(20):
                if _price_and_sensitivity(mode,frequency,flows,upper)[0]<=dirty_price:break
                upper*=2
            else:raise ValueError('BOND_YIELD_NOT_BRACKETED')
            ytm=min(max(terms.coupon_rate,lower),upper)
            for _ in range(96):
                price,sensitivity=_price_and_sensitivity(mode,frequency,flows,ytm)
                difference=price-dirty_price
                if abs(difference)<=max(ONE,dirty_price)*Decimal('1e-25'):break
                if difference>0:lower=ytm
                else:upper=ytm
                candidate=ytm+difference/sensitivity
                ytm=candidate if lower<candidate<upper else(lower+upper)/2
            else:raise ValueError('BOND_YIELD_SOLVE_FAILED')
        price,sensitivity=_price_and_sensitivity(mode,frequency,flows,ytm)
        down=_price_and_sensitivity(mode,frequency,flows,ytm-BP)[0]
        up=_price_and_sensitivity(mode,frequency,flows,ytm+BP)[0]
        return dict(ytm=ytm,modified_duration=sensitivity/price,dv01_per_100=(down-up)/2,
            dirty_price=dirty_price,compounding=mode,frequency=frequency,version=VERSION)
