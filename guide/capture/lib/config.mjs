// Settings shared by the capture tool and every capture script.

import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const CAPTURE_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const REPO = path.resolve(CAPTURE_DIR, '..', '..');
export const CLIPS_DIR = path.join(REPO, 'guide', 'public', 'clips');

// The guide's "today", 3:30pm Pacific (daylight saving time) on Thursday 12
// March 2026. Keep it in step with GUIDE_NOW in backend/scripts/seed_guide.py.
export const GUIDE_NOW = new Date('2026-03-12T22:30:00Z');

export const BACKEND_PORT = 8430;
export const FRONTEND_PORT = 3010;
// The studio agent's port, which the DJ pages always connect to
export const AGENT_PORT = 8765;
export const BASE_URL = `http://localhost:${FRONTEND_PORT}`;

// Who a capture script records as (its `as`). Each signed-in user is a
// person in backend/scripts/seed_guide.py's PEOPLE.
export const USERS = {
  promotions: 'robin.alvarez@example.com',
  'promotions-2': 'dana.whitfield@example.com',
  staff: 'sam.okafor@example.com',
  'new-staff': 'lee.nakamura@example.com',
  publicity: 'priya.raman@example.com',
  'site-admin': 'jordan.ellis@example.com',
  // A Sublist DJ who owns and DJs the Specialty Music Show "Lost Frequencies"
  'show-dj': 'marisol.vega@example.com',
  // On the staff of the Talk & Info Show "Bay Area Bulletin"
  'talk-show': 'theo.brandt@example.com',
  kenji: 'kenji.ito@example.com',
  // Under 21
  ava: 'ava.chen@example.com',
  // A Google account that isn't anyone's KALX address
  'wrong-account': 'sam.okafor.music@example.com',
};

// What Apache would send for a guest on each trusted network. The addresses
// are inside the default DJ_STUDIO_NETWORK and STATION_OFFICE_NETWORK
// (backend/app/config.py), and the station office one is outside the DJ
// studio's.
export const NETWORKS = {
  'dj-studio': { 'X-Forwarded-For': '192.168.1.20', 'X-DJ-Network': '1' },
  'station-office': { 'X-Forwarded-For': '192.168.5.20', 'X-Station-Office-Network': '1' },
};

export const VIEWPORTS = {
  desktop: { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 },
  phone: {
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  },
};
