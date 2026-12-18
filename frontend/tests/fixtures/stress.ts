export const comparison = {
  baseline_parity_ok:false, parity_mismatches:['coverage'], interruption_end_date:'2027-06-01',
  scenarios:['BASELINE','INCOME_INTERRUPTION','RATE_UP_150BP','EQUITY_DRAWDOWN_40',
    'COMBINED_WITH_DCA','COMBINED_PAUSE_DCA'].map(scenario => ({
    scenario,personal_total_minor:'9007199254740993', net_assets_minor:null,strategic_base_minor:3000,
    cash_available_minor:100,floor_shortfall_minor:null,eligible_bond_minor:500,
    coverage:{state:'PARTIAL',reason:'BONDS_EXCLUDED',exclusions:['BONDS_EXCLUDED'],
      horizon_end_date:'2027-01-10',max_shortfall_minor:scenario==='COMBINED_PAUSE_DCA'?450:560},
    exclusions:['BONDS_EXCLUDED'],caveats:[null],rate_shock_details:scenario==='RATE_UP_150BP' ? [
      {holding_id:'1',bond_code:'ABC',status:'SKIPPED',reason:'SELL_QUOTE_UNAVAILABLE'},
      {holding_id:'2',bond_code:'DEF',status:'REPRICED',reason:null,delta_minor:-345},
    ]:[],
  })),
}
export const overlap = {
  status:'PARTIAL',disclosed_coverage:'0.45',unknown_weight:'0.55',
  funds:[{fund_code:'A',disclosed_coverage:'0.5',unknown_weight:'0.5'}],
  pairs:[{fund_a:'A',fund_b:'B',overlap_lower_bound:'0.12'}],
  proxy:{disclosed_coverage:'0.2',unknown_weight:'0.8'},
  look_through:Array.from({length:11},(_,i)=>({market:'SH',security_id:'S'+i,portfolio_weight:'0.04'})),
}
