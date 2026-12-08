// Starts and stops the app the capture scripts record: the backend, with its
// clock frozen and a freshly seeded database, and the Vite dev server.

import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import https from 'node:https';
import os from 'node:os';
import path from 'node:path';
import { AGENT_PORT, BACKEND_PORT, BASE_URL, FRONTEND_PORT, REPO } from './config.mjs';

const work = fs.mkdtempSync(path.join(os.tmpdir(), 'kalx-guide-'));

async function waitFor(url, label, child, log) {
  for (let i = 0; i < 120; i++) {
    if (child.exitCode !== null) break;
    try {
      const response = await fetch(url);
      if (response.status < 500) return;
    } catch {
      // Not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`${label} didn't start. Its log is ${log}`);
}

function start(label, command, args, options) {
  const log = path.join(work, `${label}.log`);
  const out = fs.openSync(log, 'w');
  const child = spawn(command, args, { ...options, stdio: ['ignore', out, out] });
  return { child, log };
}

function stop(child) {
  if (child.exitCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    child.once('exit', resolve);
    child.kill('SIGTERM');
  });
}

/**
 * Start the backend on a new copy of the guide's seed data.
 * @returns {Promise<() => Promise<void>>} A function that stops it
 */
export async function startBackend() {
  const backend = path.join(REPO, 'backend');
  const python = path.join(backend, 'venv', 'bin', 'python');
  if (!fs.existsSync(python)) {
    throw new Error('backend/venv is missing. The run-staff-app skill says how to create it.');
  }
  const { child, log } = start(
    'backend',
    python,
    ['scripts/run_guide_backend.py', '--port', String(BACKEND_PORT)],
    {
      cwd: backend,
      env: {
        ...process.env,
        TESTING: '1',
        DATABASE_URL: `sqlite:///${path.join(work, 'guide.db')}`,
        ENVIRONMENT: 'production',
        CORS_ORIGINS: BASE_URL,
        // Spin matches only run with a Spinitron key. The seeded schedule and
        // spins are cached, so nothing asks Spinitron while they're fresh.
        SPINITRON_API_KEY: 'guide-placeholder',
        // Nothing listens there, so no email goes anywhere
        LOCAL_SMTP_PORT: '2',
        // The caller ID clips' DJ pages connect to the simulated studio agent
        CALLER_ID_ENABLED: 'true',
        STAFF_PHOTO_DIR: path.join(work, 'photos'),
        VENUE_LOGO_DIR: path.join(work, 'logos'),
      },
    },
  );
  await waitFor(`http://127.0.0.1:${BACKEND_PORT}/health`, 'The backend', child, log);
  return () => stop(child);
}

/**
 * Start the Vite dev server, proxying to the guide's backend.
 * @returns {Promise<() => Promise<void>>} A function that stops it
 */
export async function startFrontend() {
  const frontend = path.join(REPO, 'frontend');
  if (!fs.existsSync(path.join(frontend, 'node_modules'))) {
    throw new Error('frontend/node_modules is missing. Run npm install in frontend/ first.');
  }
  const { child, log } = start(
    'frontend',
    path.join(frontend, 'node_modules', '.bin', 'vite'),
    ['--port', String(FRONTEND_PORT), '--strictPort'],
    {
      cwd: frontend,
      // A build version, so the "new version" banner can be shown (see
      // scripts/new-version.mjs). The backend reports none, so it never shows
      // by itself.
      env: {
        ...process.env,
        VITE_BACKEND_URL: `http://127.0.0.1:${BACKEND_PORT}`,
        VITE_COMMIT_SHA: 'guide',
      },
    },
  );
  await waitFor(BASE_URL, 'The Vite dev server', child, log);
  return () => stop(child);
}

// A request to the studio agent, trusting the CA it made in its data folder
function agentRequest(dataDir, method, urlPath, body) {
  const ca = fs.existsSync(path.join(dataDir, 'ca.pem'))
    ? fs.readFileSync(path.join(dataDir, 'ca.pem'))
    : undefined;
  return new Promise((resolve, reject) => {
    const request = https.request(
      { host: 'localhost', port: AGENT_PORT, path: urlPath, method, ca, headers: { 'Content-Type': 'application/json' } },
      (response) => {
        response.resume();
        response.on('end', () => resolve(response.statusCode));
      },
    );
    request.on('error', reject);
    request.end(body ? JSON.stringify(body) : undefined);
  });
}

/**
 * Start the studio agent (studio-agent/) with simulated phone lines, for the
 * caller ID clips (`callerId: true`). It needs Go.
 * @returns {Promise<{ stop: () => Promise<void>, fakeCall: (call: object) => Promise<void> }>}
 */
export async function startStudioAgent() {
  const source = path.join(REPO, 'studio-agent');
  const binary = path.join(work, 'studio-agent');
  if (!fs.existsSync(binary)) {
    const built = spawnSync('go', ['build', '-o', binary, '.'], { cwd: source, encoding: 'utf8' });
    if (built.error || built.status !== 0) {
      throw new Error(`Building studio-agent/ needs Go: ${built.error?.message ?? built.stderr}`);
    }
  }
  const dataDir = path.join(work, 'studio-agent-data');
  const { child, log } = start('studio-agent', binary, ['run', '--simulate', '--data-dir', dataDir], {});
  for (let i = 0; ; i++) {
    if (child.exitCode !== null || i === 80) throw new Error(`The studio agent didn't start. Its log is ${log}`);
    try {
      if ((await agentRequest(dataDir, 'GET', '/')) === 200) break;
    } catch {
      // Not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return {
    stop: () => stop(child),
    /** Ring a simulated line: { line, number, name, rings } (see `studio-agent fake-call`) */
    fakeCall: async (call) => {
      const status = await agentRequest(dataDir, 'POST', '/simulate/call', call);
      if (status !== 202) throw new Error(`The studio agent refused the fake call (${status})`);
    },
  };
}
