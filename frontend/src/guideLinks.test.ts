/**
 * Every page's Help link opens the KALX Staff Guide page meant for it
 * (common/guideLinks.ts). This fails when
 *
 * - a route has no guide link (add one to GUIDE_LINKS),
 * - a guide link is for a route that no longer exists, or
 * - a guide link's page doesn't exist, or its title has changed.
 */
import { describe, expect, it } from 'vitest';
import { GUIDE_HOME, GUIDE_LINKS, guideLinkFor } from './common/guideLinks';
import { GUIDE_PAGES, appRoutes, isPending, parseTitle } from './test/guideSources';

describe('guideLinkFor', () => {
  it('finds the guide page for a page, by its full path', () => {
    expect(guideLinkFor('/pass-giveaway/staff/shows/12')).toEqual({
      href: '/guide/pass-giveaway/staff/claim-pass/',
      title: 'Claim a staff pass and bring a +1',
    });
    expect(guideLinkFor('/analytics/')).toEqual({
      href: '/guide/analytics/basics/',
      title: 'Read KALX Staff Analytics',
    });
  });

  it("goes to the guide's home page when a page has no guide page yet", () => {
    expect(guideLinkFor('/directory/42')).toEqual({ href: GUIDE_HOME, title: null });
  });
});

describe('Help links', () => {
  const routes = appRoutes();

  it('has a guide link for every page', () => {
    const missing = routes.filter((route) => !(route in GUIDE_LINKS) && !isPending(route));
    expect(missing, 'Add these to GUIDE_LINKS in common/guideLinks.ts').toEqual([]);
  });

  it('only has guide links for pages that exist', () => {
    const stale = Object.keys(GUIDE_LINKS).filter((route) => !routes.includes(route));
    expect(stale, 'These routes no longer exist').toEqual([]);
  });

  it("links to guide pages that exist, by their current titles", () => {
    const wrong = Object.entries(GUIDE_LINKS)
      .filter(([, link]) => parseTitle(GUIDE_PAGES[link.page] ?? '') !== link.title)
      .map(([route, link]) => {
        const markdown = GUIDE_PAGES[link.page];
        return markdown
          ? `${route}: "${link.page}" is now titled "${parseTitle(markdown)}"`
          : `${route}: there's no guide page "${link.page}"`;
      });
    expect(wrong).toEqual([]);
  });
});
