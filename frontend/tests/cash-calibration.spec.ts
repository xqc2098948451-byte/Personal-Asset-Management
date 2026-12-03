import { expect,test } from '@playwright/test'
import { installReads } from './read-support'

const context={schema_version:'cash-calibration-context-v1',data_generation:4,data:{today:'2026-11-09',last_calibration_date:'2026-11-01',salary_day:15,salary_in_balance:null,salary_balance_month:null,cash_positions:[{position_id:'synthetic-account',revision_id:'synthetic-revision',cash_kind:'INVESTMENT',storage_label:'合成校对账户',as_of_date:'2026-11-01',amount:{value:'100',unit:'CNY',scale:2}}]}}

test('mobile backdrop retains the calibration draft and explicit confirmation submits it once', async ({ page }) => {
 await page.setViewportSize({width:390,height:844})
 await installReads(page,{'/api/v1/cash/calibration-context/':context})
 let posts=0
 await page.route('**/api/v1/cash/calibration/', async route => {
  posts++
  expect(route.request().postDataJSON().accounts[0].amount.value).toBe('123.45')
  await route.fulfill({status:201,json:{schema_version:'cash-calibration-v1',data_generation:5,
   data:{confirmation_id:'synthetic-calibration',as_of_date:'2026-11-09',salary_in_balance:false}}})
 })
 await page.goto('/cash')
 const entry=page.getByRole('button',{name:'余额校对',exact:true})
 await entry.click()
 const dialog=page.getByRole('dialog',{name:'余额校对'})
 await dialog.locator('[data-account-amount]').fill('123.45')
 await page.mouse.click(8,100)
 await expect(dialog).toHaveCount(0)
 expect(posts).toBe(0)
 await entry.click()
 await expect(dialog.locator('[data-account-amount]')).toHaveValue('123.45')
 await dialog.getByText('未到账',{exact:true}).click()
 await page.mouse.click(8,100)
 await expect(dialog).toHaveCount(0)
 expect(posts).toBe(0)
 await entry.click()
 await expect(dialog.locator('[data-salary-status="not-arrived"]')).toBeChecked()
 await dialog.getByRole('button',{name:'确认校对',exact:true}).click()
 await expect(dialog.getByRole('status')).toContainText('已保存各账户余额')
 expect(posts).toBe(1)
 await page.keyboard.press('Escape')
 await expect(dialog).toHaveCount(0)
})

test('cash calibration isolates keyboard focus and safely returns to its entry at mobile width',async({page})=>{
 await page.setViewportSize({width:390,height:844})
 await installReads(page,{'/api/v1/cash/calibration-context/':context});await page.goto('/cash')
 const entry=page.getByRole('button',{name:'余额校对',exact:true});await entry.click()
 const dialog=page.getByRole('dialog',{name:'余额校对'}),date=dialog.locator('input[type=date]'),amount=dialog.locator('[data-account-amount]')
 await expect(dialog.getByRole('heading',{name:'余额校对',exact:true})).toHaveCount(0)
 await expect(dialog.getByRole('button',{name:'关闭',exact:true})).toHaveCount(0)
 await expect(date).toBeFocused()
 expect(await entry.evaluate(element=>!!element.closest('[inert]'))).toBe(true)
 await page.keyboard.press('Shift+Tab');await expect(dialog.getByRole('button',{name:'取消',exact:true})).toBeFocused()
 await page.keyboard.press('Tab');await expect(date).toBeFocused()
 for(let index=0;index<12;index++){
  await page.keyboard.press('Tab')
  expect(await dialog.evaluate(element=>element.contains(document.activeElement))).toBe(true)
 }
 for(const [raw,reason] of [['-1','不能为负数'],['1.234','最多保留两位小数']]){
  await amount.fill(raw!);await expect(amount).toHaveAttribute('aria-invalid','true')
  const id=await amount.getAttribute('aria-describedby');await expect(page.locator(`[id="${id}"]`)).toContainText(reason!)
  await expect(amount).toHaveValue(raw!)
 }
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
 await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);await expect(entry).toBeFocused()
 expect(await entry.evaluate(element=>!!element.closest('[inert]'))).toBe(false)
})

test('cash calibration reopens an uncertain result after backdrop dismissal and retries the exact request',async({page})=>{
 await installReads(page,{'/api/v1/cash/calibration-context/':context})
 const posts:{body:string|null;key:string|undefined}[]=[]
 await page.route('**/api/v1/cash/calibration/',async route=>{
  posts.push({body:route.request().postData(),key:route.request().headers()['idempotency-key']})
  if(posts.length===1){await route.fulfill({status:503,json:{code:'UNKNOWN_RESULT'}});return}
  await route.fulfill({status:201,json:{schema_version:'cash-calibration-v1',data_generation:5,data:{confirmation_id:'synthetic-calibration',generation:5,as_of_date:'2026-11-09',salary_in_balance:false}}})
 })
 await page.goto('/cash')
 const entry=page.getByRole('button',{name:'余额校对',exact:true})
 await entry.click()
 const dialog=page.getByRole('dialog',{name:'余额校对'})
 await dialog.getByText('未到账',{exact:true}).click();await dialog.locator('[data-account-amount]').fill('222.22')
 await expect(dialog.locator('[data-calibration-preview]')).toContainText('222.22 元')
 await dialog.getByRole('button',{name:'确认校对',exact:true}).click()
 await expect(dialog.getByRole('status')).toContainText('保存结果待核对')
 await page.mouse.click(8,100);await expect(dialog).toHaveCount(0)
 await entry.click();await expect(dialog.getByRole('status')).toContainText('结果待核对')
 await dialog.getByRole('button',{name:'重试原请求',exact:true}).click();await expect(dialog.getByRole('status')).toContainText('已保存各账户余额')
 expect(posts).toHaveLength(2);expect(posts[1]).toEqual(posts[0])
 await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0)
})
