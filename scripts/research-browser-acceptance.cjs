// Engineering recordings of actual local UI; never a real-model quality demo.
// Usage: node scripts/research-browser-acceptance.cjs <playwright-core module> <research-qa-root> <output-directory>
const fs = require('node:fs/promises')
const path = require('node:path')
const assert = require('node:assert/strict')
const [modulePath, fixturePath, outputPath] = process.argv.slice(2)
if (!modulePath || !fixturePath || !path.basename(path.resolve(fixturePath)).includes('research-qa') || !outputPath) throw Error('Explicit module, research-qa fixture and output required')
const { chromium } = require(modulePath)
const base = 'http://127.0.0.1:4322'
const headers = { Origin: base, 'x-tech-action': '1' }
const manifest = { execution_mode: 'engineering_ui_recording_no_live_model', real_model_demos: { normal: 'NOT_RUN', conflict: 'NOT_RUN', insufficient: 'NOT_RUN' }, clips: [], checks: {} }
;(async () => {
  const output = path.resolve(outputPath)
  await fs.mkdir(output, { recursive: true })
  const browser = await chromium.launch({ headless: true })
  try {
    const bootstrap = await browser.newContext()
    assert.equal((await bootstrap.request.get(base + '/api/admin/research')).status(), 401)
    const key = (await fs.readFile(path.join(fixturePath, 'data/operations/admin-key.txt'), 'utf8')).trim()
    assert.equal((await bootstrap.request.post(base + '/api/admin/session', { headers, data: { key } })).status(), 200)
    const storageState = await bootstrap.storageState()
    const seed = await bootstrap.request.get(base + '/api/admin/research')
    assert.equal(seed.status(), 200)
    await bootstrap.close()
    const scenarios = [
      { id: '01-extract', execution: 'evidence_extract', days: '30', question: 'Qwen4-35B-A3B', state: 'succeeded', title: '确定性摘录 · 非模型研究', heading: '报告已生成' },
      { id: '02-conflict-not-run', execution: 'praisonai', days: '30', question: '能否用独立材料裁定 OpenAI 矩阵乘法指数争议？', state: 'needs_configuration', title: '冲突核查请求 · 真实模型 NOT_RUN', heading: '等待模型配置' },
      { id: '03-insufficient', execution: 'evidence_extract', days: '1', question: 'NOT_IN_ARCHIVE_7d91 未收录事件的独立证据', state: 'failed', title: '缺证据失败路径 · 非模型拒答实验', heading: '失败' },
    ]
    let normalTask
    for (const scenario of scenarios) {
      const context = await browser.newContext({ storageState, viewport: { width: 1440, height: 1000 }, recordVideo: { dir: path.join(output, 'raw'), size: { width: 1440, height: 1000 } }, serviceWorkers: 'block' })
      const page = await context.newPage()
      const errors = []
      page.on('pageerror', error => errors.push(error.message))
      await page.goto(base + '/research', { waitUntil: 'networkidle' })
      await page.getByLabel('研究问题', { exact: true }).fill(scenario.question)
      await page.getByLabel('原始发布时间', { exact: false }).selectOption(scenario.days)
      await page.getByLabel('执行方式', { exact: false }).selectOption(scenario.execution)
      await page.getByRole('button', { name: '开始研究', exact: true }).click()
      await page.getByRole('heading', { name: scenario.heading, exact: true }).waitFor({ timeout: 60000 })
      const id = new URL(page.url()).searchParams.get('task')
      const task = await (await context.request.get(base + '/api/admin/research?id=' + id)).json()
      assert.equal(task.state, scenario.state)
      assert.equal(task.events.filter(e => e.type === 'model_call').length, 0)
      if (scenario.state === 'succeeded') {
        normalTask = task
        assert.equal(task.report.provider_mode, 'deterministic')
        assert.equal(task.evidence_current, true)
        await page.getByRole('link', { name: /^证据 \[1\]/ }).first().click()
        await page.locator('#evidence-0').waitFor()
        assert.equal(new URL(page.url()).hash, '#evidence-0')
        manifest.checks.citation_anchor = true
        await page.screenshot({ path: path.join(output, 'evidence.png') })
      } else assert.equal(task.report, null)
      if (scenario.state !== 'succeeded') await page.getByRole('heading', { name: scenario.heading, exact: true }).scrollIntoViewIfNeeded()
      await page.screenshot({ path: path.join(output, scenario.id + '.png'), fullPage: false })
      await page.waitForTimeout(1800) // Deliberate readable recording hold, not a readiness probe.
      const video = page.video()
      await context.close()
      const videoPath = path.join(output, scenario.id + '.webm')
      await video.saveAs(videoPath)
      manifest.clips.push({ id: scenario.id, title: scenario.title, task_id: id, state: task.state, execution: scenario.execution, provider_mode: task.report?.provider_mode || (scenario.execution === 'evidence_extract' ? 'deterministic_failed' : 'not_run'), model_calls: 0, video: scenario.id + '.webm', screenshot: scenario.id + '.png', page_errors: errors })
      assert.deepEqual(errors, [])
    }
    const context = await browser.newContext({ storageState, viewport: { width: 1440, height: 1000 }, serviceWorkers: 'block' })
    const page = await context.newPage()
    await page.goto(base + '/research?task=' + normalTask.id, { waitUntil: 'networkidle' })
    await page.getByRole('heading', { name: '报告已生成', exact: true }).waitFor()
    const scope = page.locator('.research-scope')
    assert.ok(await scope.textContent())
    await page.getByText('审核这条主张', { exact: true }).first().click()
    const form = page.locator('.research-review').first()
    await form.getByLabel('审核人', { exact: true }).fill('browser-qa-operator')
    await form.getByLabel('审核依据', { exact: true }).fill('工程测试：需人工另行核验官方材料，此记录不是人工金标。')
    await form.getByRole('button', { name: '保存人工审核' }).click()
    await page.getByText(/人工审核：需修改 · browser-qa-operator/).waitFor()
    await page.reload({ waitUntil: 'networkidle' })
    await page.getByText(/人工审核：需修改 · browser-qa-operator/).waitFor()
    manifest.checks.manual_review_persisted_after_refresh = true
    await page.getByText(/人工审核：需修改 · browser-qa-operator/).scrollIntoViewIfNeeded()
    await page.screenshot({ path: path.join(output, 'manual-review.png') })
    const cookieRequest = context.request
    assert.equal((await cookieRequest.post(base + '/api/admin/research', { headers: { ...headers, Origin: 'http://other.invalid' }, data: { action: 'review', id: normalTask.id } })).status(), 403)
    assert.equal((await cookieRequest.post(base + '/api/admin/research', { headers: { Origin: base }, data: { action: 'review', id: normalTask.id } })).status(), 403)
    manifest.checks.review_cross_origin_and_missing_marker_rejected = true
    const configPath = path.join(fixturePath, 'config/sources.json')
    const config = JSON.parse(await fs.readFile(configPath, 'utf8'))
    try {
      const disabled = { ...config, sources: config.sources.map(s => ({ ...s, enabled: false })) }
      assert.equal((await cookieRequest.post(base + '/api/admin/action', { headers, data: { action: 'sources', value: disabled } })).status(), 200)
      const stale = await (await cookieRequest.get(base + '/api/admin/research?id=' + normalTask.id)).json()
      assert.equal(stale.evidence_current, false)
      assert.equal((await cookieRequest.post(base + '/api/admin/research', { headers, data: { action: 'review', id: normalTask.id, review: { claim_id: 'claim-1', decision: 'supported', reviewer: 'qa', note: 'should reject stale evidence' } } })).status(), 400)
      manifest.checks.source_revocation_and_stale_review_blocked = true
    } finally {
      assert.equal((await cookieRequest.post(base + '/api/admin/action', { headers, data: { action: 'sources', value: config } })).status(), 200)
    }
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(base + '/research?task=' + normalTask.id, { waitUntil: 'networkidle' })
    await page.getByRole('heading', { name: '报告已生成', exact: true }).waitFor()
    await page.locator('#evidence-0').scrollIntoViewIfNeeded()
    manifest.checks.mobile_no_horizontal_overflow = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
    assert.equal(manifest.checks.mobile_no_horizontal_overflow, true)
    await page.screenshot({ path: path.join(output, 'mobile.png') })
    await context.close()
    await fs.writeFile(path.join(output, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n')
    console.log(JSON.stringify({ clips: manifest.clips.length, checks: manifest.checks, real_model_demos: manifest.real_model_demos }))
  } finally { await browser.close() }
})().catch(error => { console.error(error.name + ': ' + error.message); process.exitCode = 1 })
