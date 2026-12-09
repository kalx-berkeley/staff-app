import { useState } from 'react';
import { stationIdsAPI } from '../../api';
import type { StationIdArtist, StationIdRecording } from '../../types';
import { errorMessage } from '../../../common/utils';
import { formatPacific } from '../../../common/dateTime';
import { formatLength, musicBrainzUrl } from './format';

type IsArtistChoice = 'lookup' | 'yes' | 'no';

const toChoice = (value: boolean | null): IsArtistChoice =>
  value === null ? 'lookup' : value ? 'yes' : 'no';

function ResultBadge({ artist }: { artist: StationIdArtist }) {
  if (artist.is_artist === null) {
    return <span className="status-badge station-id-badge-pending">Waiting for lookup</span>;
  }
  return artist.is_artist ? (
    <span className="status-badge status-published">Artist</span>
  ) : (
    <span className="status-badge status-closed">Not an artist</span>
  );
}

function Recording({
  recording,
  onCorrect,
}: {
  recording: StationIdRecording;
  onCorrect: (recording: StationIdRecording) => void;
}) {
  return (
    <li className="station-id-recording">
      <span className={`status-badge ${recording.is_legal ? 'status-published' : ''}`}>
        {recording.is_legal ? 'Legal' : 'Non-Legal'}
      </span>
      <span>
        {recording.title} <span className="field-hint">({formatLength(recording.length_seconds)})</span>
      </span>
      {recording.artists.length > 1 && (
        <span className="field-hint">with {recording.artists.join(', ')}</span>
      )}
      <button type="button" className="btn-link" onClick={() => onCorrect(recording)}>
        {recording.correction_id ? 'Edit title correction' : 'Correct artists'}
      </button>
    </li>
  );
}

/**
 * One station ID artist: its result, recordings and lookup, with the artist
 * corrections (decision 5) and "Look up again".
 */
const ArtistCard = ({
  artist,
  onChange,
  onCorrectTitle,
}: {
  artist: StationIdArtist;
  onChange: (artist: StationIdArtist) => void;
  onCorrectTitle: (recording: StationIdRecording) => void;
}) => {
  const [isArtist, setIsArtist] = useState<IsArtistChoice>(toChoice(artist.override_is_artist));
  const [musicBrainzId, setMusicBrainzId] = useState(artist.override_musicbrainz_id ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const save = async () => {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await stationIdsAPI.setOverride(artist.id, {
        override_is_artist: isArtist === 'lookup' ? null : isArtist === 'yes',
        override_musicbrainz_id: musicBrainzId.trim() || null,
      });
      onChange(updated);
      setSaved(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const lookUpAgain = async () => {
    setBusy(true);
    setError(null);
    try {
      onChange(await stationIdsAPI.lookUpAgain(artist.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const best = artist.musicbrainz_id;
  return (
    <li className="station-id-artist">
      <details>
        <summary className="station-id-artist-summary">
          <strong>{artist.name}</strong>
          <ResultBadge artist={artist} />
          {artist.source === 'correction' && <span className="field-hint">corrected</span>}
          {artist.source === 'votes' && <span className="field-hint">settled by DJs’ votes</span>}
          {artist.possible_misspelling && (
            <span className="field-hint">possibly misspelled</span>
          )}
          <span className="field-hint">
            {artist.recordings.length} recording{artist.recordings.length === 1 ? '' : 's'}
          </span>
        </summary>

        <div className="station-id-artist-body">
          <ul className="station-id-recordings">
            {artist.recordings.map((recording) => (
              <Recording key={recording.id} recording={recording} onCorrect={onCorrectTitle} />
            ))}
          </ul>

          <dl className="station-id-facts">
            <dt>MusicBrainz artist</dt>
            <dd>
              {best ? (
                <a href={musicBrainzUrl(best)} target="_blank" rel="noreferrer">
                  {artist.candidates.find((c) => c.id === best)?.name ?? best}
                </a>
              ) : artist.lookup_status === 'pending' ? (
                'Not looked up yet'
              ) : (
                'None found'
              )}
              {artist.identity_confidence !== null && best && artist.source === 'lookup' && (
                <span className="field-hint">
                  {' '}
                  ({Math.round(artist.identity_confidence * 100)}% sure)
                </span>
              )}
            </dd>
            {artist.candidates.length > 1 && (
              <>
                <dt>Others with the name</dt>
                <dd>
                  <ul className="station-id-candidates">
                    {artist.candidates
                      .filter((c) => c.id !== best)
                      .map((c) => (
                        <li key={c.id}>
                          <a href={musicBrainzUrl(c.id)} target="_blank" rel="noreferrer">
                            {c.name}
                          </a>
                          {c.disambiguation && <span className="field-hint"> ({c.disambiguation})</span>}
                        </li>
                      ))}
                  </ul>
                </dd>
              </>
            )}
            {artist.possible_misspelling && (
              <>
                <dt>Possible misspelling of</dt>
                <dd>
                  <a
                    href={musicBrainzUrl(artist.possible_misspelling.id)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {artist.possible_misspelling.name}
                  </a>{' '}
                  <span className="field-hint">
                    If the title is misspelled, fix it in DAD.
                  </span>
                </dd>
              </>
            )}
            {artist.aliases.some((a) => a.active) && (
              <>
                <dt>Members a spin can also match</dt>
                <dd>
                  {artist.aliases
                    .filter((a) => a.active)
                    .map((a) => a.name)
                    .join(', ')}
                </dd>
              </>
            )}
            {artist.votes.same + artist.votes.different + artist.votes.not_artist > 0 && (
              <>
                <dt>DJs’ votes</dt>
                <dd>
                  {artist.votes.same} same band, {artist.votes.different} different band,{' '}
                  {artist.votes.not_artist} not an artist
                  <span className="field-hint"> (voters; everyone in the studio with no DJ on air counts once)</span>
                </dd>
              </>
            )}
            {artist.looked_up_at && (
              <>
                <dt>Looked up</dt>
                <dd>
                  {formatPacific(artist.looked_up_at)}
                  {artist.reasons && <span className="field-hint"> ({artist.reasons})</span>}
                </dd>
              </>
            )}
          </dl>

          <div className="station-id-correction">
            <h4>Correct this artist</h4>
            <label>
              Is it from an artist?
              <select value={isArtist} onChange={(e) => setIsArtist(e.target.value as IsArtistChoice)}>
                <option value="lookup">As the lookup says</option>
                <option value="yes">Yes, an artist</option>
                <option value="no">No, a produced ID</option>
              </select>
            </label>
            <label>
              MusicBrainz artist ID
              <input
                type="text"
                value={musicBrainzId}
                onChange={(e) => setMusicBrainzId(e.target.value)}
                placeholder="As the lookup says"
                spellCheck={false}
              />
            </label>
            <p className="field-hint">
              The ID is the last part of the artist’s MusicBrainz page address. To fix the name itself,
              correct the recording’s artists instead.
            </p>
            <div className="station-id-actions">
              <button type="button" className="btn-primary btn-small" onClick={save} disabled={busy}>
                Save correction
              </button>
              <button type="button" className="btn-secondary btn-small" onClick={lookUpAgain} disabled={busy}>
                Look up again
              </button>
              {saved && <span role="status">Saved</span>}
              {artist.lookup_status === 'pending' && (
                <span className="field-hint">Waiting for tonight’s lookup, during KALX Overnights.</span>
              )}
            </div>
            {error && <p className="error-message">{error}</p>}
          </div>
        </div>
      </details>
    </li>
  );
};

export default ArtistCard;
