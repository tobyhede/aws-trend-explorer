// Requires playwright-core and installed Google Chrome. Pass the explorer URL as the first argument.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

async function check() {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const width of [1200, 375]) {
      // The page's policy forbids eval, which Playwright's waitForFunction needs.
      const page = await browser.newPage({ viewport: { width, height: 900 }, bypassCSP: true });
      await page.goto(process.argv[2]);
      const panels = page.locator('#annualTrends .panel');
      await panels.first().waitFor();
      assert.equal(await panels.count(), 7);
      assert.ok(await page.locator('#annual table').isVisible());
      // The table has a row of period headings above the row of years.
      const years = await page.locator('#annual thead tr:last-child th').count() - 1;
      assert.equal(years, 17);
      for (const panel of await panels.all()) {
        assert.equal(await panel.locator('polyline').evaluate(node => node.points.length), years);
        assert.equal(await panel.locator('circle').count(), years);
      }
      // Each panel's end label is the last column of the matching table row, unfiltered and with a search.
      const endLabels = () => page.locator('#annualTrends text.end').allTextContents();
      const lastColumn = async () => (await page.locator('#annual tbody tr td:last-child').allTextContents()).slice(0, 7);
      const labelsAre = expected => page.waitForFunction(text => [...document.querySelectorAll('#annualTrends text.end')].map(t => t.textContent).join() === text, expected.join());
      assert.deepEqual(await endLabels(), await lastColumn());
      assert.equal(await page.locator('#monthlyCaveat').isVisible(), false);
      const unfiltered = await endLabels();
      await page.locator('#q').fill('lambda');
      await page.waitForFunction(text => [...document.querySelectorAll('#annualTrends text.end')].map(t => t.textContent).join() !== text, unfiltered.join());
      assert.equal(await panels.count(), 7);
      assert.deepEqual(await endLabels(), await lastColumn());
      await page.locator('#clear').click();
      await labelsAre(unfiltered);

      // A service, release type or facet filter replaces the panels with a notice, and the monthly chart carries it too.
      // With a service filter the table also drops the change on the previous year, which would read tagging as growth.
      const panelParts = ['#periodKey', '#annualPicker', '#panelHint'];
      for (const id of panelParts) assert.ok(await page.locator(id).isVisible(), `${id} is hidden`);
      for (const [filter, value, notice, changeRows] of [['service', 'aws-lambda', /Service tags are missing on \d+% of Pre-COVID/, 0],
        ['type', 'enhancement', /Release types were recorded only from 2021/, 1], ['facet', 'performance', /Enhancement facets were recorded only from 2021/, 1]]) {
        await page.locator('#' + filter).selectOption(value);
        await page.locator('#annualTrends .panel').first().waitFor({ state: 'detached' });
        assert.match(await page.locator('#annualTrends').innerText(), notice, filter);
        assert.match(await page.locator('#annualTrends').innerText(), /panels are not drawn/, filter);
        // The notice spans the whole row, and what describes the panels is hidden with them.
        for (const id of panelParts) assert.equal(await page.locator(id).isVisible(), false, `${filter}: ${id} is visible`);
        assert.ok(await page.locator('#annualTrends .panel-notice').evaluate(node => node.offsetWidth >= node.parentElement.clientWidth - 1), filter + ': notice is narrower than the panel area');
        assert.match(await page.locator('#monthlyCaveat').innerText(), notice, filter);
        assert.equal(await page.locator('#annual tbody tr.change').count(), changeRows, filter);
        assert.equal(await page.locator('#annual thead tr:last-child th').count() - 1, years, filter);
        await page.locator('#clear').click();
        await labelsAre(unfiltered);
        assert.equal(await page.locator('#monthlyCaveat').isVisible(), false);
        assert.equal(await page.locator('#annual tbody tr.change').count(), 1);
        for (const id of panelParts) assert.ok(await page.locator(id).isVisible(), `after reset: ${id} is hidden`);
      }

      const first = page.locator('#annualLegend input[value="1"]');
      await first.uncheck();
      assert.equal(await panels.count(), 6);
      await first.check();
      await page.locator('#annualLegend input[value="total"]').check();
      assert.equal(await panels.count(), 8);

      const point = page.locator('#annualTrends rect.hit[data-series="1"]').first();
      await point.hover();
      assert.match(await page.locator('.tip').innerText(), /Parameter change/);
      await point.click();
      assert.match(await page.locator('#selection').innerText(), /Parameter change/);
      assert.equal(await page.locator('#annualTrends circle.selected').count(), 1);

      // Early months are too thin to point at; a level 2 segment in a recent full month is not.
      await page.locator('#monthly rect.seg.lv2[data-month="2026-09"]').hover();
      assert.equal(await page.locator('.tip div').count(), 8);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'page scrolls sideways');
      console.log(width + 'px: panels, filters, series picker, tooltips, drill-down and page width passed');
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
check().catch(error => { console.error(error); process.exitCode = 1; });
