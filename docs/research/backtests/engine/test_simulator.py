import unittest
from datetime import date, timedelta
from dataclasses import replace, astuple

from simulator import Policy, Scenario, allocate, simulate
from interval_runner import PRESETS, sample, market, quantiles

START = date(2020,1,1)
P = Policy((1,0,0),(0,0,0),1,.5,10,-.1,.2,.6,1,0,126)
S = Scenario(10000,0,0,10000)


def path(xs, j=0, offsets=None):
    rows = []
    for d,x in zip(range(len(xs)) if offsets is None else offsets,xs):
        prices = [100.]*5
        prices[j] = x
        rows.append((START+timedelta(days=d), prices))
    return rows


def history(rows, p=P, s=S):
    log = []
    simulate(rows,p,s,log)
    return log


class CostAndQuota(unittest.TestCase):
    policy = replace(P, tact_split=0, tp=None, equity_weights=(1,0,0))

    def test_daily_drag_pending_weekend_and_new_cash(self):
        s = replace(S, savings=1000, buy_fees=(.0012,0,0,0,0),
                    annual_fees=(.0095,0,0,0,0))
        log = history(path([100,100,110,110], offsets=[0,1,4,31]), self.policy, s)
        factor = 1-.0095/365.2425
        self.assertAlmostEqual(log[0]['worth'], 9988)
        self.assertAlmostEqual(log[1]['worth'], 9988*factor)
        self.assertAlmostEqual(log[2]['worth'], 9988*1.1*factor**4)
        self.assertAlmostEqual(log[3]['worth'], 9988*1.1*factor**31+998.8)
        other = replace(self.policy, equity_weights=(0,1,0))
        self.assertAlmostEqual(history(path([100,100]), other, s)[1]['worth'], 10000)

    def test_tactical_drag_and_queued_cash(self):
        s = replace(S, daily_limit=100, buy_fees=(0,)*5, annual_fees=(.01,0,0,0,0))
        rows = path([100,80,80])
        self.assertAlmostEqual(history(rows, P, s)[2]['worth'], 10000-100*.01/365.2425)
        self.assertAlmostEqual(history(rows, self.policy, s)[1]['worth'],
                               9900+80*(1-.01/365.2425))

    def test_provider_schedule_and_initial_fifo(self):
        rows = path([100]*5, offsets=[0,1,31,32,33])
        s = replace(S, initial=500, savings=1000, daily_limit=200,
                    quota_schedule=((rows[1][0], (0,0)), (rows[2][0], (100,0)),
                                    (rows[3][0], (100,100))))
        log = []
        r = simulate(rows, self.policy, s, log, diagnostics=True)
        self.assertEqual([d['used'] for d in log], [200,0,100,200,200])
        self.assertEqual(r['queue_completion_days'], 4)
        self.assertEqual(r['queue_calendar_days'], 33)
        self.assertIsNone(simulate(rows[:3], self.policy, s, diagnostics=True)['queue_completion_days'])
        with self.assertRaises(ValueError):
            simulate(rows, self.policy, replace(s, quota_schedule=((START,(-1,)),)))


class PeakEntry(unittest.TestCase):
    policy = replace(P, tact_split=0, tp=None, equity_weights=(.5, 0, .5))
    scenario = replace(S, initial=24000, entry_months=12)

    def test_calendar_and_initial_only(self):
        rows = path([100]*3, offsets=[0, 1, 31])
        for months in (12, 24):
            p = replace(self.policy, targets=(.5,.4,.1))
            s = replace(self.scenario, savings=1000, entry_months=months)
            log = []
            simulate(rows,p,s,log,cash_index=[100,100,101])
            self.assertEqual(log[0]['strategic'][3:], [96*.9988,24*.9988])
            self.assertEqual(log[1]['staged'][0],6000-6000/months)
            self.assertAlmostEqual(log[2]['staged'][0],6000*(1-2/months)*1.01)
            self.assertAlmostEqual(log[2]['worth'],25000+(12000-12000/months)*.01
                                   -.0012*(12000+12000/months*2.01+1000))

    def test_crossing_rearm_and_priority(self):
        log = []
        rows = path([100,90,89,100,89,88], offsets=[0,1,2,3,4,31])
        simulate(rows,self.policy,replace(self.scenario,daily_limit=100),log,
                 cash_index=[1]*6)
        self.assertEqual([x['accelerated'] for x in log],[0,1,1,1,2,2])
        self.assertEqual(log[-1]['staged'],[8000,0,10000])
        self.assertEqual(log[-1]['earmark'][0],3400)
        self.assertTrue(all(x['used']==100 for x in log))

    def test_proxy_and_exhaustion(self):
        rows = [(date(2020,m,1),[100 if m==1 else 80]*5) for m in range(1,13)]
        log = history(rows,self.policy,self.scenario)
        self.assertAlmostEqual(log[1]['staged'][0],9000*1.02**(31/365.2425))
        self.assertEqual(log[10]['staged'],[0]*3)
        self.assertEqual(log[10]['strategic'],log[11]['strategic'])

    def test_recovery_and_open_interval(self):
        p = replace(self.policy,equity_weights=(1,0,0))
        for end, expected in [(13,5),(19,10)]:
            rows = path([100,110,90,120,130,90],offsets=[0,2,3,7,9,end])
            self.assertEqual(simulate(rows,p,S,diagnostics=True)['max_underwater_days'],expected)


class Accounting(unittest.TestCase):
    def test_floor_and_once_only(self):
        rows = path([100]*5,offsets=[0,1,31,32,60])
        log = history(rows, replace(P,tact_split=.05), Scenario(16000,1000,1000))
        self.assertEqual([x['split'] for x in log],[500,0,50,0,50])
        self.assertEqual(log[-1]['cash'],600)
        self.assertEqual((log[-1]['liquid'],log[-1]['short']),(2000,4000))
        self.assertAlmostEqual(log[-1]['worth'],18000-11400*.0012)

    def test_breach(self):
        rows = path([100]*3)
        for initial,gap in [(1500,500),(5000,0)]:
            r = simulate(rows,P,Scenario(initial,0,1000))
            self.assertEqual((r['survival_breach_days'],r['max_cash_shortfall']),(3,gap))
        r = simulate(rows,P,Scenario(10000,0,1000),expenses={rows[1][0]:700})
        self.assertEqual((r['survival_breach_days'],r['max_cash_shortfall']),(2,700))

    def test_no_sales_and_lower_first(self):
        p = replace(P,targets=(.5,.4,.1),lower=(.45,.35,.05),tact_split=0)
        self.assertEqual(allocate([600,0,0,300,90],10,p),[0,0,0,10,0])
        a,b = history(path([100,500],offsets=[0,31]),p,replace(S,savings=1000))
        self.assertEqual(a['strategic'][:3],b['strategic'][:3])
        self.assertGreater(b['strategic'][3],a['strategic'][3])
        self.assertEqual(b['buys'],0)

    def test_priority_and_skipped_cooldown(self):
        rows = path([100]+[80]*6)
        for limit in (500,490):
            log = history(rows,replace(P,tact_split=.5), Scenario(6000,0,0,limit))
            self.assertTrue(all(x['used'] <= limit for x in log))
            self.assertEqual(log[1]['strategic_used'],limit)
            self.assertEqual([x['buys'] for x in log],[0,0,0,0,1,1,1])
        self.assertEqual(history(rows,P,replace(S,daily_limit=0))[-1]['buys'],0)

    def test_minimum_and_cooldown(self):
        rows = path([100,90,90,90],offsets=[0,1,10,11])
        self.assertEqual(history(rows,P,replace(S,daily_limit=99))[-1]['buys'],0)
        self.assertEqual([x['buys'] for x in history(rows,P,replace(S,daily_limit=100))],[0,1,1,2])

    def test_peak_expires(self):
        rows = path([100,95,89])
        self.assertEqual(history(rows,replace(P,lookback_trading_days=2))[-1]['buys'],0)
        self.assertEqual(history(rows)[-1]['buys'],1)

    def test_cash_floor_and_single_cap(self):
        rows = path([100,80,80],offsets=[0,1,11])
        a = history(rows,replace(P,tact_cash_floor=.8))[-1]
        self.assertAlmostEqual(a['cash'],8000)
        b = history(rows,replace(P,single_asset_cap=.2))[-1]
        self.assertAlmostEqual(b['positions'][0]/b['worth'],.2)
        self.assertEqual(b['buys'],1)

    def test_lags_profit_fees_and_conservation(self):
        for j,confirm,settle in [(0,2,5),(2,1,3)]:
            log = history(path([100,80]+[120]*9,j))
            sale = 1+confirm
            paid = sale+settle
            self.assertEqual(log[sale-1]['pending'],1)
            self.assertEqual(log[sale-1]['sales'],0)
            gross = 5000*.9988*1.5
            net = gross*.995
            self.assertAlmostEqual(log[sale]['fees'],6+gross*.005)
            self.assertAlmostEqual(log[sale]['receivable'],net)
            self.assertEqual(log[paid-1]['returned'],0)
            self.assertEqual(log[paid-1]['cash'],5000)
            self.assertAlmostEqual(log[paid]['returned'],(net-5000)*.6)
            self.assertAlmostEqual(log[paid]['worth'],5000+net-(net-5000)*.6*.0012)
            self.assertAlmostEqual(log[paid]['receivable'],0)

    def test_thirty_day_boundary(self):
        for age in (29,30):
            rows = path([100,80,80,120],2,[0,1,2,2+age])
            self.assertAlmostEqual(history(rows)[-1]['fees'],6+(7491*.005 if age<30 else 0))

    def test_goal_and_rearm(self):
        rows = path([100,97,75,75],offsets=[0,1,2,31])
        for rearm in (True,False):
            log = history(rows,replace(P,tact_split=.05),Scenario(10000,100,0,10000,10000,rearm))
            self.assertEqual([r['paused'] for r in log],[True,True,not rearm,not rearm])
            self.assertEqual(log[-1]['split'],5 if rearm else 0)


class Intervals(unittest.TestCase):
    def test_sampling(self):
        for bounds in PRESETS.values():
            policies = sample(bounds)
            self.assertEqual(policies,sample(bounds))
            self.assertEqual(len(set(policies)),36)
            for p in policies:
                self.assertAlmostEqual(sum(p.targets),1)
                for i,(x,(lo,hi)) in enumerate(zip((*p.targets,*astuple(p)[2:]),bounds)):
                    self.assertTrue(lo <= (x if i in (5,11) else x*100) <= hi)

    def test_quantiles(self):
        self.assertEqual(quantiles([10,0]),dict(P10=1,P50=5,P90=9))

    def test_shock(self):
        base = market('R3 RateShock')
        tail = market('S1 Tail')
        self.assertEqual(base[0],tail[0])
        for x,y,m in zip(base[-1][1],tail[-1][1],(.45,.45,.45,.85,1)):
            self.assertAlmostEqual(y,x*m)
        r = simulate(tail,sample(PRESETS['Aggressive'])[0])
        self.assertEqual((r['survival_breach_days'],r['max_cash_shortfall']),(0,0))


class BalancedRoundTwo(unittest.TestCase):
    def test_hold_even_after_rebound(self):
        rows = path([100, 80] + [150]*12)
        a = history(rows, replace(P, tp=None))[-1]
        self.assertEqual((a['buys'], a['sales'], a['returned'], a['receivable']), (1,0,0,0))
        self.assertAlmostEqual(a['positions'][0], 5000*.9988*150/80)
        self.assertEqual(history(rows)[-1]['sales'], 1)

    def test_barbell(self):
        from round2 import barbell
        rows = [(START, [1]*5, 100,100,100),
                (START+timedelta(days=365), [2]*5, 101,105,90)]
        for anchor in (.4,.6):
            for spread in (0.,.004):
                expected = anchor*1.01 + (1-anchor)*.975*(1+spread)**(365/365.2425)
                prices = barbell(rows,anchor,spread)[1][1]
                self.assertAlmostEqual(prices[3], expected)
                self.assertEqual(prices[:3]+prices[4:], [2]*4)

    def test_income_stop_and_recovery(self):
        from round2 import STOP
        rows = [(date(2021+i//12, i%12+1, 1), [100]*5) for i in range(11,31)]
        log = []
        r = simulate(rows, P, Scenario(savings=2500, income_stop=STOP), log)
        self.assertEqual([d['remaining'] for d in r['draws']], [25000,20000,15000,10000,5000,0])
        self.assertEqual((r['unpaid_cny'], r['recovered']), (0,'2023-06-01'))
        self.assertEqual(log[2]['short'], 20000)
        self.assertEqual(log[6]['worth'], 470000)
        self.assertTrue(all(x['cash']==470000 and x['split']==0 for x in log[1:19]))
        self.assertEqual(log[19]['split'], 2500)
        self.assertAlmostEqual(r['annual_twr'], 0)

    def test_paired_inputs(self):
        from round2 import samples
        draws = list(samples())
        self.assertEqual({s for _,_,s,_ in draws}, {2000,2500,3000})
        for _,p,s,w in draws:
            self.assertTrue(2000 <= s <= 3000 and .4 <= w <= .6)
            orders = allocate([0]*5, 10000, p)
            for amount, weight in zip(orders, (.45,.20,.35)):
                self.assertAlmostEqual(amount, 10000*p.targets[0]*weight)


class Diagnostics(unittest.TestCase):
    def test_queue_interest(self):
        p = replace(P, tact_split=0, equity_weights=(1,0,0))
        s = replace(S, daily_limit=100, queue='queue_mmf_shortbond')
        rows = path([100,100], offsets=[0,3])
        log = []
        r = simulate(rows,p,s,log,diagnostics=True)
        interest = 9900*(1.02**(3/365.2425)-1)
        self.assertAlmostEqual(r['queue_interest_cny'], interest)
        self.assertAlmostEqual(log[-1]['earmark'][0], 9800+interest)
        self.assertAlmostEqual(r['final_cny'], 10000+interest-200*.0012)

    def test_overflow(self):
        p = replace(P, tact_split=0, equity_weights=(.45,.2,.35))
        s = replace(S, daily_limit=100, queue='queue_overflow_dividend')
        a,b = history(path([100,200],2),p,s)
        self.assertEqual((a['used'],b['used'],sum(a['earmark'])), (100,0,0))
        self.assertAlmostEqual(a['strategic'][2]*100,9900*.9988)
        self.assertAlmostEqual(b['worth'],19900*.9988)

    def test_next_close(self):
        p = replace(P,tp=None)
        s = replace(S,lag=1)
        rows = path([100,80,120,150],offsets=[0,1,4,5])
        log = history(rows,p,s)
        self.assertEqual([r['buys'] for r in log],[0,0,1,1])
        self.assertAlmostEqual(log[-1]['positions'][0],5000*.9988*150/120)
        self.assertEqual(history(rows[:2],p,s)[-1]['fees'],0)
        a,b = history(rows[:2],replace(p,tact_split=0,equity_weights=(1,0,0)),s)
        self.assertEqual(a['fees'],0)
        self.assertAlmostEqual(b['strategic'][0],10000*.9988/80)

    def test_emergency(self):
        from round2 import STOP
        rows = [(date(2021+i//12,i%12+1,1),[100]*5) for i in range(11,35)]
        for months, unpaid, recovery in [(6,10000,'2023-06-01'),(8,0,'2023-10-01')]:
            s = Scenario(savings=2500,income_stop=STOP,reserve_months=months)
            r = simulate(rows,P,s,expenses={date(2022,3,1):10000})
            self.assertEqual(r['draws'][2]['short'],15000)
            self.assertEqual((r['unpaid_cny'],r['recovered']), (unpaid,recovery))
            self.assertEqual(r['max_cash_shortfall'],10000)
            self.assertAlmostEqual(r['annual_twr'],0)



class RoundThree(unittest.TestCase):
    def test_design(self):
        from collections import Counter
        from statistics import correlation
        from round2 import samples
        for bounds in PRESETS.values():
            draws = list(samples(bounds))
            self.assertEqual(Counter((s,w) for _,_,s,w in draws),
                             {(s,w):4 for s in (2000,2500,3000) for w in (.4,.5,.6)})
            cols = list(zip(*[(s,w,*p.targets,*astuple(p)[2:-1]) for _,p,s,w in draws]))
            for i,col in enumerate(cols):
                for j in range(i):
                    if 2 <= j < i <= 4:
                        continue  # compositional weights
                    self.assertLess(abs(correlation(col,cols[j])),.25)

    def test_quarterly_cost_and_shock(self):
        from round3 import quarterly
        rows = [(date(2021,11,1),[1]*5,1,1,1),
                (date(2021,12,1),[1]*5,2,1,1),
                (date(2022,1,4),[1]*5,2,1,1)]
        prices = quarterly(rows,.5,.5)
        self.assertEqual(prices[1][1][3],1.5)
        self.assertAlmostEqual(prices[2][1][3],1.5-.25*.0005)
        shocked = quarterly(rows,.5,.5,0,.015,.01)
        self.assertAlmostEqual(shocked[-1][1][3],1+.25*(2-13*.025))

    def test_fx(self):
        from round3 import fx_shock
        rows = [(date(2022,1,i),[100]*5,100,100,100) for i in (3,4,5)]
        for f in (-.15,.15):
            path = fx_shock(rows,f)
            self.assertEqual(path[0],rows[0])
            for _,p,s,m,l in path[1:]:
                self.assertEqual([p[0],p[1],l],[100*(1+f)]*3)
                self.assertEqual([*p[2:],s,m],[100]*5)

    def test_haircut_and_external_flow(self):
        from round2 import STOP
        rows = [(date(2021+i//12,i%12+1,1),[100]*5) for i in range(11,35)]
        for months,unpaid,loss in [(6,10400,400),(8,600,600)]:
            s = Scenario(savings=2500,income_stop=STOP,reserve_months=months,short_haircut=.02)
            r = simulate(rows,P,s,expenses={date(2022,3,1):10000})
            self.assertAlmostEqual(r['unpaid_cny'],unpaid)
            self.assertAlmostEqual(r['haircut_cny'],loss)
            self.assertLess(r['annual_twr'],0)
            self.assertAlmostEqual(sum(d['short']+d['cash'] for d in r['draws'])+unpaid,40000)

    def test_walk_forward(self):
        from round3 import folds
        windows = list(folds())
        self.assertEqual(len(windows),19)
        for i,(train,test) in enumerate(windows,2002):
            self.assertEqual(train,(f'{i}-01-01',f'{i+4}-12-31'))
            self.assertEqual(test,(f'{i+5}-01-01',f'{i+6}-12-31'))
            self.assertLess(train[-1],test[0])

    def test_duration(self):
        rows = path([100,80,75,70])
        r = simulate(rows,replace(P,alpha=1,tp=None),S,diagnostics=True)
        self.assertEqual(r['depleted_sessions'],3)
        pure = simulate(rows,replace(P,tact_split=0),S,diagnostics=True)
        self.assertEqual(pure['depleted_sessions'],0)


if __name__ == '__main__':
    unittest.main()
