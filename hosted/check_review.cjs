// Requires playwright-core and Google Chrome. Pass a local explorer URL as the first argument.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

async function check() {
  const browser = await chromium.launch({ channel: 'chrome' });
  const failures = [];
  const test = async (name, run) => {
    try { await run(); console.log('PASS', name); }
    catch (error) { failures.push(error); console.error('FAIL', name, error.message); }
  };
  const page = await browser.newPage({ bypassCSP: true });
  const base = process.argv[2];
  try {
    await test('F1: frozen audit uses the historical cutoff', async () => {
      await page.goto(new URL('early-audit.html', base).href);
      const paragraph = page.locator('p').filter({ hasText: 'level 3 is 17.4%' });
      assert.match(await paragraph.innerText(), /1 January to 28 October/);
    });
    await page.goto(base);
    await page.locator('#compare tr').first().waitFor();
    await test('F5: latest magnitude counts remain, but mixed methods do not imply change', async () => {
      assert.ok(await page.locator('#compare td.pair button[data-year="2026"]:enabled').count());
      assert.match(await page.locator('#compareNote').innerText(), /different.*(rating|read)|different.*method|two.*read/i);
      assert.ok((await page.locator('#compare .chg').allTextContents()).every(cell => cell === '—'));
      assert.equal(await page.locator('#annual tr.change td').last().innerText(), '—');
      assert.match(await page.locator('#periodKey').innerText(), /different rating method/);
      await page.locator('#compareUnit').selectOption('share');
      assert.ok((await page.locator('#compare .chg').allTextContents()).every(cell => cell === '—'));
      await page.locator('#compareUnit').selectOption('count');
    });
    await test('F6: incomplete tag coverage does not imply change', async () => {
      for (const [filter, value] of [['type', 'enhancement'], ['facet', 'performance']]) {
        await page.locator('#' + filter).selectOption(value);
        assert.match(await page.locator('#annual table caption').innerText(), /through 28 October 2026/);
        assert.ok(await page.locator('#compare td.pair button:enabled').count());
        assert.ok((await page.locator('#compare .chg').allTextContents()).every(cell => cell === '—'));
        assert.equal(await page.locator('#annual tr.change td').last().innerText(), '—');
        await page.locator('#split').selectOption(filter);
        assert.ok(await page.locator('#breakdown td.pair').count());
        assert.ok((await page.locator('#breakdown .chg').allTextContents()).every(cell => cell === '—'));
        await page.locator('#clear').click();
      }
    });
    await test('F6: the filter notice reads the label cutoff from release metadata', async () => {
      await page.route('**/release.js?*', async route => {
        const response = await route.fetch();
        const original = await response.text();
        const body = original.includes('labelThrough:')
          ? original.replace("labelThrough: '2026-10-28'", "labelThrough: '2026-10-01'")
          : original.replace('export const RELEASE = {', "export const RELEASE = { labelThrough: '2026-10-01',");
        await route.fulfill({ response, body });
      });
      await page.reload();
      await page.locator('#compare tr').first().waitFor();
      await page.locator('#type').selectOption('enhancement');
      assert.match(await page.locator('#annual table caption').innerText(), /through 1 October 2026/);
      await page.unroute('**/release.js?*');
      await page.reload();
      await page.locator('#compare tr').first().waitFor();
    });
    await test('F7: the service filter shows exact rounded missing-tag shares', async () => {
      await page.locator('#service').selectOption('aws-lambda');
      const notice = await page.locator('#annual table caption').innerText();
      assert.match(notice, /22% of Pre-COVID announcements .* 7% of COVID announcements .* and 4% of Post-COVID announcements/);
    });
  } finally {
    await browser.close();
  }
  assert.equal(failures.length, 0);
}
check().catch(error => { console.error(error); process.exitCode = 1; });
