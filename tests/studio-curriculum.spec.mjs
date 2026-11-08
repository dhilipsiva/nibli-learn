import { test, expect } from '@playwright/test';
import { readFile, readdir, stat } from 'node:fs/promises';
const course = JSON.parse(await readFile(new URL('../content/course.json', import.meta.url), 'utf8'));
const catalog = JSON.parse(await readFile(new URL('../content/labs.json', import.meta.url), 'utf8'));
const studios = course.lessons.filter(l => l.track === 'studio');
async function ready(page) { await expect(page.getByTestId('worker-status')).toHaveAttribute('data-state', 'ready'); }
async function open(page, lesson, a) {
  await page.goto(`/nibli-learn/#/lesson/${lesson.id}/activity/${a.id}`); await ready(page);
  await expect(page.getByRole('heading', { level: 1, name: a.title, exact: true })).toBeVisible();
  await expect(page.getByTestId('studio-context')).toContainText('domain review pending');
}
async function capture(page) {
  await page.addInitScript(() => {
    const Original = window.Worker; window.studioReplies = []; window.studioRequests = [];
    window.Worker = class extends Original {
      constructor(...args) { super(...args); this.addEventListener('message', e => window.studioReplies.push(typeof e.data === 'string' ? JSON.parse(e.data) : e.data)); }
      postMessage(v, ...args) { window.studioRequests.push(typeof v === 'string' ? JSON.parse(v) : v); return super.postMessage(v, ...args); }
    };
  });
}
async function lastRun(page) { return page.evaluate(() => window.studioReplies.map(r => r.result?.Ok?.operation).filter(Boolean).at(-1)); }
async function observed(page, expected, candidate = false) {
  await ready(page);
  const result = page.locator(candidate ? '.candidate-panel' : '.operation-results').getByTestId('operation-result');
  await expect(result).toHaveAttribute('data-family', expected.family);
  if (expected.family === 'decision') await expect(result.locator('[data-status]')).toHaveAttribute('data-status', expected.status);
  if (!candidate && expected.family !== 'failed') {
    const actual = (await lastRun(page)).result;
    if (expected.count !== undefined) expect(actual.count ?? actual.witnesses).toBe(expected.count);
    if (expected.value !== undefined) expect(actual.value).toBe(expected.value);
    if (expected.detail !== undefined) expect(actual.kind).toBe(expected.detail);
    if (expected.empty !== undefined) expect(actual.family === 'answers' ? actual.rows.length === 0 : actual.value === null).toBe(expected.empty);
  }
}
async function matchingReport(id) {
  const base = new URL('../target/', import.meta.url);
  const directories = await Promise.all((await readdir(base)).filter(n => n.startsWith('native-lab-check-'))
    .map(async name => ({ name, time: (await stat(new URL(name, base))).mtimeMs })));
  for (const { name } of directories.sort((a, b) => b.time - a.time)) {
    try {
      const report = JSON.parse(await readFile(new URL(`${name}/${id}/report.json`, base), 'utf8'));
      if (report.status === 'passed' && report.kit_sha256 === catalog.entries.find(l => l.id === id).kit_sha256) return report;
    } catch (error) { if (error.code !== 'ENOENT') throw error; }
  }
  throw new Error('Run just ci-native first: the studio capstone needs its actual matching scoped-application lab report.');
}

for (const lesson of studios) for (const a of lesson.activities) {
  test(`private studio actual observations, repairs and learning record: ${a.id}`, async ({ page }, testInfo) => {
    await capture(page); await open(page, lesson, a);
    if (a.operation) { await page.getByTestId('activity-run').click(); await observed(page, a.expected); }
    const witnessRuns = {};
    for (const action of a.actions) {
      const button = page.getByTestId(`action-${action.id}`); await expect(button).toBeEnabled(); await button.click();
      await observed(page, action.expected, action.scope === 'hypothetical'); await expect(button).toBeDisabled();
      if (a.id === 'studio.evidence-witnesses') witnessRuns[action.id] = (await lastRun(page)).result;
    }
    if (a.id === 'studio.evidence-witnesses') {
      const task = result => result.rows[0].find(binding => binding.variable === '$task');
      expect(task(witnessRuns.north).origin).toBe('generated_witness');
      expect(task(witnessRuns.north)).toEqual(task(witnessRuns.repeat));
      expect(task(witnessRuns.north).term).not.toEqual(task(witnessRuns.south).term);
    }
    if (a.local_lab) {
      await page.getByLabel('Local lab report JSON', { exact: true }).fill(JSON.stringify(await matchingReport(a.local_lab)));
      await page.getByRole('button', { name: 'Validate and attach supplied report', exact: true }).click();
      await expect(page.locator('.local-lab-panel')).toContainText('Report attached');
    }
    await page.getByRole('radio').nth(a.question.correct).check();
    await page.locator('.self-review input[type=checkbox]').check();
    await page.getByTestId('check-activity').click(); await expect(page.getByTestId('check-activity')).toHaveText('✓ Activity checked');
    await expect(page.getByRole('button', { name: 'Saved on this device', exact: true })).toBeVisible();
    await page.reload(); await ready(page); await expect(page.getByTestId('check-activity')).toHaveText('✓ Activity checked');
    await expect(page.getByTestId('studio-context')).toContainText('domain review pending');
    if (a.id === 'studio.evidence-episode') await page.screenshot({ path: testInfo.outputPath('studio-evidence-dark.png'), fullPage: true });
  });
}

test('studio context is keyboard accessible and stays readable at narrow widths', async ({ page }, testInfo) => {
  const lesson = studios[0]; await open(page, lesson, lesson.activities[0]);
  const context = page.getByTestId('studio-context');
  await context.locator('summary').focus(); await page.keyboard.press('Enter'); await expect(context).toContainText(lesson.studio.limits);
  await page.getByRole('button', { name: 'Reveal next hint', exact: true }).focus(); await page.keyboard.press('Enter');
  await expect(page.getByText(lesson.activities[0].hints[0], { exact: true })).toBeVisible();
  await page.getByTestId('theme-toggle').click(); await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(context.locator('summary')).toBeVisible(); await expect(context.getByText(lesson.studio.limits, { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('studio-context-light-mobile.png'), fullPage: true });
  await page.setViewportSize({ width: 1024, height: 900 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('studio-context-light-tablet.png'), fullPage: true });
});
