export function planFixture(h=0,a=300) {
  const equity = {sp500:100,nasdaq100:0,china_low_vol_dividend:0}
  const groups = {equity:100,bond:200,gold:0}
  const stage = (values:Record<string,number>,total:number) => ({
    deficits_minor:values,shares_minor:values,budget_minor:total,demand_minor:total,
  })
  return {
    state:'READY',mode:h?'HYPOTHETICAL_INFLOW':'EXISTING_CASH',hypothetical_inflow_minor:h,
    parity_verified:h?null:true,executable_minor:300,handoff_executable_minor:a,
    handoff_legs_minor:{...equity,sp500:a===300?100:33,bond:a===300?200:67,gold:0,cash:h-a},
    plan:{buy_minor:groups,equity_minor:equity,q1_minor:{sp500:50},unallocated_minor:50},
    steps:{cash_total_minor:500,floor_cash_minor:100,tier1_gap_minor:0,tactical_reserved_minor:0,
      free_cash_minor:400,budget_minor:400,constraints_fresh:true,
      savings_split:h?{top_up_minor:h-400,tactical_minor:0,strategic_minor:400}:null,
      disabled_groups:['gold'],qdii_remaining_minor:{sp500:100,nasdaq100:0},
      limit_conflicts:[{reason:'FUND_BUCKET_CONFLICT',codes:['ABC'],buckets:['sp500','nasdaq100']}],
      allocation:{lower:stage({...groups,equity:150},350),midpoint:stage({equity:0,bond:0,gold:0},0)},
      equity:{lower:stage({...equity,sp500:150},150),midpoint:stage({...equity,sp500:0},0),
        us_cap:'0.75',us_cap_room_minor:150,before_cap_minor:equity}},
  }
}
export const comparisonFixture = {
  cash_delta_minor:900,baseline:{state:'READY',reason:null,exclusions:[],max_shortfall_minor:0,lowest_intraday_minor:'9007199254740993'},
  after:{state:'PARTIAL',reason:'DCA_CALENDAR_BUDGET_UNKNOWN',first_unknown_month:'2027-02',
    earliest_shortfall_date:'2027-01-03',earliest_shortfall_minor:100,max_shortfall_minor:300,
    lowest_intraday_minor:-300,exclusions:['BOND_BUY_CASHFLOWS_EXCLUDED']},
}
