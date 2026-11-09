import {test,expect} from '@playwright/test'
import {installReads} from './read-support'
import {clone,wire} from './fixtures/read'
import {quotedBonds} from './fixtures/bond-quotes'
import {researchBody} from './fixtures/dividend'
import goldPool from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with {type:'json'}

const references={schema_version:'daily-market-references-v2',data:{evaluated_at:'2026-11-09T03:00:00Z',items:[
 ['SP500','标普500','equity','POINTS','https://quote.eastmoney.com/gb/zsSPX.html'],
 ['NASDAQ100','纳斯达克100','equity','POINTS','https://quote.eastmoney.com/gb/zsNDX100.html'],
 ['SGE_AU9999','Au99.99','gold','CNY_PER_GRAM','https://www.sge.com.cn/sjzx/yshqbg'],
 ['XAU_CFD','伦敦金CFD','gold','USD_PER_TROY_OUNCE','https://finance.sina.com.cn/futures/quotes/XAU.shtml']
].map(([key,name,group,unit,source_url])=>({key,name,group,unit,source_url,source:name,status:'AVAILABLE',issue:null,
 close:'7123.45',change:'12.34',change_percent:'0.25',business_date:'2026-11-06',captured_at:'2026-11-09T02:00:00Z',request_count:1}))}}
async function reads(page:Parameters<typeof installReads>[0]){
 const bonds=clone(wire.assets.bonds),quotes=quotedBonds();quotes.data[0]!.type='TREASURY'
 Object.assign(bonds.data,{presentation:{bands:['UP_TO_ONE','ONE_TO_THREE','THREE_TO_FIVE','FIVE_TO_SEVEN','SEVEN_TO_TEN','OVER_TEN'].map((key,i)=>({key,proportion:{...wire.assets.overview.data.top_level_weights.bond,value:i===4?'1':'0',state:'EVALUATED'}})),positions:[]}})
 await installReads(page,{'/api/v1/market-references/':references,'/api/v1/bonds/':bonds,
 '/api/v1/bonds/quotes/?limit=50&offset=0':quotes,'/api/v1/gold/fund-pool/?kind=quarter':goldPool,
 '/api/v1/equity/dividend-research/':researchBody()})
}
test('asset pages preserve selection and layout across background reads without writes',async({page},info)=>{
 await reads(page);await page.clock.install()
 const writes:string[]=[];page.on('request',r=>{if(r.url().includes('/api/v1/')&&r.method()!=='GET')writes.push(r.url())})
 for(const route of ['overview','equity','bonds','gold','cash']){
  await page.goto('/'+route);await expect(page.locator('.common-card:visible').first()).toBeVisible()
  await expect(page.getByText('个人工作空间',{exact:true})).toHaveCount(0)
  await expect(page.locator('#main-content h1')).toHaveCount(0)
  await page.clock.fastForward(61_000)
  await expect(page.locator('#main-content')).not.toContainText('正在重新读取')
  if(['equity','gold'].includes(route)) {
   const holding=page.locator('.holdings-table:visible')
   expect(await holding.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
   expect(await holding.locator('thead th').allTextContents()).not.toContain('最新净值')
  }
  await page.screenshot({path:info.outputPath(route+'-1440.png'),fullPage:true})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
 }
 expect(writes).toEqual([])
})
test('quote metrics fit desktop and keep sort and filters through refresh and sidebar collapse',async({page},info)=>{
 await reads(page);await page.clock.install();await page.goto('/bonds')
 await page.getByRole('tab',{name:'行情',exact:true}).click()
 await page.getByLabel('债券报价类型',{exact:true}).selectOption('TREASURY')
 await page.getByRole('button',{name:'按 DV01 升序排序'}).click()
 const table=page.locator('.quotes-table');await expect(table).toBeVisible()
 expect(await table.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true)
 const first=await table.locator('tbody tr').first().textContent()
 await page.clock.fastForward(61_000)
 await expect(page.getByLabel('债券报价类型',{exact:true})).toHaveValue('TREASURY')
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
