"""Daily CNY accounting. Price vector: US broad, US tech, domestic, bond, gold."""
from collections import deque
from dataclasses import dataclass


MIN_ORDER = 100
BUY_FEE = .0012
SELL_FEE = .005
CONFIRM = (2, 2, 1, 1, 1)
SETTLE = (5, 5, 3)
YEAR_DAYS = 365.2425
GROUPS = ((0, 1, 2), (3,), (4,))


@dataclass(frozen=True)
class Scenario:
    initial: float = 500000
    savings: float = 8000
    monthly_expense: float = 5000
    daily_limit: float = 3000
    goal: float = 3000000
    rearm: bool = True
    income_stop: tuple = ()  # (year, month) pairs
    reserve_months: int = 6
    queue: str = 'idle_zero_cash'
    lag: int = 0  # trading sessions, hold mode only
    entry_months: int = 1
    buy_fees: tuple = (BUY_FEE,) * 5
    annual_fees: tuple = (0.,) * 5
    quota_schedule: tuple = ()  # ascending (effective date, tuple of provider caps)
    short_haircut: float = 0.
    bucket_limits: tuple | None = None  # sp500, ndx100. Overrides shared quota and schedule.


def quota(day, scenario):
    for start, caps in reversed(scenario.quota_schedule):
        if day >= start:
            return sum(caps)
    return scenario.daily_limit


@dataclass(frozen=True)
class Policy:
    targets: tuple
    lower: tuple
    tact_split: float
    alpha: float
    cooldown_days: int
    dd_trigger: float
    tp: float | None
    backflow: float
    single_asset_cap: float
    tact_cash_floor: float
    lookback_trading_days: int
    equity_weights: tuple = (1/3, 1/3, 1/3)


def allocate(values, inflow, policy):
    """Reserve inflow for underweight buckets, repairing lower bounds first."""
    total = sum(values) + inflow
    orders = [0.] * 5
    for weights in (policy.lower, policy.targets):
        gaps = [max(0., total*w - sum(values[j]+orders[j] for j in group))
                for w, group in zip(weights, GROUPS)]
        need = sum(gaps)
        if need:
            ratio = min(1., inflow/need)
            for gap, group in zip(gaps, GROUPS):
                for j in group:
                    orders[j] += gap*ratio*(policy.equity_weights[j] if j < 3 else 1.)
            inflow = max(0., inflow-need)
    return orders


def simulate(rows, p, s=Scenario(), trace=None, expenses=None, *, diagnostics=False,
             cash_index=None):
    """rows = sorted (date, prices). Optional extraordinary cash calls by date."""
    if not rows or s.initial <= 0 or min(s.savings, s.monthly_expense, s.daily_limit) < 0:
        raise ValueError("Invalid scenario")
    caps = s.bucket_limits
    if caps is not None and (not isinstance(caps, tuple) or len(caps) != 2 or
                             not all(isinstance(c, (int, float)) and 0 <= c < float('inf')
                                     for c in caps)):
        raise ValueError("Invalid bucket limits")
    # Both buckets debit slot zero in shared mode.
    slot = (0, 0) if caps is None else (0, 1)
    if s.queue not in ('idle_zero_cash', 'queue_mmf_shortbond', 'queue_overflow_dividend'):
        raise ValueError(s.queue)
    if not 0 <= s.short_haircut < 1 or s.reserve_months < 2 or s.lag not in (0, 1) or (s.lag and p.tp is not None):
        raise ValueError("Invalid reserve or execution mode")
    if s.entry_months not in (1, 12, 24) or (s.entry_months > 1 and s.lag):
        raise ValueError("Invalid entry schedule")
    if cash_index is not None and len(cash_index) != len(rows):
        raise ValueError("Cash index must align with rows")
    for rates in (s.buy_fees, s.annual_fees):
        if len(rates) != 5 or not all(0 <= r < 1 for r in rates):
            raise ValueError("Invalid asset fees")
    for k, (start, providers) in enumerate(s.quota_schedule):
        if (k and start <= s.quota_schedule[k-1][0]) or not all(0 <= c < float('inf') for c in providers):
            raise ValueError("Invalid quota schedule")
    charged = [(j, 1-r/YEAR_DAYS) for j,r in enumerate(s.annual_fees) if r]
    backlog = None
    completion = completion_calendar = None
    staged = [0.] * 3
    tranches = [s.entry_months] * 3
    below = [False] * 3
    accelerated = underwater = 0
    high_day = rows[0][0]
    short_target = (s.reserve_months-2)*s.monthly_expense
    liquid = min(s.initial, 2*s.monthly_expense)
    short = min(s.initial-liquid, short_target)
    free = s.initial-liquid-short
    earmark = [0.] * 5
    strategic = [0.] * 5
    tactical = [0.] * 3
    lots = [[] for _ in tactical]
    peaks = [deque() for _ in tactical] if p.tact_split or s.entry_months > 1 else []
    cooldown = [-100000] * 3
    pending, proceeds = deque(), {}
    cash = receivable = fees = returned = contributions = 0.
    breach = buys = sales = paused_days = 0
    worst = max_dd = 0.
    paused = False
    previous = s.initial
    nav = high = 1.
    month = None
    draws = []
    unpaid = haircut_loss = 0.
    recovered = None
    interest = overflow = idle = initial_tactical = 0.
    depleted = None
    depleted_duration = 0
    deferred = []

    def fill(j, amount):
        nonlocal cash, daily_fees, buys
        cash -= amount
        daily_fees += amount*s.buy_fees[j]
        units = amount*(1-s.buy_fees[j])/prices[j]
        tactical[j] += units
        tv[j] += units*prices[j]
        pending.append((i+CONFIRM[j], j, units, amount, True))
        cooldown[j] = ordinal
        buys += 1

    for i, (day, prices) in enumerate(rows):
        ordinal = day.toordinal()
        if i and day <= rows[i-1][0]:
            raise ValueError("Dates must increase")
        # Net fund NAV embeds ongoing costs for all units, including pending buys.
        # Use the original market series for drawdown signals.
        market_prices = prices
        if charged and i:
            prices = list(prices)
            elapsed = (day-rows[0][0]).days
            for j, factor in charged:
                prices[j] *= factor**elapsed
        # Pending subscriptions carry price exposure from order NAV.
        for _ in range(len(pending)):
            due, j, units, cost, tact = pending.popleft()
            if due > i:
                pending.append((due, j, units, cost, tact))
            elif tact:
                lots[j].append((units, cost, ordinal))
        inflow = 0.
        for net, transfer in proceeds.pop(i, ()):
            receivable -= net
            cash += net-transfer
            inflow += transfer
            returned += transfer

        new_month = i and (day.year, day.month) != month
        month = (day.year, day.month)
        external = s.savings if new_month else 0.
        call = expenses.get(day, 0.) if expenses else 0.
        if new_month and month in s.income_stop:
            due = s.monthly_expense + call
            call = 0.
            from_cash = min(liquid, due)
            gross = min(short, (due-from_cash)/(1-s.short_haircut))
            from_short = gross*(1-s.short_haircut)
            haircut_loss += gross-from_short
            liquid -= from_cash
            short -= gross
            unpaid += max(0., due-from_cash-from_short)
            external = -from_cash-from_short
            draws.append(dict(day=str(day), due=due, cash=from_cash, short=from_short,
                              short_face=gross, remaining=liquid+short))
        liquid -= call
        funds = max(0., external) + (free if not i else 0.)
        if funds:
            for_cash = min(funds, max(0., 2*s.monthly_expense-liquid))
            liquid += for_cash
            funds -= for_cash
            for_short = min(funds, max(0., short_target-short))
            short += for_short
            funds -= for_short
        gap = max(0., 2*s.monthly_expense-liquid)
        worst = max(worst, gap)
        breach += int(gap > 1e-8 or short+1e-8 < short_target)
        if draws and recovered is None and month > max(s.income_stop) and (
                liquid+short >= s.reserve_months*s.monthly_expense-1e-8):
            recovered = str(day)

        if i and s.queue == 'queue_mmf_shortbond':
            rate = 1.02**((day-rows[i-1][0]).days/365.2425)-1
            for j in (0, 1):
                earned = earmark[j]*rate
                interest += earned
                earmark[j] += earned
        if s.entry_months > 1 and i and any(staged):
            factor = (cash_index[i]/cash_index[i-1] if cash_index is not None
                      else 1.02**((day-rows[i-1][0]).days/365.2425))
            staged = [v*factor for v in staged]
        sv = [u*x + a for u,x,a in zip(strategic, prices, earmark)]
        # Include reserved equity in allocation gaps, but keep it out of today's orders.
        for j, value in enumerate(staged):
            sv[j] += value
        tv = [u*x for u,x in zip(tactical, prices)]
        worth = liquid+short+funds+sum(sv)+sum(tv)+cash+receivable+inflow
        if worth >= s.goal:
            paused = True
        elif s.rearm and worth <= .95*s.goal:
            paused = False
        paused_days += paused
        split = 0. if paused else funds*p.tact_split
        if not i:
            initial_tactical = split
        contributions += split
        cash += split
        inflow += funds-split
        additions = allocate(sv, inflow, p) if inflow else ()
        if not s.lag:
            for j, add in enumerate(additions):
                earmark[j] += add

        drawdowns = []
        for j, window in enumerate(peaks):
            x = market_prices[j]
            while window and window[0][0] <= i-p.lookback_trading_days:
                window.popleft()
            while window and window[-1][1] <= x:
                window.pop()
            window.append((i,x))
            dd = x/window[0][1]-1
            drawdowns.append(dd)
            if s.entry_months > 1 and tranches[j]:
                if not i:
                    staged[j], earmark[j] = earmark[j], 0.
                hit = dd <= p.dd_trigger+1e-12
                regular = int(not i or new_month)
                extra = int(hit and not below[j] and tranches[j] > regular)
                below[j] = hit
                count = regular + extra
                if count and staged[j]:
                    # Equal principal slices with their accrued yield.
                    amount = staged[j]*(count/tranches[j])
                    staged[j] -= amount
                    earmark[j] += amount
                    tranches[j] -= count
                    accelerated += extra

        if not i and diagnostics and s.entry_months == 1:
            backlog = additions[:2] or [0., 0.]
        remaining = list(caps) if caps is not None else [quota(day, s)]
        limit = sum(remaining)
        daily_fees = 0.
        for j, amount in enumerate(earmark):
            if j < 2:
                amount = min(amount, remaining[slot[j]])
                if s.queue == 'queue_overflow_dividend':
                    excess = earmark[j] - (amount if amount >= MIN_ORDER else 0.)
                    earmark[j] -= excess
                    earmark[2] += excess
                    overflow += excess
            if amount < MIN_ORDER:
                continue
            if j < 2:
                remaining[slot[j]] -= amount
                if backlog is not None:
                    backlog[j] = max(0., backlog[j]-amount)
            earmark[j] -= amount
            units = amount*(1-s.buy_fees[j])/prices[j]
            strategic[j] += units
            pending.append((i+CONFIRM[j], j, units, amount, False))
            daily_fees += amount*s.buy_fees[j]
        if backlog is not None and sum(backlog) <= 1e-8:
            completion = i+1
            completion_calendar = (day-rows[0][0]).days+1
            backlog = None
        strategic_used = limit-sum(remaining)
        signals = []
        for j, dd in enumerate(drawdowns):
            if p.tp is not None and lots[j]:
                x = prices[j]
                units = sum(l[0] for l in lots[j])
                basis = sum(l[1] for l in lots[j])
                gross = units*x
                if gross >= max(MIN_ORDER, basis*(1+p.tp)):
                    fee = sum(u*x*SELL_FEE for u,_,d in lots[j] if ordinal-d < 30)
                    net = gross-fee
                    proceeds.setdefault(i+SETTLE[j], []).append(
                        (net, max(0., net-basis)*p.backflow))
                    receivable += net
                    daily_fees += fee
                    tactical[j] -= units
                    tv[j] = tactical[j]*x
                    lots[j].clear()
                    sales += 1
                    continue
            if dd <= p.dd_trigger+1e-12 and ordinal-cooldown[j] >= p.cooldown_days:
                signals.append((dd,j))
        if s.lag:
            # Only yesterday's orders can fill. Settlement and cooldown start at fill.
            for j, amount in deferred:
                if j < 2:
                    amount = min(amount, remaining[slot[j]])
                if amount < MIN_ORDER:
                    continue
                if j < 2:
                    remaining[slot[j]] -= amount
                fill(j, amount)
            deferred = []
            for j, add in enumerate(additions):
                earmark[j] += add
        used = limit-sum(remaining)
        budget = cash
        projected = tv[:] if signals else tv
        if s.lag:
            # Reserve next close's strategic orders before sizing deferred trades.
            remaining = (list(caps) if caps is not None else
                         [quota(rows[i+1][0], s) if i+1 < len(rows) else limit])
            for j, queued in enumerate(earmark[:2]):
                amount = min(queued, remaining[slot[j]])
                if amount >= MIN_ORDER:
                    remaining[slot[j]] -= amount
        for _, j in sorted(signals):
            if ordinal-cooldown[j] < p.cooldown_days:
                continue
            pool = sum(projected)+budget+receivable
            room = (pool*p.single_asset_cap-projected[j])/(1-s.buy_fees[j]*(1-p.single_asset_cap))
            amount = min(budget*p.alpha, room, budget-pool*p.tact_cash_floor,
                         remaining[slot[j]] if j < 2 else budget)
            if amount < MIN_ORDER:
                continue
            if j < 2:
                remaining[slot[j]] -= amount
            budget -= amount
            projected[j] += amount*(1-s.buy_fees[j])
            if s.lag:
                deferred.append((j, amount))
                continue
            fill(j, amount)

        if not s.lag:
            used = limit-sum(remaining)
        if diagnostics and initial_tactical:
            if cash < .1*initial_tactical:
                if depleted is None:
                    depleted = i
                depleted_duration += 1
            idle += cash/(sum(tv)+cash+receivable)
        fees += daily_fees
        worth -= daily_fees
        nav *= (worth-external+call)/previous
        previous = worth
        if nav < high or (i and rows[i-1][0] > high_day):
            underwater = max(underwater, (day-high_day).days)
        if nav >= high:
            high, high_day = nav, day
        max_dd = max(max_dd, 1-nav/high)
        if trace is not None:
            trace.append(dict(day=str(day), worth=worth, cash=cash, short=short, liquid=liquid,
                              staged=staged[:], accelerated=accelerated,
                              split=split, paused=paused, returned=returned, pending=len(pending),
                              receivable=receivable, buys=buys, sales=sales, fees=fees,
                              strategic_used=strategic_used, used=used,
                              positions=tv[:], strategic=strategic[:], earmark=earmark[:]))
    years = (rows[-1][0]-rows[0][0]).days/365.2425
    result = dict(final_cny=worth, annual_twr=nav**(1/years)-1 if years else 0.,
                max_drawdown=max_dd, survival_breach_days=breach, max_cash_shortfall=worst,
                fees_cny=fees, buys=buys, sales=sales, backflow_cny=returned,
                tactical_in_cny=contributions, paused_days=paused_days)
    if s.income_stop:
        result.update(haircut_cny=haircut_loss, draws=draws, unpaid_cny=unpaid, recovered=recovered)
    if diagnostics:
        result.update(queue_completion_days=completion,
                      queue_calendar_days=completion_calendar,
                      max_underwater_days=underwater, accelerated=accelerated,
                      underwater_at_end=nav < high,
                      queue_interest_cny=interest, overflow_cny=overflow,
                      depletion_days=depleted, depleted_sessions=depleted_duration, avg_idle_ratio=idle/len(rows) if initial_tactical else None)
    return result

