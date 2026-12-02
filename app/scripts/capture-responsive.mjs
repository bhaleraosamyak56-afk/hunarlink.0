#!/usr/bin/env node
import { spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const appDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const outputDir = path.join(appDir, 'screenshots');
const args = process.argv.slice(2);
const readArg = (name, fallback) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : fallback;
};
const label = readArg('--label', '');
if (!label || !/^[a-zA-Z0-9_-]+$/.test(label)) {
  console.error(
    'Usage: node scripts/capture-responsive.mjs --label before|after ' +
      '[--routes "/,/orders,..."] [--base http://127.0.0.1:8123] [--port 5173]'
  );
  process.exit(2);
}

const defaultRoutes = [
  '/',
  '/category/shawls',
  '/product?id=hl-pash-001',
  '/orders',
  '/passport/demo',
  '/artisans',
  '/artisan?id=demo',
  '/checkout'
];
const routesArg = readArg('--routes', '');
const routes = routesArg ? routesArg.split(',').map((route) => route.trim()).filter(Boolean) : defaultRoutes;
const widths = [390, 768, 1280];
/* The capture runs against the dev server by default. Pass --base to shoot a
   different origin instead (a built preview: `npm run serve` on :8123). */
const port = readArg('--port', '5173');
const baseUrl = readArg('--base', `http://127.0.0.1:${port}`).replace(/\/$/, '');
let server;
let browser;

async function waitForVite(child) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`Vite exited with code ${child.exitCode}`);
    try {
      const response = await fetch(baseUrl);
      if (response.ok) return;
    } catch {
      // Vite has not opened the port yet.
    }
    await delay(500);
  }
  throw new Error('Timed out waiting for Vite at ' + baseUrl);
}

try {
  let chromium;
  try {
    ({ chromium } = await import('playwright'));
  } catch {
    throw new Error('Playwright is not installed. Run npm install in app, then npx playwright install chromium.');
  }

  await mkdir(outputDir, { recursive: true });
  const external = Boolean(readArg('--external', '')) ;
  server = external ? null : spawn(
    process.execPath,
    [path.join(appDir, 'node_modules/vite/bin/vite.js'), '--host', '127.0.0.1', '--port', port, '--strictPort'],
    { cwd: appDir, stdio: 'inherit', env: process.env }
  );
  if (server) await waitForVite(server);
  browser = await chromium.launch({ headless: true });

  for (const route of routes) {
    for (const width of widths) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, deviceScaleFactor: 1 });
      try {
        /* `new URL('/orders', 'http://host/hunarlink')` resolves to the site
           root and shoots a 404, because a leading slash means "from the
           origin". Joining by hand keeps the path prefix the built preview is
           served under. */
        const baseWithSlash = baseUrl.replace(/\/+$/, '') + '/';
        const target = new URL(route.replace(/^\/+/, ''), baseWithSlash).href;
        await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 45_000 });
        await page.waitForTimeout(1200);
        const routeSlug = route === '/' ? 'home' : route
          .replace(/^\//, '')
          .replace(/[?#=&/]+/g, '-')
          .replace(/[^a-zA-Z0-9_-]/g, '')
          .replace(/^-+|-+$/g, '') || 'page';
        const filename = `${label}-${routeSlug}-${width}.png`;
        await page.screenshot({ path: path.join(outputDir, filename), fullPage: true, animations: 'disabled' });
        console.log(`Saved ${path.join('screenshots', filename)}`);
      } finally {
        await page.close();
      }
    }
  }
} catch (error) {
  console.error(error?.stack || error);
  process.exitCode = 1;
} finally {
  if (browser) await browser.close();
  if (server && server.exitCode === null) {
    server.kill('SIGTERM');
    await Promise.race([new Promise((resolve) => server.once('exit', resolve)), delay(5_000)]);
    if (server.exitCode === null) server.kill('SIGKILL');
  }
}
