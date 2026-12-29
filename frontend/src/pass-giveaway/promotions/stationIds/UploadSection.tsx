import { useState } from 'react';
import SectionLink from '../../../common/components/SectionLink';
import { stationIdsAPI } from '../../api';
import type { StationIdUploadSummary } from '../../types';
import { errorMessage } from '../../../common/utils';

/** A count with its items listed underneath, folded away. */
function SummaryItem({ label, items }: { label: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <li>
      <details>
        <summary>
          {label}: {items.length}
        </summary>
        <ul className="station-id-summary-items">
          {items.map((item, i) => (
            <li key={`${item}-${i}`}>{item}</li>
          ))}
        </ul>
      </details>
    </li>
  );
}

function Summary({ summary }: { summary: StationIdUploadSummary }) {
  const nothing =
    !summary.added_titles.length &&
    !summary.removed_titles.length &&
    !summary.new_names.length &&
    !summary.inactive_names.length &&
    !summary.orphaned_corrections.length &&
    !summary.errors.length;
  return (
    <>
      <p>
        {summary.recordings} recordings.
        {summary.imported_enriched &&
          ' This first upload also brings in the enrichment script’s lookups and overrides.'}
        {nothing && ' Nothing else changes.'}
      </p>
      <ul className="station-id-summary">
        <SummaryItem label="New recordings" items={summary.added_titles} />
        <SummaryItem label="Recordings no longer in the export" items={summary.removed_titles} />
        <SummaryItem label="New names, looked up tonight" items={summary.new_names} />
        <SummaryItem label="Names left with no recordings" items={summary.inactive_names} />
        <SummaryItem
          label="Title corrections whose title isn’t in the export"
          items={summary.orphaned_corrections}
        />
        <SummaryItem label="Rows that couldn’t be read (skipped)" items={summary.errors} />
      </ul>
    </>
  );
}

/**
 * Upload DAD's station ID export, as it is: choosing the
 * file previews what it changes, and Upload applies it.
 */
const UploadSection = ({ onUploaded }: { onUploaded: () => void }) => {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<StationIdUploadSummary | null>(null);
  const [uploaded, setUploaded] = useState<StationIdUploadSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = async (chosen: File | null) => {
    setFile(chosen);
    setPreview(null);
    setUploaded(null);
    setError(null);
    if (!chosen) return;
    setBusy(true);
    try {
      setPreview(await stationIdsAPI.upload(chosen, 'preview'));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const apply = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setUploaded(await stationIdsAPI.upload(file, 'apply'));
      setPreview(null);
      setFile(null);
      onUploaded();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="admin-section" id="upload">
      <h3 className="section-heading">
        Upload the export
        <SectionLink anchor="upload" title="Upload the export" />
      </h3>
      <p className="field-hint">
        Export the station ID list from DAD as CSV and upload it as it is, whenever
        recordings are added or renamed. Corrections made here are kept.
      </p>
      <label className="station-id-file">
        Station ID export (CSV)
        <input
          type="file"
          accept=".csv,text/csv"
          // Choosing the same file again previews it again
          key={uploaded ? 'done' : 'choose'}
          onChange={(e) => choose(e.target.files?.[0] ?? null)}
          disabled={busy}
        />
      </label>
      {busy && <p>Working…</p>}
      {error && <p className="error-message">{error}</p>}
      {preview && (
        <div className="station-id-preview">
          <h4>What this upload changes</h4>
          <Summary summary={preview} />
          <div className="station-id-actions">
            <button type="button" className="btn-primary btn-small" onClick={apply} disabled={busy}>
              Upload
            </button>
            <button
              type="button"
              className="btn-secondary btn-small"
              onClick={() => choose(null)}
              disabled={busy}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {uploaded && (
        <div className="success-message station-id-preview" role="status">
          <h4>Uploaded</h4>
          <Summary summary={uploaded} />
        </div>
      )}
    </section>
  );
};

export default UploadSection;
