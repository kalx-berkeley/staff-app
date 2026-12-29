import { useEffect, useRef, useState } from 'react';
import SectionLink from '../../../common/components/SectionLink';
import { stationIdsAPI } from '../../api';
import type { StationIdRecording, StationIdTitleCorrection } from '../../types';
import { errorMessage } from '../../../common/utils';
import { namesFromLines } from './format';

/** A title correction being added or edited. */
export interface TitleCorrectionDraft {
  id?: number;
  title: string;
  artistNames: string[];
}

/** Find a recording to correct, by its title. */
function RecordingPicker({ onPick }: { onPick: (recording: StationIdRecording) => void }) {
  const [q, setQ] = useState('');
  const [found, setFound] = useState<StationIdRecording[]>([]);

  useEffect(() => {
    if (!q.trim()) {
      setFound([]);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      stationIdsAPI
        .searchRecordings(q)
        .then((recordings) => current && setFound(recordings))
        .catch(() => current && setFound([]));
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [q]);

  return (
    <div className="station-id-picker">
      <label>
        Find a recording
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Part of its title" />
      </label>
      {found.length > 0 && (
        <ul className="station-id-picker-results">
          {found.map((recording) => (
            <li key={recording.id}>
              <button type="button" className="btn-link" onClick={() => onPick(recording)}>
                {recording.title}
              </button>
              <span className="field-hint">
                {' '}
                {recording.artists.length ? recording.artists.join(', ') : 'no artist'}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Editor({
  draft,
  onSaved,
  onCancel,
}: {
  draft: TitleCorrectionDraft;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(draft.title);
  const [names, setNames] = useState(draft.artistNames.join('\n'));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLFormElement>(null);

  useEffect(() => {
    ref.current?.scrollIntoView?.({ block: 'center' });
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await stationIdsAPI.saveTitleCorrection({ title, artist_names: namesFromLines(names) }, draft.id);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <form className="station-id-editor" onSubmit={save} ref={ref}>
      <h4>{draft.id ? 'Edit title correction' : 'New title correction'}</h4>
      {!draft.id && !title && (
        <RecordingPicker
          onPick={(recording) => {
            setTitle(recording.title);
            setNames(recording.artists.join('\n'));
          }}
        />
      )}
      <label>
        Title, exactly as in DAD
        <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} required />
      </label>
      <label>
        Artists in this recording, one per line
        <textarea value={names} onChange={(e) => setNames(e.target.value)} rows={4} />
      </label>
      <p className="field-hint">
        Leave it empty if the recording isn’t from any artist (a produced ID). New names are looked up
        tonight, during KALX Overnights.
      </p>
      <div className="station-id-actions">
        <button type="submit" className="btn-primary btn-small" disabled={busy || !title.trim()}>
          Save
        </button>
        <button type="button" className="btn-secondary btn-small" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
      {error && <p className="error-message">{error}</p>}
    </form>
  );
}

/**
 * Title corrections (decision 5): which artists an exact title is from.
 * Orphaned ones, whose title isn't in the latest export, come first, to move
 * to the renamed title or delete.
 */
const TitleCorrections = ({
  reloadKey,
  draft,
  onEdit,
  onChanged,
}: {
  reloadKey: number;
  draft: TitleCorrectionDraft | null;
  onEdit: (draft: TitleCorrectionDraft | null) => void;
  onChanged: () => void;
}) => {
  const [corrections, setCorrections] = useState<StationIdTitleCorrection[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    stationIdsAPI
      .listTitleCorrections()
      .then(setCorrections)
      .catch((err) => setError(errorMessage(err)));
  }, [reloadKey]);

  const remove = async (correction: StationIdTitleCorrection) => {
    if (!window.confirm(`Delete the correction for “${correction.title}”?`)) return;
    try {
      await stationIdsAPI.deleteTitleCorrection(correction.id);
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <section className="admin-section" id="title-corrections">
      <h3 className="section-heading">
        Title corrections
        <SectionLink anchor="title-corrections" title="Title corrections" />
      </h3>
      <p className="field-hint">
        When a title reads as the wrong artist, or a recording is from several artists, say which artists
        it’s from. Corrections are kept by exact title, so a renamed title needs its correction moved.
      </p>
      {draft ? (
        <Editor
          key={`${draft.id ?? 'new'}-${draft.title}`}
          draft={draft}
          onSaved={() => {
            onEdit(null);
            onChanged();
          }}
          onCancel={() => onEdit(null)}
        />
      ) : (
        <button
          type="button"
          className="btn-secondary btn-small"
          onClick={() => onEdit({ title: '', artistNames: [] })}
        >
          New title correction
        </button>
      )}
      {error && <p className="error-message">{error}</p>}
      {corrections?.length === 0 && <p className="field-hint">No title corrections yet.</p>}
      {corrections && corrections.length > 0 && (
        <ul className="station-id-corrections">
          {corrections.map((correction) => (
            <li key={correction.id} className={correction.orphaned ? 'station-id-orphaned' : undefined}>
              <div>
                <strong>{correction.title}</strong>
                {correction.orphaned && (
                  <span className="status-badge station-id-badge-pending">Not in the latest export</span>
                )}
              </div>
              <div className="field-hint">
                {correction.artist_names.length
                  ? correction.artist_names.join(', ')
                  : 'No artist (a produced ID)'}
              </div>
              <div className="station-id-actions">
                <button
                  type="button"
                  className="btn-link"
                  onClick={() =>
                    onEdit({ id: correction.id, title: correction.title, artistNames: correction.artist_names })
                  }
                >
                  {correction.orphaned ? 'Move or edit' : 'Edit'}
                </button>
                <button type="button" className="btn-link btn-link-danger" onClick={() => remove(correction)}>
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

export default TitleCorrections;
