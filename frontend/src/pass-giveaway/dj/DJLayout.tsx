import { useState, useEffect } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { AppNav, BuildInfo, ViewBadge } from '../components';
import SpinMatchNotifier from './SpinMatchNotifier';
import OnAirBanner from './OnAirBanner';
import OnAirProvider from './OnAirProvider';
import CallerIdProvider from './callerId/CallerIdProvider';
import StaffCallerToasts from './callerId/StaffCallerToasts';
import ProhibitedCallerAlerts from './callerId/ProhibitedCallerAlerts';
import { clearGiveawayOutcome } from './giveawayOutcome';
import { useAuth } from '../../common/contexts/authHooks';

const DJLayout = () => {
  const [navOpen, setNavOpen] = useState(false);
  const { pathname } = useLocation();
  const { user } = useAuth();
  // Who's on air and spin matches are only for the DJ studio and promotions
  // (check_dj_access). Station office visitors are here for Winner Search
  // alone, and asking for them got a 401, which sent the page back to the
  // start of the sub-site.
  const usesDjEndpoints = !(
    user?.is_station_office_network &&
    !user.is_dj_network &&
    user.role !== 'promotions'
  );
  // Caller ID comes from the studio agent on the DJ studio Mac itself, so
  // only a page really in the studio connects. On staging, a site admin
  // impersonating the studio network connects too, to try caller ID with the
  // agent's simulated lines on their own computer
  // (docs/pass-giveaway/studio-agent.md, "Trying it on staging"). Nothing
  // connects until CALLER_ID_ENABLED is on, once the agent is installed.
  const inDjStudio =
    !!user?.caller_id_enabled &&
    !!user.is_dj_network &&
    (!user.is_impersonating_dj_network || !!user.is_staging);

  // The giveaway page's outcome is only for the show page it returns to. If
  // the DJ goes anywhere else, a later visit to that show mustn't see it.
  useEffect(() => {
    if (!/^\/dj\/shows\/[^/]+(\/giveaway)?\/?$/.test(pathname)) clearGiveawayOutcome();
  }, [pathname]);

  useEffect(() => {
    if (!navOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setNavOpen(false);
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [navOpen]);

  useEffect(() => {
    document.body.style.overflow = navOpen ? 'hidden' : '';
    return () => { document.body.style.overflow = ''; };
  }, [navOpen]);

  return (
    <OnAirProvider enabled={usesDjEndpoints}>
    <CallerIdProvider enabled={inDjStudio}>
    <div className="dj-layout">
      <div className="mobile-topbar">
        <button
          className="hamburger-btn"
          onClick={() => setNavOpen(true)}
          aria-label="Open navigation"
        >
          <span className="hamburger-icon" />
        </button>
        <span className="mobile-title">Radio Pass Giveaway</span>
        <ViewBadge />
      </div>

      {navOpen && (
        <div className="nav-overlay" onClick={() => setNavOpen(false)} />
      )}

      <nav className={`dj-nav${navOpen ? ' nav-is-open' : ''}`}>
        <div className="nav-header">
          <h1>Radio Pass Giveaway</h1>
          <AppNav showGoogleLogout />
        </div>
        <div className="nav-section-label nav-section-label-dj">DJ</div>
        <ul className="nav-links nav-sub-links" onClick={() => setNavOpen(false)}>
          <li>
            <NavLink to="/dj/shows">Shows</NavLink>
          </li>
          <li>
            <NavLink to="/dj/my-passes">My Passes</NavLink>
          </li>
          <li>
            <NavLink to="/dj/winner-search">Winner Search</NavLink>
          </li>
          <li>
            <NavLink to="/dj/abusive-callers">Abusive Callers</NavLink>
          </li>
        </ul>

        <div className="nav-build-info">
          <BuildInfo />
        </div>
      </nav>
      <main className="dj-content">
        <ProhibitedCallerAlerts />
        {usesDjEndpoints && <OnAirBanner />}
        <Outlet />
      </main>
      {usesDjEndpoints && <SpinMatchNotifier />}
      <StaffCallerToasts />
    </div>
    </CallerIdProvider>
    </OnAirProvider>
  );
};

export default DJLayout;
