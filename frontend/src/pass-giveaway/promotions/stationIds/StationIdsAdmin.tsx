import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { stationIdsAPI } from '../../api';
import type { StationIdRecording } from '../../types';
import { usePageTitle } from '../../../common/hooks/usePageTitle';
import { useScrollToSection } from '../../../common/hooks/useScrollToSection';
import UploadSection from './UploadSection';
import ArtistList from './ArtistList';
import TitleCorrections, { type TitleCorrectionDraft } from './TitleCorrections';

/**
 * Promotions → Admin → Station IDs (docs/pass-giveaway/specs/station-id-spins/plan.md):
 * upload DAD's export, check and correct the artists each
 * recording is from, and download a report.
 */
const StationIdsAdmin = () => {
  usePageTitle('Station IDs · Admin · Promotions');
  const sectionsRef = useScrollToSection();
  const [reloadKey, setReloadKey] = useState(0);
  const [counts, setCounts] = useState<{ waiting: number; recordings: number } | null>(null);
  const [draft, setDraft] = useState<TitleCorrectionDraft | null>(null);

  const reload = useCallback(() => setReloadKey((k) => k + 1), []);
  const correctTitle = useCallback(
    (recording: StationIdRecording) =>
      setDraft({
        id: recording.correction_id ?? undefined,
        title: recording.title,
        artistNames: recording.artists,
      }),
    [],
  );

  return (
    <div className="admin-container station-ids-admin" ref={sectionsRef}>
      <p>
        <Link to="/promotions/admin">← Admin</Link>
      </p>
      <h2>Station IDs</h2>
      <p className="field-hint">
        The DJ pages will tell the DJ when they’ve just played an artist we have a station ID from.
        {counts &&
          ` ${counts.recordings} recordings. ${
            counts.waiting
              ? `${counts.waiting} name${counts.waiting === 1 ? '' : 's'} waiting to be looked up on MusicBrainz, which happens only during KALX Overnights.`
              : 'Every name has been looked up.'
          }`}{' '}
        <a href={stationIdsAPI.reportUrl} download>
          Download the list (CSV)
        </a>
      </p>
      <UploadSection onUploaded={reload} />
      <TitleCorrections reloadKey={reloadKey} draft={draft} onEdit={setDraft} onChanged={reload} />
      <ArtistList reloadKey={reloadKey} onCorrectTitle={correctTitle} onCounts={setCounts} />
    </div>
  );
};

export default StationIdsAdmin;
