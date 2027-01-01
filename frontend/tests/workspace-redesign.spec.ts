import {test,expect} from '@playwright/test'
import {installReads} from './read-support'
import {clone,wire} from './fixtures/read'
import {quotedBonds} from './fixtures/bond-quotes'
import {researchBody} from './fixtures/dividend'
import goldPool from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with {type:'json'}
import strategy from './fixtures/strategy-contract.json' with {type:'json'}

async function reads(page:Parameters<typeof installReads>[0]){
 const gold=clone(wire.assets.gold)
 for(const [metric,value] of [[gold.data.market_value,'21240'],[gold.data.total_cost,'20100'],
   [gold.data.unrealized_pl,'1140'],[gold.data.unrealized_return,'0.0567164']] as const) {
   Object.assign(metric,{value,state:'EVALUATED',not_evaluated_reason:null})
 }
 const bonds=clone(wire.assets.bonds),quotes=quotedBonds();quotes.data[0]!.type='TREASURY'
 const cash=clone(wire.assets.cash),health=clone(wire.assets.health)
 Object.assign(cash.data,{cash_budget:{month:'2026-10',basis:'CONFIRMED',total_minor:10000,balance_minor:50000,
   remaining_fixed_minor:4000,remaining_dca_minor:1000,available_minor:45000,
   items:[{name:'合成固定支出',amount_minor:10000,remaining_minor:4000}]}})
 Object.assign(health.data.collectors,{lanes:[{lane:'fund-nav',name:'合成基金净值',status:'UNCHANGED',
   reason:null,scheduled_slot:null,next_slot:'2026-10-27T10:00:00Z',checked_at:'2026-10-26T10:00:00Z',
   business_date:'2026-10-26',frequency:'DAILY',groups:['SP500']}]})
 Object.assign(bonds.data,{presentation:{bands:['UP_TO_ONE','ONE_TO_THREE','THREE_TO_FIVE','FIVE_TO_SEVEN','SEVEN_TO_TEN','OVER_TEN'].map((key,i)=>({key,proportion:{...wire.assets.overview.data.top_level_weights.bond,value:i===4?'1':'0',state:'EVALUATED'}})),positions:[]}})
 await installReads(page,{'/api/v1/gold/':gold,'/api/v1/bonds/':bonds,'/api/v1/cash/':cash,
 '/api/v1/system/health/':health,
 '/api/v1/system/fund-checks/':{schema_version:'system-read-v1',data:{rule_status:'USER_RULE_UNVERIFIED',rows:[],upcoming:[]}},
 '/api/v1/bonds/quotes/?limit=50&offset=0':quotes,'/api/v1/gold/fund-pool/?kind=quarter':goldPool,
 '/api/v1/strategies/current/':strategy.current,'/api/v1/strategies/':strategy.history,
 '/api/v1/equity/dividend-research/':researchBody()})
}

const workspaceViewports = [
  { width: 941, height: 871, contentLeft: 220 + 24 },
  { width: 390, height: 844, contentLeft: 12 },
  { width: 1440, height: 1000, contentLeft: 220 + 55 },
]

for (const route of ['equity', 'bonds', 'gold', 'cash', 'strategy', 'history', 'settings']) {
  test(`approved first screen for ${route}`, async ({ page }, info) => {
    await reads(page)
    if (route === 'equity') {
      const codes = ['161130','050025']
      const groups = ['纳斯达克100','标普500'].map((index_name,i) => ({
        index_id:String(i), index_name, member_codes:[codes[i]], market_value_minor:'50000',
        portfolio_weight:'0.5', disclosed_coverage:'0.35', unknown_weight:'0.65', holdings:[],
      }))
      await page.route('**/equity/portfolio-disclosures/**', request => request.fulfill({json:{data:{
        status:'READY', disclosed_coverage:'0.35', unknown_weight:'0.65', index_groups:groups,
        disclosures:codes.map(share_code => ({ share_code,disclosed_coverage:'0.35',
          disclosure:{report_end_date:'2026-09-30',published_at:'2026-10-10'} })),
        index_pairs:[{index_a:'0',index_b:'1',overlap_lower_bound:'0.15',portfolio_common_exposure_lower_bound:'0.075',
          member_pair_count:1,member_pair_min:'0.15',member_pair_max:'0.15',common_securities:[]}],
        look_through:['0.09','0.08','0.07','0.06','0.05'].map((portfolio_weight,i) => ({
          portfolio_weight,market:'US',security_id:'S'+i,security_name:'合成证券 '+(i+1),
          contributions:[{share_code:codes[i%2],portfolio_weight}],
        })),
      }}}))
    }
    const writes: string[] = []
    page.on('request', request => {
      const path = new URL(request.url()).pathname
      if (path.startsWith('/api/v1/') && request.method() !== 'GET') writes.push(path)
    })
    await page.goto('/' + route)
    const main = page.getByRole('main')
    const heading = (name: string | RegExp) => main.getByRole('heading', { name, exact: true })
    const viewports = route === 'settings' ? [...workspaceViewports, { width: 1044, height: 871, contentLeft: 220 + 24 }] : workspaceViewports
    for (const { width, height, contentLeft } of viewports) {
      await page.setViewportSize({ width, height })
      const mobile = width === 390
      const anchor = route === 'equity' ? main.locator('.equity-allocation')
        : route === 'strategy' ? main.locator('.strategy-content:visible')
        : route === 'history' ? main.locator('.archive-header')
        : route === 'settings' ? main.getByRole('region', { name: '采集任务' }) : main.getByRole('tablist')
      await expect(anchor).toBeVisible()
      await expect.poll(async () => Math.abs((await anchor.boundingBox())!.x - contentLeft),
        { message: `${route} at ${width}px` }).toBeLessThan(5)
      const box = (await anchor.boundingBox())!
      expect(box.y + box.height).toBeGreaterThan(0)
      expect(box.y).toBeLessThan(height)

      if (route === 'equity' || route === 'gold') {
        const reference = main.getByRole('region', { name: '参考行情' })
        await expect(reference).toHaveCount(0)
        await expect(main.locator('.fund-metrics .metric-value')).toHaveCount(4)
        if (route === 'gold') await expect(main.locator('.fund-header')).toContainText('21240.00')
        if (route === 'equity') await expect(anchor.getByRole('heading', { name: '股票分类占比与目标' })).toBeVisible()
      }
      if (route === 'bonds') {
        const composition = main.getByRole('region', { name: '期限结构与风险贡献' })
        await expect(composition).toBeVisible()
        const maturity = (await composition.locator('.bond-maturity').boundingBox())!
        const risk = (await composition.locator('.bond-risk').boundingBox())!
        expect(risk.y).toBeGreaterThan(maturity.y + maturity.height)
        expect(risk.x).toBeCloseTo(maturity.x, 0)
      }
      if (route === 'cash') {
        await expect(main.locator('.cash-kpis > div')).toHaveCount(4)
        const formula = main.locator('.cash-hero details.cash-caption')
        await expect(formula).not.toHaveAttribute('open')
        await formula.locator('summary').click()
        await expect(formula.locator('p')).toContainText('可用现金 450.00 元')
        await formula.locator('summary').click()
        const cashBalance = main.getByText('可用现金余额', { exact: true })
        await expect(cashBalance).toBeVisible()
        expect((await cashBalance.boundingBox())!.y).toBeLessThan(box.y)
        await expect(heading('固定支出')).toBeInViewport()
      }
      if (route === 'strategy' || route === 'history') {
        if (route === 'strategy') await expect(heading('资产配置目标')).toBeVisible()
        else {
          await expect(heading('历史报告')).toBeVisible()
          await expect(main.getByRole('button', { name: '月度报告', exact: true })).toHaveAttribute('aria-pressed', 'true')
        }
        const table = main.getByRole('table').first()
        await expect(table).toBeVisible()
        expect((await table.boundingBox())!.y).toBeGreaterThanOrEqual(box.y)
      }
      if (route === 'settings') {
        const tasks = main.getByRole('region', { name: '采集任务' })
        const table = tasks.getByRole('table')
        await expect(table).toBeVisible()
        expect((await table.boundingBox())!.y).toBeLessThan(height)
        await expect(table).toContainText('合成基金净值')
        await tasks.getByLabel('基金组', { exact: true }).selectOption('GOLD')
        await expect(table).not.toContainText('合成基金净值')
        await tasks.getByLabel('基金组', { exact: true }).selectOption('SP500')
        const group = tasks.getByRole('combobox', { name: '基金组' })
        const frequency = tasks.getByRole('combobox', { name: '频率' })
        const search = tasks.getByRole('searchbox')
        const controls = await Promise.all([group, frequency, search].map(control => control.boundingBox()))
        const [groupBox, frequencyBox, searchBox] = controls
        expect(groupBox!.y).toBeCloseTo(frequencyBox!.y, 0)
        expect(searchBox!.y + searchBox!.height).toBeLessThan(groupBox!.y)
        expect((await table.boundingBox())!.y).toBeGreaterThan(groupBox!.y + groupBox!.height)
        if (mobile) {
          expect(groupBox!.width).toBeCloseTo(frequencyBox!.width, 0)
          expect(searchBox!.width).toBeCloseTo(groupBox!.width + frequencyBox!.width + 8, 0)
          await expect(table.locator('thead')).toHaveCSS('clip-path', 'inset(50%)')
        } else {
          expect(groupBox!.width).toBe(125)
          expect(frequencyBox!.width).toBe(178)
          expect(searchBox!.width).toBe(230)
        }
        const action = tasks.getByRole('button', { name: '查看合成基金净值详情' })
        await action.click()
        const details = page.getByRole('dialog', { name: '合成基金净值' })
        await expect(details).toBeVisible()
        await expect(details).toContainText('最近实际检查')
        const drawer = await details.boundingBox()
        expect(drawer!.x + drawer!.width).toBeCloseTo(width, 0)
        await page.keyboard.press('Escape')
        await expect(details).toBeHidden()
        await expect(action).toBeFocused()
        await tasks.getByLabel('基金组', { exact: true }).selectOption('')
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
      await page.screenshot({ path: info.outputPath(`${route}-${width}.png`), animations: 'disabled' })
      if (route === 'equity') {
        await main.getByRole('tab', { name: '重合度' }).click()
        const panel = main.locator('#fund-overlap')
        await expect(panel.locator('.concentration')).toHaveText('35.00%')
        const row = panel.locator('.holdings summary').first()
        await row.click()
        await expect(panel.locator('.parts').first()).toContainText('组合贡献 9.00%')
        await page.mouse.move(0,0)
        await page.screenshot({path:info.outputPath(`overlap-${width}.png`),fullPage:true,animations:"disabled"})
        await row.click()
        await panel.getByRole('button',{name:'查看各持仓基金披露明细'}).click()
        const modal = page.getByRole('dialog',{name:'持仓基金披露明细'})
        await expect(modal).toContainText('2026-09-30')
        await modal.screenshot({path:info.outputPath(`disclosure-${width}.png`)})
        await modal.getByRole('button',{name:'关闭'}).click()
        await expect(modal).toBeHidden()
        await page.locator('.workspace').evaluate(el => { el.scrollTop = 0; window.scrollTo(0,0) })
      }
    }
    expect(writes).toEqual([])
  })
}
test('asset pages preserve selection and layout across background reads without writes',async({page},info)=>{
 await reads(page);await page.clock.install()
 const writes:string[]=[];page.on('request',r=>{if(r.url().includes('/api/v1/')&&r.method()!=='GET')writes.push(r.url())})
 for(const route of ['overview','equity','bonds','gold','cash']){
  await page.goto('/'+route);await expect(page.locator('#main-content .bento-card:visible, #main-content .common-card:visible').first()).toBeVisible()
  await expect(page.getByText('个人工作空间',{exact:true})).toHaveCount(0)
  for (const title of await page.locator('#main-content h1').all()) {
    expect((await title.boundingBox())!.height).toBeLessThanOrEqual(32)
  }
  await page.clock.fastForward(61_000)
  await expect(page.locator('#main-content')).not.toContainText('正在重新读取')
  if(['equity','gold'].includes(route)) {
   const holding=page.getByRole('list',{name:'基金持仓明细'})
   expect(await holding.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
   await expect(holding).toContainText('最新净值')
  }
  await page.screenshot({path:info.outputPath(route+'-1440.png'),fullPage:true})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
 }
 expect(writes).toEqual([])
})
test('quote metrics fit desktop and keep sort and filters through refresh and sidebar collapse',async({page},info)=>{
 await reads(page);await page.clock.install();await page.goto('/bonds')
 await page.getByRole('tab',{name:'行情',exact:true}).click()
 const treasury=page.getByRole('group',{name:'债券报价类型'}).getByRole('button',{name:'国债',exact:true})
 await treasury.click()
 await page.getByRole('button',{name:'按 DV01 升序排序'}).click()
 const table=page.locator('.quotes-table');await expect(table).toBeVisible()
 expect(await table.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
 const first=await table.locator('tbody tr').first().textContent()
 await page.clock.fastForward(61_000)
 await expect(treasury).toHaveAttribute('aria-pressed','true')
 await expect(table.locator('tbody tr').first()).toHaveText(first)
 await page.locator('.brand').click();await expect(page.locator('.app-shell')).toHaveClass(/sidebar-collapsed/)
 await expect(page.getByRole('tab',{name:'行情',exact:true})).toHaveAttribute('aria-selected','true')
 await page.screenshot({path:info.outputPath('quotes-1440.png'),fullPage:true})
 for(const width of [1280,600,500,390,320]) {
  await page.setViewportSize({width,height:844})
  await page.screenshot({path:info.outputPath('quotes-'+width+'.png'),fullPage:true})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  if(width>460) expect(await page.locator('.workspace').evaluate(el=>el.getBoundingClientRect().top)).toBe(0)
 }
})
