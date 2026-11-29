/**
 * Every page of the staff site has a KALX Staff Guide page (guide/), so the
 * guide can't fall behind the site: each guide page lists the routes it
 * documents in its `covers:` front matter, and this test fails when
 *
 * - a route in a sub-site's *App.tsx has no guide page, or
 * - a guide page covers a route that doesn't exist (renamed or removed).
 *
 * Fix the first by writing or extending a guide page (guide/README.md says
 * how), not by exempting the route.
 */
import { describe, expect, it } from 'vitest';

// Each sub-site's routes, by file (e.g. ./pass-giveaway/PassGiveawayApp.tsx)
const APP_SOURCES = import.meta.glob('./*/*App.tsx', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

const GUIDE_DOCS = '../../guide/src/content/docs/';
const GUIDE_PAGES = import.meta.glob('../../guide/src/content/docs/**/*.{md,mdx}', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

// Routes no guide page needs: each with why.
const EXEMPT: Record<string, string> = {};

// Sub-sites whose guide pages are still to be written, by phase of
// docs/guide/specs/staff-guide/plan.md. Remove a prefix once its pages exist.
const PENDING_PREFIXES = [
  '/pass-giveaway/promotions', // phase 2
  '/pass-giveaway/staff', // phase 2
  '/pass-giveaway/dj', // phase 2
  '/admin', // phase 3
  '/analytics', // phase 3
  '/directory', // phase 5
  '/workforms', // phase 5
];

interface ParsedRoute {
  path: string;
  /** A redirect (Navigate or RoleBasedRedirect) or a catch-all, not a page. */
  redirect: boolean;
}

/** Read the <Route> tree of a sub-site's *App.tsx as full paths. */
export function parseRoutes(source: string, basePath: string): ParsedRoute[] {
  const routes: ParsedRoute[] = [];
  const stack: string[] = [basePath];
  const tag = /<Route(?![A-Za-z])|<\/Route>/g;
  let match: RegExpExecArray | null;
  while ((match = tag.exec(source))) {
    if (match[0] === '</Route>') {
      stack.pop();
      continue;
    }
    // Find the end of the opening tag, skipping {...} attribute values
    let depth = 0;
    let end = match.index + match[0].length;
    let selfClosing = false;
    for (; end < source.length; end++) {
      const char = source[end];
      if (char === '{') depth++;
      else if (char === '}') depth--;
      else if (depth === 0 && char === '>') {
        selfClosing = source[end - 1] === '/';
        break;
      }
    }
    const attributes = source.slice(match.index, end);
    tag.lastIndex = end;
    // Only the attributes outside {...}: a nested element's props don't count
    let outer = '';
    depth = 0;
    for (const char of attributes) {
      if (char === '{') depth++;
      if (depth === 0) outer += char;
      if (char === '}') depth--;
    }
    const parent = stack[stack.length - 1];
    const pathMatch = /\spath="([^"]*)"/.exec(outer);
    const isIndex = /\sindex(\s|\/|$)/.test(outer);
    let full = parent;
    if (pathMatch) {
      const own = pathMatch[1].replace(/^\/|\/$/g, '');
      full = own ? `${parent.replace(/\/$/, '')}/${own}` : parent;
    }
    full = full || '/';
    if (pathMatch || isIndex) {
      routes.push({
        path: full,
        redirect:
          full.endsWith('*') || /<Navigate\b|<RoleBasedRedirect\b/.test(attributes),
      });
    }
    if (!selfClosing) stack.push(pathMatch ? full : parent);
  }
  return routes;
}

function appRoutes(): string[] {
  const found = new Set<string>();
  for (const [file, source] of Object.entries(APP_SOURCES)) {
    // The folder is the sub-site's path, except the home page's
    const dir = file.split('/')[1];
    const basePath = dir === 'home' ? '' : `/${dir}`;
    for (const route of parseRoutes(source, basePath)) {
      if (!route.redirect) found.add(route.path);
    }
  }
  return [...found].sort();
}

/** A page's `covers:` list, from its front matter (inline or one per line). */
export function parseCovers(markdown: string): string[] {
  const frontMatter = /^---\n([\s\S]*?)\n---/.exec(markdown)?.[1] ?? '';
  const inline = /^covers:\s*\[(.*)\]\s*$/m.exec(frontMatter);
  if (inline) {
    return inline[1]
      .split(',')
      .map((item) => item.trim().replace(/^['"]|['"]$/g, ''))
      .filter(Boolean);
  }
  const block = /^covers:\s*\n((?:\s+-\s.*\n?)*)/m.exec(frontMatter);
  if (!block) return [];
  return block[1]
    .split('\n')
    .map((line) => line.replace(/^\s+-\s*/, '').trim().replace(/^['"]|['"]$/g, ''))
    .filter(Boolean);
}

function coveredRoutes(): Map<string, string[]> {
  const covered = new Map<string, string[]>();
  for (const [page, markdown] of Object.entries(GUIDE_PAGES)) {
    for (const route of parseCovers(markdown)) {
      const pages = covered.get(route) ?? [];
      pages.push(page.replace(GUIDE_DOCS, ''));
      covered.set(route, pages);
    }
  }
  return covered;
}

describe('parseRoutes', () => {
  it('joins nested paths and skips redirects and layout routes', () => {
    const source = `
      <Routes>
        <Route path="/" element={<RoleBasedRedirect />} />
        <Route path="/staff" element={<Guard><Layout /></Guard>}>
          <Route index element={<Navigate to="/staff/shows" replace />} />
          <Route element={<Outlet />}>
            <Route path="shows/:id" element={<Detail />} />
          </Route>
          <Route path="profile" element={<Profile section="Staff" />} />
        </Route>
        <Route path="*" element={<RoleBasedRedirect />} />
      </Routes>`;
    expect(parseRoutes(source, '/pass-giveaway')).toEqual([
      { path: '/pass-giveaway', redirect: true },
      { path: '/pass-giveaway/staff', redirect: false },
      { path: '/pass-giveaway/staff', redirect: true },
      { path: '/pass-giveaway/staff/shows/:id', redirect: false },
      { path: '/pass-giveaway/staff/profile', redirect: false },
      { path: '/pass-giveaway/*', redirect: true },
    ]);
  });
});

describe('parseCovers', () => {
  it('reads inline and block lists', () => {
    expect(parseCovers("---\ntitle: X\ncovers: ['/a', \"/b\"]\n---\nBody")).toEqual(['/a', '/b']);
    expect(parseCovers('---\ncovers:\n  - /a\n  - /b/:id\nroles: [staff]\n---\n')).toEqual([
      '/a',
      '/b/:id',
    ]);
    expect(parseCovers('---\ntitle: X\n---\n')).toEqual([]);
  });
});

describe('KALX Staff Guide coverage', () => {
  const routes = appRoutes();
  const covered = coveredRoutes();

  it('finds the routes and the guide pages', () => {
    expect(Object.keys(GUIDE_PAGES).length).toBeGreaterThan(0);
    expect(routes).toContain('/pass-giveaway/promotions/shows/new');
    expect(routes).toContain('/');
  });

  it('has a guide page for every route', () => {
    const missing = routes.filter(
      (route) =>
        !covered.has(route) &&
        !(route in EXEMPT) &&
        !PENDING_PREFIXES.some((prefix) => route === prefix || route.startsWith(`${prefix}/`)),
    );
    expect(missing, 'Add these to a guide page\'s "covers:" (see guide/README.md)').toEqual([]);
  });

  it('covers only routes that exist', () => {
    const stale = [...covered.entries()]
      .filter(([route]) => !routes.includes(route))
      .map(([route, pages]) => `${route} (${pages.join(', ')})`);
    expect(stale, 'These guide pages cover a route that no longer exists').toEqual([]);
  });
});
