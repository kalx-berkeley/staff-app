// Records KALX Staff Guide clips. See README.md.
//
//   npm run capture -- sign-in            one clip, every viewport it has
//   npm run capture -- sign-in --phone    just its phone recording
//   npm run capture -- --all              every clip

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright';
import {
  BACKEND_PORT,
  CAPTURE_DIR,
  FRONTEND_PORT,
  CLIPS_DIR,
  GUIDE_NOW,
  NETWORKS,
  USERS,
  VIEWPORTS,
} from './lib/config.mjs';
import { startBackend, startFrontend, startStudioAgent } from './lib/stack.mjs';
import { createSession, installOverlay } from './lib/session.mjs';

const SCRIPTS_DIR = path.join(CAPTURE_DIR, 'scripts');

const args = process.argv.slice(2);
const only = ['desktop', 'phone'].filter((name) => args.includes(`--${name}`));
let names = args.filter((arg) => !arg.startsWith('--'));
if (args.includes('--all')) {
  names = fs
    .readdirSync(SCRIPTS_DIR)
    .filter((file) => file.endsWith('.mjs'))
    .map((file) => file.replace(/\.mjs$/, ''));
}
if (names.length === 0) {
  console.error('Usage: npm run capture -- <clip name>... [--desktop|--phone], or --all');
  process.exit(2);
}

function headersFor(as) {
  if (as in NETWORKS) return NETWORKS[as];
  if (as in USERS) return { 'X-Forwarded-User': USERS[as] };
  throw new Error(`Unknown "as": ${as}. Use a key of USERS or NETWORKS in lib/config.mjs`);
}

// Two runs at once would share the ports, and each would stop the other's app
for (const port of [BACKEND_PORT, FRONTEND_PORT]) {
  const inUse = await fetch(`http://127.0.0.1:${port}/`).then(
    () => true,
    () => false,
  );
  if (inUse) {
    console.error(`Port ${port} is in use: is another capture running? Wait for it to finish.`);
    process.exit(2);
  }
}

const stopFrontend = await startFrontend();
// One browser per device scale factor: Chrome's screencast only records at
// the full resolution when the browser itself is started at that scale
const browsers = new Map();
async function browserFor(scale) {
  if (!browsers.has(scale)) {
    browsers.set(scale, await chromium.launch({ args: [`--force-device-scale-factor=${scale}`] }));
  }
  return browsers.get(scale);
}
let failed = false;
try {
  for (const name of names) {
    const file = path.join(SCRIPTS_DIR, `${name}.mjs`);
    if (!fs.existsSync(file)) {
      console.error(`No capture script ${path.relative(process.cwd(), file)}`);
      failed = true;
      continue;
    }
    const script = (await import(pathToFileURL(file))).default;
    const viewports = (script.viewports ?? ['desktop', 'phone']).filter(
      (viewport) => only.length === 0 || only.includes(viewport),
    );
    for (const viewportName of viewports) {
      process.stdout.write(`${name} (${viewportName})… `);
      // Every recording starts from the same seed data
      const stopBackend = await startBackend();
      const browser = await browserFor(VIEWPORTS[viewportName].deviceScaleFactor);
      // Caller ID clips get the studio agent, with simulated phone lines. Its
      // cert is from a CA only it trusts, as on the studio Mac.
      const agent = script.callerId ? await startStudioAgent() : null;
      const context = await browser.newContext({
        ...VIEWPORTS[viewportName],
        ignoreHTTPSErrors: Boolean(script.callerId),
        extraHTTPHeaders: headersFor(script.as),
        timezoneId: 'America/Los_Angeles',
        locale: 'en-US',
        colorScheme: 'light',
      });
      await installOverlay(context);
      const page = await context.newPage();
      await page.clock.install({ time: GUIDE_NOW });
      // A clip confirms what it asks for (Playwright would dismiss it)
      page.on('dialog', (dialog) => dialog.accept());
      // The seed has a spin match and station ID notifications, whose pop-ups
      // would cover the bottom of the DJ pages, so only the clips that ask
      // for them (spinMatches: true, stationIds: true) get them
      if (!script.spinMatches) {
        await page.route(/\/api\/dj\/spin-matches/, (route) =>
          route.fulfill({ status: 200, contentType: 'application/json', body: '[]' }),
        );
      }
      if (!script.stationIds) {
        await page.route(/\/api\/dj\/station-id-matches(\?|$)/, (route) =>
          route.fulfill({ status: 200, contentType: 'application/json', body: '[]' }),
        );
      }
      const s = createSession(page, {
        isPhone: viewportName === 'phone',
        outDir: path.join(CLIPS_DIR, name),
        viewportName,
      });
      s.stillOnly = Boolean(script.still);
      if (agent) s.fakeCall = agent.fakeCall;
      try {
        await script.run(s);
        await s.finish();
        console.log('done');
      } catch (error) {
        failed = true;
        console.log('failed');
        // The message names the step and what it was waiting for
        console.error(String(error.message ?? error).split('\n').slice(0, 6).join('\n'));
        console.error(`  on ${page.url()}`);
        // Scrolled to the top, where pages show their errors
        await page
          .evaluate(() => {
            for (const el of document.querySelectorAll('*')) if (el.scrollTop > 0) el.scrollTop = 0;
          })
          .catch(() => {});
        await page.screenshot({ path: path.join(CAPTURE_DIR, `failed-${name}-${viewportName}.png`) });
      } finally {
        await context.close();
        await agent?.stop();
        await stopBackend();
      }
    }
  }
} finally {
  for (const browser of browsers.values()) await browser.close();
  await stopFrontend();
}
process.exit(failed ? 1 : 0);
