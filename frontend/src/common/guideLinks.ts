/**
 * The KALX Staff Guide page (guide/, served at /guide/) for each page of the
 * site, which its Help link opens. Each is the guide page about what people
 * mostly do on that page; the guide page links on to the related tasks.
 *
 * `src/guideLinks.test.ts` fails when a route has no entry here, an entry's
 * route doesn't exist, or its guide page doesn't exist or has another title.
 * Routes are full paths, with the sub-site prefix, as React Router writes them.
 */
import { matchPath } from 'react-router-dom';

export interface GuideLink {
  /** The guide page's path under /guide/, e.g. "basics/get-around". */
  page: string;
  /** Its title, as its front matter has it. */
  title: string;
}

const link = (page: string, title: string): GuideLink => ({ page, title });

const FIND_SHOWS = link('pass-giveaway/promotions/find-shows', 'Find shows');
const CREATE_SHOW = link('pass-giveaway/promotions/create-show', 'Create a show');
const FIND_VENUE = link('pass-giveaway/promotions/find-venue', "Find a venue's promotions reps");
const ADD_PROMOTER = link('pass-giveaway/promotions/add-promoter', 'Add a promoter');
const PREFERENCES = link('basics/preferences', 'Set your email and genre preferences');
const MANAGE_SHOW = link(
  'pass-giveaway/staff/manage-show',
  "Manage your show's DJs and Spinitron link",
);
const GIVE_AWAY = link('pass-giveaway/dj/give-away', 'Give away a pass pair on air');

export const GUIDE_LINKS: Record<string, GuideLink> = {
  '/': link('basics/get-around', 'Get around the staff site'),
  '/pass-giveaway/unauthorized': link(
    'basics/wrong-account',
    'Signed in with the wrong Google account',
  ),

  '/pass-giveaway/promotions/shows': FIND_SHOWS,
  '/pass-giveaway/promotions/shows/new': CREATE_SHOW,
  '/pass-giveaway/promotions/shows/:id': link(
    'pass-giveaway/promotions/close-show',
    'Close a show and send the guest list',
  ),
  '/pass-giveaway/promotions/shows/:id/edit': CREATE_SHOW,
  '/pass-giveaway/promotions/venues': FIND_VENUE,
  '/pass-giveaway/promotions/venues/new': link('pass-giveaway/promotions/add-venue', 'Add a venue'),
  '/pass-giveaway/promotions/venues/:id/edit': link(
    'pass-giveaway/promotions/venue-defaults',
    "Set a venue's New Show Defaults",
  ),
  '/pass-giveaway/promotions/promoters': ADD_PROMOTER,
  '/pass-giveaway/promotions/promoters/new': ADD_PROMOTER,
  '/pass-giveaway/promotions/promoters/:id/edit': ADD_PROMOTER,
  '/pass-giveaway/promotions/profile': PREFERENCES,
  '/pass-giveaway/promotions/admin': link(
    'pass-giveaway/promotions/recredit',
    'Re-credit a giveaway to the right DJ',
  ),
  '/pass-giveaway/promotions/admin/station-ids': link(
    'pass-giveaway/promotions/station-ids',
    'Keep the station ID list up to date',
  ),

  '/pass-giveaway/staff/shows': link('pass-giveaway/staff/find-shows', 'Find shows with staff passes'),
  '/pass-giveaway/staff/shows/:id': link(
    'pass-giveaway/staff/claim-pass',
    'Claim a staff pass and bring a +1',
  ),
  '/pass-giveaway/staff/my-passes': link(
    'pass-giveaway/staff/my-passes',
    'See your passes and add them to your calendar',
  ),
  '/pass-giveaway/staff/specialty-shows': MANAGE_SHOW,
  '/pass-giveaway/staff/specialty-shows/:id': MANAGE_SHOW,
  '/pass-giveaway/staff/talk-shows': MANAGE_SHOW,
  '/pass-giveaway/staff/talk-shows/:id': MANAGE_SHOW,
  '/pass-giveaway/staff/venues': FIND_VENUE,
  '/pass-giveaway/staff/profile': PREFERENCES,

  '/pass-giveaway/dj/shows': GIVE_AWAY,
  '/pass-giveaway/dj/shows/:id': GIVE_AWAY,
  '/pass-giveaway/dj/shows/:id/giveaway': GIVE_AWAY,
  '/pass-giveaway/dj/my-passes': link(
    'pass-giveaway/dj/my-passes',
    'See the passes reserved for you',
  ),
  '/pass-giveaway/dj/abusive-callers': link(
    'pass-giveaway/dj/abusive-callers',
    'Warn the studio about an abusive caller',
  ),
  '/pass-giveaway/dj/winner-search': link(
    'pass-giveaway/station-office/winner-search',
    'Look up a winner by phone number',
  ),

  '/admin': link('admin/jobs', 'See scheduled jobs and run one now'),

  '/analytics': link('analytics/basics', 'Read KALX Staff Analytics'),
  '/analytics/venues': link('analytics/venues', "How each venue's giveaways are going"),
  '/analytics/venues/:venueId': link('analytics/venues', "How each venue's giveaways are going"),
  '/analytics/djs': link('analytics/djs', 'How DJs give passes away'),
  '/analytics/djs/:djKey': link('analytics/djs', 'How DJs give passes away'),
  '/analytics/winners': link('analytics/winners', 'On-air winners and repeat winners'),
  '/analytics/winners/:winId': link('analytics/winners', 'On-air winners and repeat winners'),
  '/analytics/reps': link('analytics/reps', "Promotions reps' workload"),
  '/analytics/short-links': link('analytics/usage', 'Short link clicks and site usage'),
  '/analytics/calls': link('analytics/calls', 'Calls to the studio and abusive callers'),
  '/analytics/usage': link('analytics/usage', 'Short link clicks and site usage'),
};

/** The guide's home page, for pages with no guide page of their own yet. */
export const GUIDE_HOME = '/guide/';

/**
 * Where a page's Help link goes: its guide page, or the guide's home page.
 *
 * @param pathname - The page's full path (window.location.pathname)
 */
export function guideLinkFor(pathname: string): { href: string; title: string | null } {
  const path = pathname.length > 1 ? pathname.replace(/\/$/, '') : pathname;
  for (const [route, guide] of Object.entries(GUIDE_LINKS)) {
    if (matchPath({ path: route, end: true }, path)) {
      return { href: `${GUIDE_HOME}${guide.page}/`, title: guide.title };
    }
  }
  return { href: GUIDE_HOME, title: null };
}
