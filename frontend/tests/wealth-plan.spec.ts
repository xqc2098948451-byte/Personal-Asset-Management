import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import { wire } from './fixtures/read'
import { comparisonFixture, planFixture } from './fixtures/trial-plan'
import contract from './fixtures/strategy-contract.json' with { type:'json' }
import configuration from './fixtures/strategy-v4.json' with { type:'json' }

for (const width of [1440,390]) for (const theme of ['light','dark']) {
  test('wealth bridge, performance and partial allocation '+width+' '+theme,async({page})=>{
    await page.setViewportSize({width,height:900})
    await page.addInitScript(t=>localStorage.setItem('pam-theme',t),theme)
    const current={...contract.current,data:{...contract.current.data,schema_version:4,configuration}}
    const overview={...wire.assets.overview,strategy_version_id:current.data.id}
    const rows=Object.fromEntries(['equity','bond','gold','cash','sp500','nasdaq100','china_low_vol_dividend'].map(k=>[k,{weight:'0.1'}]))
    const before={rows,personal_total:'100',strategic_base:'80',us_share:'0.6',over_cap:false,floor_shortfall:'0'}
    const metric={...overview.data.personal_total,state:'EVALUATED',value:'0.02',unit:'RATIO'}
    const performance={...wire.assets.overview,data:{
      window:'ALL',convention:'EOD_EXTERNAL_FLOW',twr:metric,annualized_mwr:metric,max_drawdown:metric,
      peak_date:null,trough_date:null,recovery_date:null,duration_days:null,unrecovered_days:null,
      start_date:'2026-01-01',end_date:'2026-01-02',unattributed_cash_change:'123.45',
      benchmarks:[{name:'示例',currency:'USD',price_only:true,curve:[]}],
      curve:[{date:'2026-01-01',twr:'0'},{date:'2026-01-02',twr:'0.02'}],
    }}
    const fit=async()=>expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    const original=wire.history.snapshot_original
    const period_review={
      opening_period:'2026-09',closing_period:'2026-10',opening_date:'2026-09-30',closing_date:'2026-10-31',
      opening_hash:null,movement_after:'2026-09-30',cash_movements:{SALARY:'345.67'},unexplained_cash_change:'0',
      liabilities:null,assets:[{scope:'cash',opening:'0',closing:'345.67',change:'345.67',strategy_weight:null,target:null,status:null}],
      totals:{gross:{closing:'345.67',change:'345.67'},net:{closing:null,change:null}},
    }
    await installReads(page,{'/api/v1/performance/?window=ALL':performance,
      ['/api/v1/history/snapshots/'+original.data.artifact_id+'/']:{...original,data:{...original.data,period_review}}})
    await page.goto('/overview')
    await page.getByRole('button',{name:'使用以来'}).click()
    await page.locator('.analysis-switch button').last().click()
    await expect(page.locator('.performance')).toContainText('ACT/365')
    await expect(page.locator('.performance')).toContainText('123.45')
    await fit()
    await page.keyboard.press('Control+Shift+P')
    await expect(page.locator('.performance')).not.toContainText('123.45')
    await page.goto('/history')
    await page.getByRole('button',{name:'月度报告',exact:true}).click()
    await page.locator('[data-artifact]').click()
    await expect(page.locator('.attribution')).toContainText('F + I + R')
    await expect(page.locator('.attribution')).toContainText('部分依据缺失')
    await expect(page.locator('.attribution')).toContainText('****')
    await expect(page.locator('.attribution')).not.toContainText('345.67')
    await expect.poll(()=>page.getByRole('dialog').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true)
    await fit()
    await page.keyboard.press('Control+Shift+P')
    await installReads(page,{
      '/api/v1/overview/':overview,'/api/v1/strategies/current/':current,'/api/v1/strategies/':contract.history,
      '/api/v1/strategies/capital/':{...overview,data:{assessment_id:'fixture',current:true,phase:'ACTIVE',can_confirm:false,
        report:{floor:{state:'UNKNOWN'},plan:planFixture().plan,tactical_reserved_minor:0,tactical_frozen:true}}},
      '/api/v1/portfolio/trial/':{...overview,data:{before,after:before,floor_delta:'0',coverage_comparison:comparisonFixture}},
    })
    await page.route('**/portfolio/trial/plan/',route=>{
      const body=route.request().postDataJSON()
      return route.fulfill({json:{...overview,data:planFixture(body?.hypothetical_inflow==='10'?1000:0,body?.handoff_amount==='1'?100:300)}})
    })
    await page.goto('/strategy')
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme)
    await page.locator('.capital-alert button').click()
    await page.locator('.workbench select').selectOption('HYPOTHETICAL_INFLOW')
    await page.locator('.workbench .plan-controls input').fill('10')
    await page.getByRole('button',{name:'测算分配'}).click()
    await page.locator('.budget summary').click()
    await expect(page.locator('.budget')).toContainText('限额归属冲突')
    await page.locator('.budget input').fill('1')
    await page.getByRole('button',{name:'一键填入试算'}).click()
    await expect(page.locator('.automatic input')).not.toBeChecked()
    const posted=page.waitForRequest(r=>r.url().endsWith('/portfolio/trial/'))
    await page.getByRole('button',{name:'开始试算'}).click()
    expect((await posted).postDataJSON()).toMatchObject({include_coverage:true,cash:'9.00'})
    await expect(page.locator('.coverage')).toContainText('2027-02')
    await fit()
    await page.keyboard.press('Control+Shift+P')
    await expect(page.locator('.coverage')).toContainText('****')
    await expect(page.locator('.coverage')).not.toContainText('90071992547409.93')
    await expect(page.locator('.budget input')).toHaveAttribute('type','password')
    await fit()
  })
}
