// Runs only on an ephemeral, fictional demo. No project path or session URL is accepted.
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright')
const server = spawn(process.env.PYTHON || 'python', ['-m', 'draft_review', 'demo'],
  {stdio: ['ignore', 'pipe', 'inherit']})
const errors = []
let browser
try {
  const channel = createInterface({input: server.stdout})
  const {value: url} = await channel[Symbol.asyncIterator]().next()
  if (!url?.startsWith('http://127.0.0.1:')) throw Error('Demo did not start')
  browser = await chromium.launch({headless: true, executablePath: process.env.CHROME || undefined})
  const open = async () => {
    const page = await browser.newPage({viewport: {width: 1380, height: 960}})
    page.setDefaultTimeout(5000)
    page.on('pageerror', e => errors.push(e.message))
    await page.goto(url)
    await page.getByText('夜班车', {exact: true}).first().waitFor()
    return page
  }
  const p = await open()
  const second = await open()
  const btn = name => p.getByRole('button', {name, exact: true})
  const save = async note => {
    await p.getByLabel('批注意见').fill(note)
    await btn('保存批注').click()
    await p.getByRole('dialog').waitFor({state: 'hidden'})
  }
  // Use rendered glyph positions to exercise a real mouse drag.
  const point = async (line, word, edge) => p.locator('.da-line p').nth(line).evaluate((el, {word, edge}) => {
    const node = el.firstChild
    const offset = node.textContent.indexOf(word)
    if (offset < 0) throw Error('Missing fixture text')
    const range = document.createRange()
    range.setStart(node, offset); range.setEnd(node, offset + word.length)
    const boxes = range.getClientRects(), r = boxes[edge === 'start' ? 0 : boxes.length - 1]
    return [edge === 'start' ? r.left + 1 : r.right - 1, r.top + r.height / 2]
  }, {word, edge})
  const drag = async (a, first, b, last) => {
    const start = await point(a, first, 'start'), end = await point(b, last, 'end')
    await p.mouse.move(...start); await p.mouse.down()
    await p.mouse.move(...end, {steps: 12}); await p.mouse.up()
    await p.getByRole('dialog').waitFor()
    assert.match(await p.getByRole('dialog').innerText(),/怎么改/)
    assert(await p.getByRole('dialog').locator('textarea').evaluate(e => document.activeElement === e))
  }
  await drag(0, '最后一班车', 0, '最后一班车')
  assert.equal(await p.locator('.da-quote').innerText(),'最后一班车')
  if (process.env.SCREENSHOT === '1') {
    await p.getByLabel('批注意见').fill('把凌晨的空车放在第一句，反差更强。')
    await p.screenshot({path:'docs/comment.png',clip:{x:388,y:257,width:604,height:446}})
    await p.getByLabel('批注意见').fill('')
  }
  await btn('保存批注').click()
  assert.match(await p.getByRole('alert').innerText(), /请写/)
  await save('把凌晨的空车放在第一句，反差更强。')
  await drag(1, '一杯水。', 2, '第一遍')
  assert.match(await p.locator('.da-quote').textContent(),/一杯水。\n\n第一遍/)
  await save('把杯子和第一次测试放在同一段。')
  assert.equal(await p.locator('.da-mark').count(),3)
  await second.getByRole('button',{name:'✓ 通过'}).click()
  await second.getByRole('alert').waitFor()
  assert.match(await second.getByRole('alert').innerText(), /更新/)
  await second.close()
  await p.reload()
  await p.locator('.da-row').nth(1).waitFor()
  await p.locator('.da-link').first().click()
  await p.locator('.da-active').first().waitFor()
  if (process.env.SCREENSHOT === '1') await p.screenshot({path:'docs/review.png'})
  await p.locator('.da-controls').first().getByRole('button',{name:/修改/}).click()
  await p.getByLabel('批注意见').fill('让空车先出场。')
  await btn('保存修改').click()
  await p.getByText('让空车先出场。').waitFor()
  await p.locator('.da-controls').first().getByRole('button',{name:'删除'}).click()
  await p.getByRole('button',{name:'确认删除'}).click()
  await p.waitForFunction(() => document.querySelectorAll('.da-row').length===1)
  await p.locator('#note').fill('重写这个开头。')
  await btn('✕ 返工').click()
  await btn('撤销决定').waitFor()
  await p.reload()
  await p.getByText('重写这个开头。').waitFor()
  assert.equal(await p.locator('.da-row').count(),1)
  assert.equal(await p.locator('.da-whole').count(),0)
  await btn('撤销决定').click()
  for (const w of [320,390,768,1024,1450]){
    await p.setViewportSize({width:w,height:844})
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Overflow ' + w)
  }
  await p.setViewportSize({width:390,height:844})
  await p.locator('.da-whole').first().click()
  await save('这句值得保留。')
  await btn('✓ 通过').click()
  await p.locator('.stamp').waitFor()
  assert.match(await p.locator('.stamp').innerText(), /已通过/)
  assert.equal(await p.locator('.da-row').count(),2)
  assert.deepEqual(errors,[])
  console.log('Browser test passed: selection, cross-paragraph, concurrency, edit/delete, rework, undo, mobile approval')
} finally {
  if (browser) await browser.close()
  server.kill()
}
