import { useAuth } from '../common/contexts/authHooks';
import { usePageTitle } from '../common/hooks/usePageTitle';
import { HOME_TITLE, SUBSITES } from '../subsites';
import UnauthorizedPage from '../common/components/UnauthorizedPage';
import { signInUrl } from '../common/signIn';

// The staff site's home page at /: a card for each sub-site the signed-in user
// can use. Links are plain anchors because each sub-site has its own router.
export default function HomePage() {
  usePageTitle(null, HOME_TITLE);
  const { user } = useAuth();

  if (user?.role === 'unauthorized') {
    return <UnauthorizedPage />;
  }

  const subsites = SUBSITES.filter((subsite) => subsite.isAvailable(user));
  // Apache shows the home page to station office guests without a login, so
  // the staff among them need a way to sign in for the rest of the site. DJ
  // studio computers can't sign in at all, and never reach this page.
  const offerSignIn =
    !user?.email &&
    !!user?.is_station_office_network &&
    !user?.is_dj_network &&
    !user?.is_impersonating_station_office_network;

  return (
    <div className="home-page">
      <h1>{HOME_TITLE}</h1>
      <p className="home-subtitle">Internal tools for KALX staff and volunteers.</p>
      {offerSignIn && (
        <p className="home-sign-in">
          Staff? <a href={signInUrl('/')}>Sign in</a> to use the rest of the site.
        </p>
      )}

      {subsites.length === 0 ? (
        <p className="home-empty">There are no staff tools available to your account.</p>
      ) : (
        <div className="home-cards">
          {subsites.map((subsite) => (
            <a key={subsite.basePath} className="home-card" href={`${subsite.basePath}/`}>
              <h2>{subsite.name}</h2>
              <p>{subsite.description}</p>
            </a>
          ))}
          {/* Served by Apache from guide/, not part of this app, so not in SUBSITES */}
          <a className="home-card" href="/guide/">
            <h2>KALX Staff Guide</h2>
            <p>How to use the staff site, task by task, with a short recording of each.</p>
          </a>
        </div>
      )}

      <footer className="home-footer">KALX 90.7 FM — UC Berkeley</footer>
    </div>
  );
}
