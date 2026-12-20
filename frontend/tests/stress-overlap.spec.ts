import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import { wire } from './fixtures/read'
import { comparison, overlap } from './fixtures/stress'
import contract from './fixtures/strategy-contract.json' with { type:'json' }

for (const width of [1440,390]) for (const theme of ['light','dark']) {
  test('stress, disclosures and evidence '+width+' '+theme,async({page})=>{
    await page.setViewportSize({width,height:900})
    await page.addInitScript(t=>localStorage.setItem('pam-theme',t),theme)
    const overview={...wire.assets.overview,strategy_version_id:contract.current.data.id}
    const stale={schema_version:1,scope:'ACCOUNT',state:'STALE',version:'1',
      generated_at:'2026-01-01T00:00:00Z',valid_until:'2026-01-02T00:00:00Z',reason:null}
    await installReads(page,{
      '/api/v1/overview/':{...overview,data:{...overview.data,data_status:'FRESH'},display_snapshot:stale},
      '/api/v1/strategies/current/':contract.current,'/api/v1/strategies/':contract.history,
      '/api/v1/finance/coverage/':{...overview,data:{net_assets:overview.data.personal_total,
        forecast:{state:'READY',reason:null,payments:[]}}},
      '/api/v1/portfolio/trial/scenarios/':{...overview,data:comparison},
    })
    let disclosed = false
    await page.route('**/equity/portfolio-disclosures/**',route=>{
      expect(route.request().method()).toBe('GET')
      return route.fulfill({json:{data:disclosed ? overlap : {status:'DISCLOSURES_MISSING'}}})
    })
    const fit=async()=>expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth ? [] :
      Array.from(document.querySelectorAll('main *')).filter(el=>el.getBoundingClientRect().right>innerWidth)
        .slice(0,12).map(el=>[el.tagName,el.className,el.getBoundingClientRect().right]))).toEqual([])
    await page.goto('/overview')
    const issues=page.locator('.issue-list')
    await expect(issues).toContainText('预测依据未确认')
    await expect(issues.locator('[data-state=GREEN],[data-issue-state=GREEN]')).toHaveCount(0)
    await expect(issues.locator('article')).toHaveCount(4)
    await fit()
    await page.getByRole('button',{name:/全资产持仓/}).click()
    await page.getByText('相关页面与资金操作').click()
    await page.locator('a[href*="scenario-comparison"]').click()
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme)
    const panel=page.locator('#scenario-comparison')
    const submitted=page.waitForRequest('**/portfolio/trial/scenarios/')
    await panel.getByRole('button',{name:'运行压力情景对比'}).click()
    expect((await submitted).postDataJSON()).toEqual({run_id:overview.run_id,data_generation:overview.data_generation,
      strategy_version_id:overview.strategy_version_id})
    await expect(panel.locator('article')).toHaveCount(6)
    await expect(panel).toContainText('缺少卖出全价')
    await expect(panel).toContainText('90071992547409.93')
    await expect(panel).toContainText('基准未通过复核')
    const pair=panel.locator('[data-scenario^=COMBINED]')
    expect(await pair.evaluateAll(cards=>cards[0]!.getBoundingClientRect().bottom<=cards[1]!.getBoundingClientRect().top)).toBe(true)
    await fit()
    await page.keyboard.press('Control+Shift+P')
    await expect(panel).toContainText('****')
    await expect(panel).not.toContainText('90071992547409.93')
    await expect(panel).not.toContainText('-3.45')
    await page.keyboard.press('Control+Shift+P')
    await page.goto('/equity#fund-overlap')
    const funds=page.locator('#fund-overlap')
    await expect(funds).toContainText('待补充披露 / 未知')
    await expect(funds).not.toContainText('0%')
    await expect(funds.locator('textarea,input[type=file]')).toHaveCount(0)
    disclosed = true
    await funds.getByRole('button',{name:'重新核验披露'}).click()
    await expect(funds).toContainText('未知权重 55.00%')
    await expect(funds).toContainText('重合下限 12.00%')
    await expect(funds).toContainText('代理组')
    await expect(funds.locator('.holdings summary')).toHaveCount(5)
    await expect(funds.locator('.concentration').first()).toHaveText('20.00%')
    await funds.locator('.holdings summary').first().click()
    await expect(funds.locator('.parts').first()).toBeVisible()
    await fit()
    await page.goto('/bonds')
    await expect(page.locator('.bond-basis')).toContainText('卖出价是银行向你买入的价格')
    await fit()
    await page.goto('/history')
    await page.getByRole('button',{name:'月度报告',exact:true}).click()
    await page.locator('[data-artifact]').click()
    await page.getByText('原件核验与更正',{exact:true}).click()
    await expect(page.getByText(/不回填当前压力情景/)).toBeVisible()
    await fit()
  })
}

test('switching account clears the trial and comparison',async({page})=>{
  await page.setViewportSize({width:1440,height:900})
  const overview={...wire.assets.overview,strategy_version_id:contract.current.data.id}
  await installReads(page,{
    '/api/v1/overview/':overview,'/api/v1/strategies/current/':contract.current,
    '/api/v1/strategies/':contract.history,'/api/v1/portfolio/trial/scenarios/':{...overview,data:comparison},
  })
  let owner=1
  await page.route('**/auth/session/',route=>route.fulfill({json:{authenticated:true,role:'INVESTOR',account_id:owner}}))
  await page.route('**/auth/logout/',route=>route.fulfill({json:{authenticated:false}}))
  await page.route('**/auth/login/',route=>{
    owner=2
    return route.fulfill({json:{authenticated:true}})
  })
  await page.goto('/strategy?tab=execution')
  await page.getByRole('button',{name:'展开试算',exact:true}).click()
  const field=page.locator('.trial-inputs input').first()
  await field.fill('5432.10')
  await page.locator('.automatic input').check()
  await page.getByRole('button',{name:'运行压力情景对比'}).click()
  await expect(page.locator('#scenario-comparison article')).toHaveCount(6)
  await page.getByRole('button',{name:'退出登录'}).click()
  await page.getByLabel('账户').fill('fixture-two')
  await page.getByLabel('密码',{exact:true}).fill('synthetic-only')
  await page.getByRole('button',{name:'登录',exact:true}).click()
  await expect(page).toHaveURL(/\/strategy$/)
  await page.locator('[data-strategy-tab="execution"]').click()
  await expect(field).toHaveValue('')
  await expect(page.locator('.automatic input')).not.toBeChecked()
  await expect(page.locator('#scenario-comparison article')).toHaveCount(0)
})
