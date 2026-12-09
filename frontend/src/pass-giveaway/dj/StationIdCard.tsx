import { useState } from 'react';
import { onAirAPI } from '../api';
import type { StationIdMatch, StationIdVoteKind } from '../types';
import { formatRecordingLength } from '../utils';

/**
 * A station ID notification (station ID spec, decisions 12, 13 and 23): the
 * artist the DJ just played, every station ID recording from them, legal
 * first, and when the band isn't certain, a vote on whether it's the same
 * one. Every card can say the station ID isn't from an artist at all.
 */
const StationIdCard = ({
  match,
  onDismiss,
}: {
  match: StationIdMatch;
  onDismiss: (match: StationIdMatch) => void;
}) => {
  const [vote, setVote] = useState<StationIdVoteKind | null>(match.vote);
  const [error, setError] = useState(false);

  const cast = (kind: StationIdVoteKind) => {
    setError(false);
    setVote(kind);
    onAirAPI
      .voteOnStationIdMatch(match.spin_id, match.artist_id, kind)
      .then(() => {
        // A produced ID won't notify again, so there's nothing left to show.
        if (kind === 'not_artist') onDismiss(match);
      })
      .catch(() => {
        setVote(match.vote);
        setError(true);
      });
  };

  const [first] = match.recordings;
  const what =
    match.recordings.length === 1
      ? `a ${first.is_legal ? 'Legal' : 'Non-Legal'} ID`
      : `${match.recordings.length} station IDs`;
  return (
    <div className="spin-match-toast station-id-toast">
      <button className="spin-match-toast-close" onClick={() => onDismiss(match)} aria-label="Dismiss">
        ×
      </button>
      <div className="spin-match-toast-body">
        <p className="spin-match-toast-headline">
          You just played {match.spin_song ? <em>{match.spin_song}</em> : 'a song'} by{' '}
          {match.member_name ? (
            <>
              <strong>{match.member_name}</strong> of <strong>{match.artist_name}</strong>
            </>
          ) : (
            <strong>{match.spin_artist}</strong>
          )}
          .
        </p>
        <p className="spin-match-toast-detail">
          We have {what} from {match.artist_name}:
        </p>
        <ul className="station-id-toast-recordings">
          {match.recordings.map((r, i) => (
            <li key={`${r.title}-${i}`}>
              <span className={`station-id-toast-badge${r.is_legal ? ' is-legal' : ''}`}>
                {r.is_legal ? 'Legal' : 'Non-Legal'}
              </span>{' '}
              {r.title} <span className="station-id-toast-length">{formatRecordingLength(r.length_seconds)}</span>
            </li>
          ))}
        </ul>
        {match.ambiguous && (
          <div className="station-id-toast-question">
            <p>
              This may be a different <strong>{match.member_name ?? match.artist_name}</strong>
              {match.candidate_disambiguation && ` than the station ID's (${match.candidate_disambiguation})`}
              . Is it the same band?
            </p>
            <div className="station-id-toast-votes">
              <button
                type="button"
                className={`btn-small ${vote === 'same' ? 'btn-primary' : 'btn-secondary'}`}
                aria-pressed={vote === 'same'}
                onClick={() => cast('same')}
              >
                Same band
              </button>
              <button
                type="button"
                className={`btn-small ${vote === 'different' ? 'btn-primary' : 'btn-secondary'}`}
                aria-pressed={vote === 'different'}
                onClick={() => cast('different')}
              >
                Different band
              </button>
            </div>
            {(vote === 'same' || vote === 'different') && <p className="station-id-toast-thanks">Thanks!</p>}
          </div>
        )}
        <button type="button" className="btn-link station-id-toast-produced" onClick={() => cast('not_artist')}>
          This is a produced ID, not an artist
        </button>
        {error && <p className="error-message">Couldn’t save that. Try again.</p>}
      </div>
    </div>
  );
};

export default StationIdCard;
