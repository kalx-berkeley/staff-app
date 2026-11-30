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
import { GUIDE_PAGES, appRoutes, isPending, parseCovers, parseRoutes } from './test/guideSources';

// Routes no guide page needs: each with why.
const EXEMPT: Record<string, string> = {};

function coveredRoutes(): Map<string, string[]> {
  const covered = new Map<string, string[]>();
  for (const [page, markdown] of Object.entries(GUIDE_PAGES)) {
    for (const route of parseCovers(markdown)) {
      const pages = covered.get(route) ?? [];
      pages.push(page);
      covered.set(route, pages);
    }
  }
  return covered;
}

describe('parseRoutes', () => {
  it('joins nested paths, and lists pages but not the layouts around them', () => {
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
        !isPending(route),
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
