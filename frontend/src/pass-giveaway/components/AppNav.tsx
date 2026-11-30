import { useState } from 'react';
import { Link } from 'react-router-dom';
import { impersonationAPI } from '../../common/api';
import { useAuth } from '../../common/contexts/authHooks';
import { isImpersonating, isStagingSublistDjStaff, showsPassGiveawayAdminLink } from '../utils';
import { HOME_TITLE, SUBSITES, subsiteForPath } from '../../subsites';
import { signInUrl } from '../../common/signIn';
import FeedbackModal from './FeedbackModal';
import { useCurrentView, VIEW_LABELS } from './currentView';
import type { AppView } from './currentView';

const ROLE_LABELS: Record<string, string> = {
  promotions: 'Promotions Staff',
  staff: 'Staff Member',
  dj: 'DJ',
};

const LockIcon = () => (
  <svg
    width="10"
    height="12"
    viewBox="0 0 10 12"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
    className="nav-lock-icon"
  >
    <rect x="1" y="5" width="8" height="7" rx="1" stroke="currentColor" strokeWidth="1.5" />
    <path d="M2.5 5V3.5a2.5 2.5 0 015 0V5" stroke="currentColor" strokeWidth="1.5" />
  </svg>
);

interface ViewLinkProps {
  view: AppView;
  to: string;
  isCurrent: boolean;
}

// One row of the view switcher. The view the user is currently operating in is
// marked by a leading arrow, a thicker left bar, bold text and a brighter
// background, so the cue rests on shape and weight rather than colour alone.
// There's deliberately no text tag: one reading "Current" next to "DJ" was
// read as "the current DJ". The arrow is hidden from assistive tech, which
// gets the same information from aria-current.
const ViewLink = ({ view, to, isCurrent }: ViewLinkProps) => (
  <Link
    to={to}
    className={`app-nav-view-link app-nav-view-${view}${isCurrent ? ' app-nav-view-current' : ''}`}
    aria-current={isCurrent ? 'page' : undefined}
  >
    {isCurrent && (
      <span className="app-nav-view-current-marker" aria-hidden="true">▸</span>
    )}
    <span>{VIEW_LABELS[view]}</span>
  </Link>
);

interface LockedViewProps {
  label: string;
  tooltip: string;
}

const LockedView = ({ label, tooltip }: LockedViewProps) => (
  <span className="tooltip-wrapper app-nav-view-locked">
    <span className="app-nav-view-locked-inner">
      {label}
      <LockIcon />
    </span>
    <span className="tooltip-box" role="tooltip">
      {tooltip}
    </span>
  </span>
);

interface AppNavProps {
  showGoogleLogout?: boolean;
}

const AppNav = ({ showGoogleLogout = false }: AppNavProps) => {
  const { user, refetchUser } = useAuth();
  const currentView = useCurrentView();
  const [showFeedback, setShowFeedback] = useState(false);

  const handleEndImpersonation = async () => {
    await impersonationAPI.end();
    await refetchUser();
  };

  const handleGoogleLogout = () => {
    const newWindow = window.open(
      'https://mail.google.com/mail/?logout&hl=fr',
      'Disconnect from Google',
      'width=100,height=50,menubar=no,status=no,location=no,toolbar=no,scrollbars=no,top=200,left=200'
    );
    setTimeout(() => {
      if (newWindow) newWindow.close();
      window.location.href = 'auth/google';
    }, 3000);
  };

  // Admins who aren't promotions staff get only the Promotions → Admin page
  const canAccessPromotions = user?.role === 'promotions' || showsPassGiveawayAdminLink(user);
  const promotionsHome = user?.role === 'promotions' ? '/promotions/shows' : '/promotions/admin';
  const canAccessStaff = user?.role === 'staff' || user?.role === 'promotions';
  const canAccessDJ =
    user?.role === 'dj' ||
    user?.role === 'promotions' ||
    user?.is_dj_network === true ||
    isStagingSublistDjStaff(user);

  const email = user?.email ?? 'DJ Guest';
  const displayName = user?.profile?.name || email;
  const roleLabel = (user?.role && ROLE_LABELS[user.role]) ?? 'Guest';

  // Links to the home page and the other sub-sites. Hidden from guests and from
  // anyone really on the DJ studio network, whom Apache keeps on the DJ view.
  const onDjNetwork = user?.is_dj_network && !user?.is_impersonating_dj_network;
  const showSubsiteLinks = !!user?.email && !onDjNetwork;
  const currentSubsite = subsiteForPath(window.location.pathname);

  // Apache doesn't ask for a login on these pages from the station office
  // network, so a guest there may be staff whose session ran out. Offer them a
  // way in. DJ studio computers can't sign in at all.
  const offerSignIn =
    !user?.email &&
    !!user?.is_station_office_network &&
    !user?.is_dj_network &&
    !isImpersonating(user);
  const otherSubsites = SUBSITES.filter(
    (subsite) => subsite !== currentSubsite && subsite.isAvailable(user),
  );

  return (
    <div className="app-nav">
      {showSubsiteLinks && (
        <div className="app-nav-subsites">
          <a href="/">{HOME_TITLE}</a>
          {otherSubsites.map((subsite) => (
            <a key={subsite.basePath} href={`${subsite.basePath}/`}>{subsite.name}</a>
          ))}
        </div>
      )}
      <div className="app-nav-user">
        {isImpersonating(user) ? (
          <div className="impersonation-block">
            <div className="impersonation-block-header">
              <span className="impersonation-tag">Impersonating</span>
              <button
                className="btn-end-impersonation"
                onClick={handleEndImpersonation}
                title={`End impersonation of ${user?.impersonating_email ?? 'DJ Network'}`}
              >
                End
              </button>
            </div>
            <div className="impersonation-real" title={user?.real_email ?? undefined}>
              {user?.real_name || user?.real_email}
            </div>
            {user?.impersonating_email && (
              <div className="impersonation-target" title={user.impersonating_email}>
                {user.impersonating_email}
              </div>
            )}
            {user?.is_impersonating_dj_network && (
              <div className="impersonation-target">
                {user?.impersonating_email ? '+DJ Network' : 'DJ Network'}
              </div>
            )}
            {user?.is_impersonating_station_office_network && (
              <div className="impersonation-target">
                Station Office Network
              </div>
            )}
          </div>
        ) : (
          <span className="user-email" title={email}>{displayName}</span>
        )}
        {offerSignIn && (
          <a
            className="sign-in-link"
            href={signInUrl(window.location.pathname + window.location.search)}
          >
            Staff? Sign in
          </a>
        )}
        {showGoogleLogout && user?.is_dj_network && user?.email && (
          <button
            className="google-logout-link"
            onClick={handleGoogleLogout}
            title="Sign out of Google"
          >
            Sign out of Google
          </button>
        )}
        <span className="role-badge" title="Your account role">{roleLabel}</span>
      </div>
      <div className="app-nav-views-heading" id="app-nav-views-heading">Switch view</div>
      <ul className="app-nav-views" aria-labelledby="app-nav-views-heading">
        <li>
          {canAccessPromotions ? (
            <ViewLink view="promotions" to={promotionsHome} isCurrent={currentView === 'promotions'} />
          ) : (
            <LockedView label="Promotions" tooltip="Only accessible to users with the Promotions Staff role, and to admins." />
          )}
        </li>
        <li>
          {canAccessStaff ? (
            <ViewLink view="staff" to="/staff/shows" isCurrent={currentView === 'staff'} />
          ) : (
            <LockedView label="Staff" tooltip="Only accessible to users with the Staff or Promotions Staff role." />
          )}
        </li>
        <li>
          {canAccessDJ ? (
            <ViewLink view="dj" to="/dj/shows" isCurrent={currentView === 'dj'} />
          ) : (
            <LockedView label="DJ" tooltip="Only accessible to users with the DJ role or when connected from the KALX studio network." />
          )}
        </li>
      </ul>
      <div className="app-nav-feedback">
        {/* The KALX Staff Guide, which DJ studio and station office guests can read too */}
        <a className="feedback-link" href="/guide/">
          Help
        </a>
        {/* Feedback needs a signed-in user, which DJ studio and station office guests aren't */}
        {user?.email && (
          <button
            className="feedback-link"
            onClick={() => setShowFeedback(true)}
          >
            Send Feedback / Report a Bug
          </button>
        )}
      </div>
      {showFeedback && (
        <FeedbackModal onClose={() => setShowFeedback(false)} />
      )}
    </div>
  );
};

export default AppNav;
