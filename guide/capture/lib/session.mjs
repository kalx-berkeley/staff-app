// What a capture script gets as `s`: the page, plus helpers that move a fake
// cursor (desktop) or show taps (phone), type at a human pace, zoom into part
// of the page, and record. Recording starts at the first s.open() and stops
// when the script ends, so the clip never shows a blank page loading.

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import ffmpeg from 'ffmpeg-static';
import { BASE_URL } from './config.mjs';

const ZOOM_MS = 400;

// Injected into every page: the cursor and the click ripple, drawn above
// everything and outside <body> so zooming the page doesn't scale them.
const OVERLAY = String.raw`
(() => {
  const install = () => {
    if (document.getElementById('guide-cursor')) return;
    const style = document.createElement('style');
    style.textContent = ${'`'}
      #guide-cursor { position: fixed; left: 0; top: 0; width: 22px; height: 22px;
        z-index: 2147483647; pointer-events: none; transform: translate(-100px, -100px);
        transition-property: transform; transition-timing-function: cubic-bezier(.45,.05,.35,1); }
      #guide-cursor svg { filter: drop-shadow(0 1px 2px rgba(0,0,0,.45)); }
      #guide-cursor.touch svg { display: none; }
      .guide-ripple { position: fixed; z-index: 2147483646; pointer-events: none;
        width: 36px; height: 36px; margin: -18px 0 0 -18px; border-radius: 50%;
        background: rgba(74,144,226,.35); border: 2px solid rgba(74,144,226,.9);
        animation: guide-ripple 500ms ease-out forwards; }
      @keyframes guide-ripple { from { transform: scale(.3); opacity: 1 } to { transform: scale(1.4); opacity: 0 } }
      .guide-highlight { position: absolute; z-index: 2147483645; pointer-events: none;
        border: 3px solid #4a90e2; border-radius: 8px;
        box-shadow: 0 0 0 4px rgba(74,144,226,.25), 0 0 0 100vmax rgba(17,24,39,.18);
        opacity: 0; transition: opacity 250ms ease; }
      .guide-highlight.on { opacity: 1; }
      html.guide-zoom > body { transition: transform ${ZOOM_MS}ms cubic-bezier(.45,.05,.35,1); }
    ${'`'};
    document.documentElement.appendChild(style);
    const cursor = document.createElement('div');
    cursor.id = 'guide-cursor';
    cursor.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2l14 9.5-6.2 1.2 3.6 6.6-2.7 1.4-3.6-6.6L3 18.5z" fill="#111" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(cursor);
  };
  if (document.documentElement) install();
  document.addEventListener('DOMContentLoaded', install);
})();
`;

/**
 * Make the `s` a capture script runs with.
 * @param {import('playwright').Page} page
 * @param {{ isPhone: boolean, outDir: string, viewportName: string }} options
 */
export function createSession(page, { isPhone, outDir, viewportName }) {
  let cursor = { x: isPhone ? -100 : 640, y: isPhone ? -100 : 420 };
  let recorder = null;
  let zoomed = false;

  const pause = (ms) => page.waitForTimeout(ms);

  // Put the cursor back where it was after a page load. A full page load can
  // redirect (a sub-site's / to its first page), so retry until it settles.
  async function showCursor() {
    for (let attempt = 0; ; attempt++) {
      try {
        await placeCursor();
        return;
      } catch (error) {
        if (attempt === 5 || !/context was destroyed|navigat/i.test(String(error))) throw error;
        await page.waitForLoadState('networkidle');
      }
    }
  }

  async function placeCursor() {
    await page.evaluate(
      ({ x, y, touch }) => {
        const el = document.getElementById('guide-cursor');
        if (!el) return;
        el.classList.toggle('touch', touch);
        el.style.transitionDuration = '0ms';
        el.style.transform = `translate(${x}px, ${y}px)`;
      },
      { ...cursor, touch: isPhone },
    );
  }

  async function moveTo(x, y) {
    if (isPhone) {
      cursor = { x, y };
      return;
    }
    const distance = Math.hypot(x - cursor.x, y - cursor.y);
    const ms = Math.round(Math.min(900, Math.max(250, distance * 1.1)));
    await page.evaluate(
      ({ x, y, ms }) => {
        const el = document.getElementById('guide-cursor');
        if (!el) return;
        el.style.transitionDuration = `${ms}ms`;
        el.style.transform = `translate(${x}px, ${y}px)`;
      },
      { x, y, ms },
    );
    cursor = { x, y };
    await pause(ms + 60);
  }

  async function ripple() {
    await page.evaluate(({ x, y }) => {
      const el = document.createElement('div');
      el.className = 'guide-ripple';
      el.style.left = `${x}px`;
      el.style.top = `${y}px`;
      document.documentElement.appendChild(el);
      setTimeout(() => el.remove(), 600);
    }, cursor);
  }

  async function pointAt(locator) {
    await locator.evaluate((el) => el.scrollIntoView({ behavior: 'smooth', block: 'center' }));
    await pause(450);
    const box = await locator.boundingBox();
    if (!box) throw new Error(`Can't point at ${locator}: it isn't visible`);
    // A little left of centre and below, as a hand would
    await moveTo(box.x + Math.min(box.width / 2, 40), box.y + box.height / 2 + 2);
  }

  // A ring around an element, dimming the rest of the page, so the viewer
  // sees what the clip is pointing out. It's inside <body>, so a zoom scales
  // it with the element.
  async function showHighlight(locator) {
    await locator.evaluate((el) => {
      document.querySelectorAll('.guide-highlight').forEach((old) => old.remove());
      const rect = el.getBoundingClientRect();
      const body = document.body.getBoundingClientRect();
      const ring = document.createElement('div');
      ring.className = 'guide-highlight';
      const pad = 6;
      ring.style.left = `${rect.left - body.left - pad}px`;
      ring.style.top = `${rect.top - body.top - pad}px`;
      ring.style.width = `${rect.width + pad * 2}px`;
      ring.style.height = `${rect.height + pad * 2}px`;
      document.body.appendChild(ring);
      requestAnimationFrame(() => ring.classList.add('on'));
    });
    await pause(350);
  }

  async function hideHighlight() {
    await page.evaluate(() => {
      document.querySelectorAll('.guide-highlight').forEach((ring) => {
        ring.classList.remove('on');
        setTimeout(() => ring.remove(), 300);
      });
    });
    await pause(300);
  }

  async function startRecording() {
    const frames = fs.mkdtempSync(path.join(os.tmpdir(), 'kalx-guide-frames-'));
    const cdp = await page.context().newCDPSession(page);
    const list = [];
    cdp.on('Page.screencastFrame', async ({ data, metadata, sessionId }) => {
      const file = path.join(frames, `${String(list.length).padStart(6, '0')}.jpg`);
      fs.writeFileSync(file, Buffer.from(data, 'base64'));
      list.push({ file, at: metadata.timestamp });
      await cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {});
    });
    const { width, height } = page.viewportSize();
    const scale = await page.evaluate(() => window.devicePixelRatio);
    await cdp.send('Page.startScreencast', {
      format: 'jpeg',
      quality: 92,
      maxWidth: Math.round(width * scale),
      maxHeight: Math.round(height * scale),
      everyNthFrame: 1,
    });
    recorder = { cdp, frames, list };
  }

  async function finish() {
    if (zoomed) await s.zoomOut();
    fs.mkdirSync(outDir, { recursive: true });
    for (const ext of ['mp4', 'jpg', 'png']) {
      fs.rmSync(path.join(outDir, `${viewportName}.${ext}`), { force: true });
    }
    if (s.stillOnly) {
      await page.screenshot({ path: path.join(outDir, `${viewportName}.png`) });
      return;
    }
    if (!recorder) throw new Error('The script never called s.open(), so nothing was recorded');
    // Hold the last frame, so the result stays on screen before the loop
    await pause(1500);
    await recorder.cdp.send('Page.stopScreencast');
    await pause(200);
    const { list, frames } = recorder;
    if (list.length === 0) throw new Error('The recording has no frames');
    const end = list[list.length - 1].at + 1.5;
    const lines = list.flatMap(({ file, at }, i) => [
      `file '${file}'`,
      `duration ${((list[i + 1]?.at ?? end) - at).toFixed(3)}`,
    ]);
    // The concat demuxer ignores the last duration unless the file repeats
    lines.push(`file '${list[list.length - 1].file}'`);
    const concat = path.join(frames, 'frames.txt');
    fs.writeFileSync(concat, lines.join('\n'));
    const video = path.join(outDir, `${viewportName}.mp4`);
    run([
      '-f', 'concat', '-safe', '0', '-i', concat,
      '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30',
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '30', '-tune', 'animation', '-pix_fmt', 'yuv420p',
      '-movflags', '+faststart', '-an', video,
    ]);
    // The poster is the last frame: the task done, which is what someone
    // who never plays the clip most needs to see
    run(['-i', list[list.length - 1].file, '-q:v', '6', path.join(outDir, `${viewportName}.jpg`)]);
    if (process.env.GUIDE_KEEP_FRAMES) console.log(`frames kept in ${frames}`);
    else fs.rmSync(frames, { recursive: true, force: true });
  }

  const s = {
    page,
    isPhone,
    /** Record a still (a PNG of how the page ends up) instead of a clip. */
    stillOnly: false,

    /** Go to a path on the staff site, wait for it to settle, and start recording if not yet. */
    async open(urlPath) {
      await page.goto(new URL(urlPath, BASE_URL).toString(), { waitUntil: 'networkidle' });
      await showCursor();
      if (!recorder && !s.stillOnly) {
        await startRecording();
        await pause(700);
      }
    },

    /** Move to an element and click (or tap) it. */
    async click(locator) {
      await pointAt(locator);
      await ripple();
      await pause(120);
      await (isPhone ? locator.tap() : locator.click());
      await page.waitForLoadState('networkidle');
      await showCursor();
      await pause(500);
    },

    /**
     * Click a link in the pass giveaway's menu, opening the menu first on a
     * phone, where it's behind ☰.
     */
    async nav(name) {
      if (isPhone) await s.click(page.getByRole('button', { name: 'Open navigation' }));
      await s.click(page.getByRole('link', { name, exact: true }));
    },

    /**
     * The card (venue, promoter or show) with this name in a list's cards
     * view.
     */
    card(name) {
      return page
        .locator('.venue-card, .show-card')
        .filter({ has: page.getByRole('heading', { name, exact: true }) });
    },

    /**
     * Select some of an element's text with a mouse drag, as someone would
     * to tag a band in an event name.
     */
    async selectText(locator, text) {
      await locator.evaluate((el) => el.scrollIntoView({ block: 'center' }));
      const rect = await locator.evaluate((el, text) => {
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          const at = node.textContent.indexOf(text);
          if (at === -1) continue;
          const range = document.createRange();
          range.setStart(node, at);
          range.setEnd(node, at + text.length);
          const box = range.getBoundingClientRect();
          return { left: box.left, right: box.right, y: box.top + box.height / 2 };
        }
        return null;
      }, text);
      if (!rect) throw new Error(`"${text}" isn't in ${locator}`);
      await moveTo(rect.left + 1, rect.y);
      await page.mouse.move(rect.left + 1, rect.y);
      await page.mouse.down();
      const steps = 12;
      for (let i = 1; i <= steps; i++) {
        const x = rect.left + 1 + ((rect.right - rect.left - 2) * i) / steps;
        await page.mouse.move(x, rect.y);
        await page.evaluate(({ x, y }) => {
          const el = document.getElementById('guide-cursor');
          if (el) {
            el.style.transitionDuration = '0ms';
            el.style.transform = `translate(${x}px, ${y}px)`;
          }
        }, { x, y: rect.y });
        cursor = { x, y: rect.y };
        await pause(35);
      }
      await page.mouse.up();
      await pause(600);
    },

    /** Pick an option in a <select>, by its label. */
    async select(locator, label) {
      await pointAt(locator);
      await ripple();
      await locator.selectOption({ label });
      await pause(600);
    },

    /** Tick (or untick) a checkbox or radio button. */
    async check(locator, checked = true) {
      await pointAt(locator);
      await ripple();
      await locator.setChecked(checked);
      await pause(500);
    },

    /** Point at an element without clicking it, and linger. */
    async point(locator, ms = 900) {
      await pointAt(locator);
      await pause(ms);
    },

    /** Click a field and type into it at a human pace. */
    async type(locator, text) {
      await s.click(locator);
      await locator.pressSequentially(text, { delay: 55 });
      await pause(400);
    },

    /**
     * Point out an element: move to it and ring it for a moment. Use it for
     * what a step's text refers to ("the page names the account you're
     * signed in as"), so the viewer knows where to look.
     */
    async highlight(locator, ms = 1800) {
      await pointAt(locator);
      await showHighlight(locator);
      await pause(ms);
      await hideHighlight();
    },

    /**
     * Zoom into an element, only when it would be too small to read in the
     * clip otherwise (mostly on phones). It points at it and rings it first,
     * so the zoom has a visible reason. Call s.zoomOut() when done.
     */
    async zoomTo(locator, scale = 1.6) {
      await pointAt(locator);
      await showHighlight(locator);
      const box = await locator.boundingBox();
      if (!box) throw new Error(`Can't zoom to ${locator}: it isn't visible`);
      await page.evaluate(
        ({ x, y, scale }) => {
          document.documentElement.classList.add('guide-zoom');
          const body = document.body;
          body.style.transformOrigin = `${x + window.scrollX}px ${y + window.scrollY}px`;
          body.style.transform = `scale(${scale})`;
        },
        { x: box.x + box.width / 2, y: box.y + box.height / 2, scale },
      );
      zoomed = true;
      await pause(ZOOM_MS + 700);
    },

    async zoomOut() {
      await hideHighlight();
      await page.evaluate(() => {
        document.body.style.transform = '';
      });
      zoomed = false;
      await pause(ZOOM_MS + 300);
    },

    pause,
    finish,
  };
  return s;
}

export async function installOverlay(context) {
  await context.addInitScript(OVERLAY);
}

function run(args) {
  const result = spawnSync(ffmpeg, ['-hide_banner', '-loglevel', 'error', '-y', ...args]);
  if (result.status !== 0) throw new Error(`ffmpeg failed: ${result.stderr}`);
}
