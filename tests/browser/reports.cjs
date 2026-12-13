// Recette facultative hors ligne. Aucune cible ni donnée d'audit réelle.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '../..');
const fixture = 'tests/fixtures/findings/manifest-1.2.0.json';

function generate(directory, mode) {
  const output = path.join(directory, mode + '.html');
  execFileSync('bash', ['bin/report_html.sh', '--' + mode, fixture, output.replaceAll('\\', '/')], { cwd: root });
  const html = fs.readFileSync(output, 'utf8');
  fs.unlinkSync(output);
  return html;
}

// Vérifier le texte visible et les deux extrémités du dégradé d'en-tête.
function leastContrast() {
  function luminance(rgb) {
    return rgb.match(/\d+/g).slice(0, 3).map(v => v / 255)
      .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
      .reduce((sum, v, i) => sum + [0.2126, 0.7152, 0.0722][i] * v, 0);
  }
  function background(el) {
    const css = getComputedStyle(el);
    const stops = css.backgroundImage.match(/rgb\([^)]+\)/g);
    if (stops) return stops.map(luminance);
    if (css.backgroundColor !== 'rgba(0, 0, 0, 0)') return [luminance(css.backgroundColor)];
    return el.parentElement ? background(el.parentElement) : [1];
  }
  let minimum = Infinity;
  for (const el of document.querySelectorAll('body *')) {
    if (!el.offsetWidth || ![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const fg = luminance(getComputedStyle(el).color);
    for (const bg of background(el)) {
      minimum = Math.min(minimum, (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05));
    }
  }
  return minimum;
}

async function checkReport(page, html, mode) {
  await page.setContent(html);
  if (mode === 'shareable') {
    assert.match(html, /Copie à contrôler/);
    assert.doesNotMatch(html, /192\.0\.2\.|web-01\.example\.invalid|synthetic-tls-check\.json/);
  }
  const minima = [];
  for (const media of ['screen', 'print']) {
    for (const colorScheme of ['light', 'dark']) {
      await page.emulateMedia({ media, colorScheme });
      for (const width of [320, 390, 768, 1280]) {
        await page.setViewportSize({ width, height: 820 });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width,
          [mode, media, colorScheme, width].join(' '));
      }
      const ratio = await page.evaluate(leastContrast);
      assert.ok(Number.isFinite(ratio) && ratio >= 4.5, [mode, media, colorScheme, ratio].join(' '));
      minima.push(ratio.toFixed(2));
    }
  }
  const print = await page.pdf({ format: 'A4' });
  assert.equal(print.subarray(0, 5).toString(), '%PDF-');
  await page.emulateMedia({ media: 'screen', colorScheme: 'dark' });
  for (const zoom of [2, 4]) {
    await page.evaluate(value => { document.documentElement.style.zoom = value; }, zoom);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 1280);
  }
  await page.evaluate(() => {
    document.documentElement.style.zoom = '';
    for (const item of document.querySelectorAll('code,h3')) item.textContent += 'X'.repeat(320);
  });
  await page.setViewportSize({ width: 320, height: 820 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320);
  const table = page.locator('.table-wrap[tabindex="0"]').first();
  await table.scrollIntoViewIfNeeded();
  await table.focus();
  await page.keyboard.press('ArrowRight');
  await page.waitForFunction(() => document.activeElement.scrollLeft > 0);
  console.log(mode, 'contrastes écran et impression', minima.join(' / '));
}

async function main() {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'audit-report-'));
  const browser = await chromium.launch({
    channel: process.env.CHROME_CHANNEL || 'chrome',
    args: ['--disable-background-networking'],
  });
  try {
    const page = await browser.newPage({ locale: 'fr-FR', reducedMotion: 'reduce', serviceWorkers: 'block' });
    page.setDefaultTimeout(5000);
    await page.route('**/*', route => route.abort());
    for (const mode of ['private', 'shareable', 'technical']) {
      await checkReport(page, generate(directory, mode), mode);
    }
  } finally {
    await browser.close();
    fs.rmdirSync(directory);
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
