import { expect, test } from '@playwright/test'
import { statementPreview } from './fixtures/statement'
import { assertViewport, installReads } from './read-support'

for (const width of [1440, 390]) {
  test('official statement preview and comparison at ' + width + 'px', async ({ page }, info) => {
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.setViewportSize({ width, height: 900 })
    await page.setContent('<p>Synthetic statement for binary transport</p>')
    const pdf = await page.pdf()
    await installReads(page)
    await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true, account_id: 15, role: 'INVESTOR' } }))
    const preview = statementPreview('WECHAT_DOWNLOAD')
    await page.route('**/api/v1/fund-statements/preview/', route => route.fulfill({ json: preview }))
    await page.goto('/equity')
    const entry = page.getByRole('button', { name: '官方对账单', exact: true })
    const drawer = page.getByRole('dialog', { name: '官方对账单' })
    await expect(drawer).toHaveCount(0)
    await entry.click()
    await expect(drawer).toContainText('仅作只读核对')
    await drawer.getByLabel('微信下载 PDF').check()
    const request = page.waitForRequest('**/api/v1/fund-statements/preview/')
    const picker = drawer.getByLabel('选择 PDF / CSV 并核对')
    await picker.setInputFiles({ name: 'synthetic.pdf', mimeType: 'application/pdf', buffer: pdf })
    const upload = await request
    expect(upload.method()).toBe('POST')
    expect(upload.postDataBuffer()?.equals(pdf)).toBe(true)
    expect(upload.headers()).toMatchObject({
      'content-type': 'application/pdf', 'x-pam-statement-channel': 'WECHAT_DOWNLOAD',
      'x-pam-account-id': '15', 'x-csrftoken': 'synthetic-read-tests',
    })
    await expect(drawer.getByRole('heading', { name: '核对总览' })).toBeVisible()
    await expect(picker).toHaveValue('')
    await expect(drawer.getByLabel('解析提示')).toContainText('账单合计与明细之和不一致')
    await expect(drawer.getByLabel('解析提示')).toContainText('未能确定基金代码')
    await expect(drawer.getByText('中国建设银行', { exact: true })).toBeVisible()
    await expect(drawer.getByText(/该笔分红可能已计入/)).toBeVisible()
    await assertViewport(page, width, 900)
    const tx = drawer.getByLabel('交易流水核对')
    await tx.getByRole('heading').scrollIntoViewIfNeeded()
    await expect(tx.locator('.changed')).toHaveCount(2)
    await expect(tx.locator('.changed').first()).toContainText('¥12.35')
    await expect(tx.getByText(/赎回/)).toHaveCount(0)
    await tx.getByLabel(/折叠货币基金流水/).uncheck()
    await expect(tx.getByText(/赎回/)).toBeVisible()
    await tx.getByLabel(/折叠转托管流水/).check()
    await expect(tx.getByText(/转托管转入/)).toHaveCount(0)
    expect(await drawer.evaluate(el => [el, ...el.querySelectorAll('section, article, table, .content')]
      .map(item => item.scrollWidth - item.clientWidth).filter(delta => delta > 0))).toEqual([])
    await page.screenshot({ path: info.outputPath('diff-' + width + '.png') })
    await tx.getByRole('button', { name: '仅已匹配' }).click()
    await expect(tx.getByRole('article')).toHaveCount(1)
    await expect(tx.getByText(/定期定额申购/)).toBeVisible()
    expect(await page.evaluate(async () => (await indexedDB.databases()).length)).toBe(0)
    if (width === 1440) await page.mouse.click(8, 100)
    else await page.keyboard.press('Escape')
    await expect(drawer).toHaveCount(0)
    await entry.click()
    await expect(drawer.getByLabel('邮件下载 PDF')).toBeChecked()
    await expect(drawer.getByLabel('核对总览')).toHaveCount(0)
    if (width === 390) {
      await drawer.getByLabel('微信下载 PDF').check()
      await picker.setInputFiles({ name: 'synthetic.pdf', mimeType: 'application/pdf', buffer: pdf })
      await drawer.getByRole('button', { name: '去持仓核对并补录成本' }).click()
      await expect(drawer).toHaveCount(0)
      await expect(page.getByRole('dialog').getByRole('group', { name: '持仓操作' })).toBeVisible()
    } else await drawer.getByRole('button', { name: '关闭官方对账单' }).click()
    expect(errors).toEqual([])
  })
}

test('gold opens the same read-only drawer and shows Chinese PDF errors', async ({ page }) => {
  await installReads(page)
  await page.route('**/api/v1/fund-statements/preview/', route => route.fulfill({ status: 400, json: { code: 'ENCRYPTED_PDF' } }))
  await page.goto('/gold')
  await page.getByRole('button', { name: '官方对账单' }).click()
  const drawer = page.getByRole('dialog', { name: '官方对账单' })
  await drawer.getByLabel('选择 PDF / CSV 并核对').setInputFiles({
    name: 'encrypted.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7'),
  })
  await expect(drawer.getByRole('alert')).toContainText('PDF 已加密')
})
