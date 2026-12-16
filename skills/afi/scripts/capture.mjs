#!/usr/bin/env node
// Run declarative scenarios against a local test server.
import { createRequire } from 'node:module';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const ops = {
  click: ['selector'], hover: ['selector'], focus: ['selector'],
  fill: ['selector', 'value'], select: ['selector', 'value'], press: ['key'],
  visible: ['selector'], hidden: ['selector'], text: ['selector', 'value'],
  exact: ['selector', 'value'], count: ['selector', 'value'], reload: [], shot: [], full: [],
};
const allowed = new Set(['url', 'width', 'height', 'mobile', 'theme', 'locale', 'motion', 'axe', 'steps']);
function ensure(ok, message) {
  if (!ok) throw new Error(message);
}

export function parsePlan(raw) {
  ensure(raw && typeof raw === 'object' && Object.keys(raw).every(k => allowed.has(k)), 'Unknown scenario options');
  const plan = {
    width: 1440, height: 900, mobile: false, theme: 'light', locale: 'en-US',
    motion: 'no-preference', axe: false, ...raw,
  };
  const url = new URL(plan.url);
  ensure(['http:', 'https:'].includes(url.protocol) && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
    && !url.username && !url.password, 'Provide a loopback URL without credentials');
  for (const n of [plan.width, plan.height]) {
    ensure(Number.isInteger(n) && n >= 200 && n <= 4096, 'Dimensions must be between 200 and 4096 pixels');
  }
  ensure(['dark', 'light'].includes(plan.theme) && ['reduce', 'no-preference'].includes(plan.motion)
    && typeof plan.mobile === 'boolean' && typeof plan.axe === 'boolean'
    && typeof plan.locale === 'string' && Intl.getCanonicalLocales(plan.locale).length === 1,
  'Invalid browser settings');
  ensure(Array.isArray(plan.steps) && plan.steps.length <= 100, 'Provide an array of up to 100 steps');
  for (const [i, step] of plan.steps.entries()) {
    const err = 'Invalid step ' + (i + 1);
    ensure(step && typeof step.op === 'string' && Object.hasOwn(ops, step.op), err);
    const fields = ops[step.op];
    ensure(Object.keys(step).every(k => k === 'op' || fields.includes(k)), err);
    for (const k of fields) {
      if (step.op === 'count' && k === 'value') {
        ensure(Number.isSafeInteger(step.value) && step.value >= 0, err);
        continue;
      }
      ensure(typeof step[k] === 'string' && (step[k].trim() || (step.op === 'fill' && k === 'value')), err);
    }
  }
  ensure(plan.steps.some(s => s.op === 'shot' || s.op === 'full'), 'Include a shot or full capture step');
  return plan;
}

function dependencies(plan) {
  const from = process.env.AFI_BROWSER_HOME
    ? resolve(process.env.AFI_BROWSER_HOME, 'package.json') : import.meta.url;
  const require = createRequire(from);
  try {
    return { chromium: require('playwright').chromium, axe: plan.axe ? require('axe-core').source : null };
  } catch {
    throw new Error('Missing dependencies. Check AFI_BROWSER_HOME, playwright and axe-core.');
  }
}

// Metrics are diagnostic hints. Keep form values and DOM snippets out of the trace.
async function measure(page, axe) {
  const metrics = await page.evaluate(() => {
    const html = document.documentElement;
    const rect = document.activeElement?.getBoundingClientRect();
    const heads = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role="heading"]')]
      .filter(el => el.getClientRects().length && getComputedStyle(el).visibility === 'visible'
        && !el.closest('[aria-hidden=true]'))
      .map(el => el.getAttribute('aria-level') || el.tagName.slice(1));
    return {
      viewport: [innerWidth, innerHeight], layoutViewport: [html.clientWidth, html.clientHeight],
      contentWidth: html.scrollWidth,
      overflowX: Math.max(0, html.scrollWidth - html.clientWidth),
      headingLevels: heads.slice(0, 100),
      focus: rect && document.activeElement !== document.body
        ? { tag: document.activeElement.tagName, box: [rect.x, rect.y, rect.width, rect.height] } : null,
    };
  });
  if (axe) {
    await page.addScriptTag({ content: axe });
    metrics.accessibility = await page.evaluate(async () => {
      const result = await window.axe.run(document, { runOnly: { type: 'tag',
        values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] } });
      const compact = rows => rows.map(({ id, impact, nodes }) => ({ id, impact, count: nodes.length }));
      return { violations: compact(result.violations), review: compact(result.incomplete) };
    });
  }
  return metrics;
}

async function act(page, step, row) {
  const target = step.selector ? page.locator(step.selector) : null;
  switch (step.op) {
    case 'press': return page.keyboard.press(step.key);
    case 'reload': return page.reload({ waitUntil: 'domcontentloaded' });
    case 'fill': return target.fill(step.value);
    case 'select': return target.selectOption(step.value);
    case 'visible':
    case 'hidden': return target.waitFor({ state: step.op });
    case 'count':
      row.expectedCount = step.value;
      row.actualCount = await target.count();
      ensure(row.actualCount === step.value, 'Unexpected element count');
      break;
    case 'exact':
    case 'text': {
      const matching = target.filter({ hasText: step.value });
      await matching.waitFor({ state: 'visible' });
      const actual = await matching.innerText();
      ensure(step.op === 'exact' ? actual.trim() === step.value : actual.includes(step.value),
        'Unexpected visible text');
      break;
    }
    default: return target[step.op]();
  }
}

export async function capture(raw, out) {
  const plan = parsePlan(raw);
  const { chromium, axe } = dependencies(plan);
  const { url, steps, ...environment } = plan;
  const origin = new URL(url).origin;
  const trace = {
    environment, started: new Date().toISOString(), blockedRequests: 0,
    pageErrors: 0, responsesInError: 0, steps: [], complete: false,
  };
  const launch = process.env.AFI_CHROME === '1' ? { channel: 'chrome' } : {};
  await mkdir(out, { mode: 0o700 });
  let browser, page;
  try {
    browser = await chromium.launch(launch);
    const context = await browser.newContext({
      viewport: { width: plan.width, height: plan.height }, deviceScaleFactor: 1,
      isMobile: plan.mobile, hasTouch: plan.mobile, colorScheme: plan.theme,
      locale: plan.locale, reducedMotion: plan.motion, serviceWorkers: 'block', acceptDownloads: false,
    });
    context.setDefaultTimeout(5000);
    context.setDefaultNavigationTimeout(15000);
    await context.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      trace.blockedRequests++;
      return route.abort();
    });
    await context.routeWebSocket('**/*', socket => {
      const dest = new URL(socket.url());
      dest.protocol = dest.protocol === 'wss:' ? 'https:' : 'http:';
      if (dest.origin === origin) socket.connectToServer();
      else {
        trace.blockedRequests++;
        socket.close();
      }
    });
    page = await context.newPage();
    page.on('pageerror', () => trace.pageErrors++);
    page.on('response', r => { if (r.status() >= 400) trace.responsesInError++; });
    const response = await page.goto(url, { waitUntil: 'domcontentloaded' });
    ensure(response?.ok(), 'Initial page load failed');
    for (const [index, step] of steps.entries()) {
      const row = { n: index + 1, op: step.op, ok: false };
      trace.steps.push(row);
      if (step.op === 'shot' || step.op === 'full') {
        const name = String(row.n).padStart(2, '0') + '.png';
        await page.screenshot({ path: join(out, name), fullPage: step.op === 'full' });
        row.image = name;
        row.metrics = await measure(page, axe);
      } else {
        const result = await act(page, step, row);
        if (step.op === 'reload') ensure(result?.ok(), 'Page reload failed');
      }
      ensure(new URL(page.url()).origin === origin, 'Navigation left the test origin');
      row.ok = true;
    }
    trace.complete = true;
  } catch (error) {
    trace.failure = error.name;
    if (page && !page.isClosed()) {
      await page.screenshot({ path: join(out, 'failure.png'), timeout: 2500 }).catch(() => {});
    }
    if (!browser) throw new Error('Chromium is unavailable. Install Chromium or set AFI_CHROME=1 to use local Chrome.');
    throw new Error('Scenario failed at step ' + trace.steps.length + ' (' + error.name + '). See trace.json.');
  } finally {
    try {
      await browser?.close();
    } finally {
      await writeFile(join(out, 'trace.json'), JSON.stringify(trace, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
    }
  }
  return trace;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    ensure(process.argv.length === 4, 'Run node capture.mjs scenario.json new-output-directory');
    const data = JSON.parse(await readFile(process.argv[2], 'utf8'));
    const trace = await capture(data, resolve(process.argv[3]));
    console.log('Scenario completed · ' + trace.steps.length + ' steps · ' + trace.blockedRequests + ' blocked requests');
  } catch (error) {
    console.error('AFI — ' + error.message);
    process.exitCode = 1;
  }
}
