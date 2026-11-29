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
  CAPTURE_DIR,
  CLIPS_DIR,
  GUIDE_NOW,
  NETWORKS,
  USERS,
  VIEWPORTS,
} from './lib/config.mjs';
import { startBackend, startFrontend } from './lib/stack.mjs';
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
      const context = await browser.newContext({
        ...VIEWPORTS[viewportName],
        extraHTTPHeaders: headersFor(script.as),
        timezoneId: 'America/Los_Angeles',
        locale: 'en-US',
        colorScheme: 'light',
      });
      await installOverlay(context);
      const page = await context.newPage();
      await page.clock.install({ time: GUIDE_NOW });
      const s = createSession(page, {
        isPhone: viewportName === 'phone',
        outDir: path.join(CLIPS_DIR, name),
        viewportName,
      });
      s.stillOnly = Boolean(script.still);
      try {
        await script.run(s);
        await s.finish();
        console.log('done');
      } catch (error) {
        failed = true;
        console.log('failed');
        console.error(error);
        await page.screenshot({ path: path.join(CAPTURE_DIR, `failed-${name}-${viewportName}.png`) });
      } finally {
        await context.close();
        await stopBackend();
      }
    }
  }
} finally {
  for (const browser of browsers.values()) await browser.close();
  await stopFrontend();
}
process.exit(failed ? 1 : 0);
