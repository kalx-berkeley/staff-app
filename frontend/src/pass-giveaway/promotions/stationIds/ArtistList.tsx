import { useCallback, useEffect, useState } from 'react';
import SectionLink from '../../../common/components/SectionLink';
import { stationIdsAPI } from '../../api';
import type { StationIdArtist, StationIdArtistList, StationIdFilter, StationIdRecording } from '../../types';
import { errorMessage } from '../../../common/utils';
import ArtistCard from './ArtistCard';

const PAGE = 50;

const FILTERS: { value: StationIdFilter; label: string }[] = [
  { value: 'all', label: 'All artists' },
  { value: 'misspellings', label: 'Possible misspellings' },
  { value: 'pending', label: 'Waiting for lookup' },
  { value: 'not_artist', label: 'Not an artist' },
  { value: 'corrected', label: 'Corrected' },
];

/** The station ID artists, searched and filtered, a page at a time. */
const ArtistList = ({
  reloadKey,
  onCorrectTitle,
  onCounts,
}: {
  reloadKey: number;
  onCorrectTitle: (recording: StationIdRecording) => void;
  onCounts: (counts: { waiting: number; recordings: number }) => void;
}) => {
  const [q, setQ] = useState('');
  const [filter, setFilter] = useState<StationIdFilter>('all');
  const [list, setList] = useState<StationIdArtistList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const load = useCallback(
    (offset: number) =>
      stationIdsAPI.list({ q, filter, offset, limit: PAGE }).then((page) => {
        onCounts({ waiting: page.waiting, recordings: page.recordings });
        return page;
      }),
    [q, filter, onCounts],
  );

  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      load(0)
        .then((page) => current && (setList(page), setError(null)))
        .catch((err) => current && setError(errorMessage(err)));
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [load, reloadKey]);

  const more = async () => {
    if (!list) return;
    setLoadingMore(true);
    try {
      const page = await load(list.artists.length);
      setList({ ...page, artists: [...list.artists, ...page.artists] });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoadingMore(false);
    }
  };

  const changed = (artist: StationIdArtist) =>
    setList((prev) =>
      prev && { ...prev, artists: prev.artists.map((a) => (a.id === artist.id ? artist : a)) },
    );

  return (
    <section className="admin-section" id="artists">
      <h3 className="section-heading">
        Artists
        <SectionLink anchor="artists" title="Artists" />
      </h3>
      <div className="station-id-search">
        <label>
          Search
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Name, title or band member"
          />
        </label>
        <label>
          Show
          <select value={filter} onChange={(e) => setFilter(e.target.value as StationIdFilter)}>
            {FILTERS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && <p className="error-message">{error}</p>}
      {list && (
        <>
          <p className="field-hint">
            {list.total === 0
              ? 'No artists match.'
              : `${list.total} artist${list.total === 1 ? '' : 's'}`}
          </p>
          <ul className="station-id-artists">
            {list.artists.map((artist) => (
              <ArtistCard
                key={artist.id}
                artist={artist}
                onChange={changed}
                onCorrectTitle={onCorrectTitle}
              />
            ))}
          </ul>
          {list.artists.length < list.total && (
            <button type="button" className="btn-secondary btn-small" onClick={more} disabled={loadingMore}>
              Show more
            </button>
          )}
        </>
      )}
    </section>
  );
};

export default ArtistList;
