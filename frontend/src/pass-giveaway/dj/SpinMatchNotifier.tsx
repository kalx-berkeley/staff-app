import { Link } from 'react-router-dom';
import { onAirAPI } from '../api';
import type { SpinMatch, StationIdMatch } from '../types';
import { formatCalendarDate } from '../../common/dateTime';
import { usePolledMatches } from './usePolledMatches';
import StationIdCard from './StationIdCard';

// How often to ask the backend for new matches. The backend itself throttles
// its own Spinitron calls independently (see spin_match_service.py), so this
// only controls how quickly a DJ finds out about a match already sitting in
// the backend's cache.
const POLL_INTERVAL_MS = 30000;

const formatShowDate = (dateStr: string) =>
  formatCalendarDate(dateStr, { weekday: 'short', month: 'short', day: 'numeric' });

/** Identifies one pass card: a spin can match more than one show. */
const matchKey = (match: SpinMatch) => `${match.spin_id}:${match.show.id}`;
/** Identifies one station ID card: a spin can match more than one artist. */
const stationIdKey = (match: StationIdMatch) => `${match.spin_id}:${match.artist_id}`;

/**
 * Polls for spins matching a show with passes to give away, and for artists
 * we have station IDs from, and pops up a dismissible card for each. Mounted
 * once in DJLayout so it's active across every DJ page. Both endpoints
 * return every current, not-yet-dismissed match on every poll, so a
 * dismissal in one tab clears the card from every tab (see usePolledMatches).
 */
const SpinMatchNotifier = () => {
  const [matches, removeMatch] = usePolledMatches(onAirAPI.getSpinMatches, matchKey, POLL_INTERVAL_MS);
  const [stationIds, removeStationId] = usePolledMatches(
    onAirAPI.getStationIdMatches,
    stationIdKey,
    POLL_INTERVAL_MS,
  );

  if (matches.length === 0 && stationIds.length === 0) return null;

  const dismiss = (match: SpinMatch, action: 'dismissed' | 'clicked') => {
    removeMatch(match);
    onAirAPI.dismissSpinMatch(match.spin_id, match.show.id, action).catch(() => {});
  };

  const dismissStationId = (match: StationIdMatch) => {
    removeStationId(match);
    onAirAPI.dismissStationIdMatch(match.spin_id, match.artist_id).catch(() => {});
  };

  return (
    <div className="spin-match-toast-container" role="status" aria-live="polite">
      {matches.map((match) => (
        <div className="spin-match-toast" key={matchKey(match)}>
          <button
            className="spin-match-toast-close"
            onClick={() => dismiss(match, 'dismissed')}
            aria-label="Dismiss"
          >
            ×
          </button>
          {match.image && (
            <img className="spin-match-toast-image" src={match.image} alt="" />
          )}
          <div className="spin-match-toast-body">
            <p className="spin-match-toast-headline">You just played {match.artist}!</p>
            <p className="spin-match-toast-detail">
              We have passes to give away for <strong>{match.show.event_name}</strong> at{' '}
              {match.show.venue_name} on {formatShowDate(match.show.show_date)}.
            </p>
            <Link
              className="spin-match-toast-link"
              to={`/dj/shows/${match.show.id}`}
              onClick={() => dismiss(match, 'clicked')}
            >
              Go to show →
            </Link>
          </div>
        </div>
      ))}
      {stationIds.map((match) => (
        <StationIdCard key={stationIdKey(match)} match={match} onDismiss={dismissStationId} />
      ))}
    </div>
  );
};

export default SpinMatchNotifier;
