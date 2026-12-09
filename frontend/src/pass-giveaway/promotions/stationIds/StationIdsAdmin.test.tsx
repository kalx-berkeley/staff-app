import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderAndSettle } from '../../../test/render';
import { stationIdsAPI } from '../../api';
import type { StationIdArtist, StationIdArtistList, StationIdUploadSummary } from '../../types';
import StationIdsAdmin from './StationIdsAdmin';

vi.mock('../../api', () => ({
  stationIdsAPI: {
    list: vi.fn(),
    upload: vi.fn(),
    setOverride: vi.fn(),
    lookUpAgain: vi.fn(),
    searchRecordings: vi.fn(),
    listTitleCorrections: vi.fn(),
    saveTitleCorrection: vi.fn(),
    deleteTitleCorrection: vi.fn(),
    reportUrl: '/api/pass-giveaway/admin/station-ids/export.csv',
  },
}));

const MBID = '5b11f4ce-a62d-471e-81fc-a69a8278c7da';

const artist = (fields: Partial<StationIdArtist> = {}): StationIdArtist => ({
  id: 1,
  name: 'Rancid',
  active: true,
  lookup_status: 'done',
  looked_up_at: '2026-12-09T10:00:00Z',
  is_artist: true,
  musicbrainz_id: MBID,
  source: 'lookup',
  votes: { same: 0, different: 0, not_artist: 0 },
  artist_confidence: 0.95,
  identity_confidence: 0.97,
  candidates: [{ id: MBID, name: 'Rancid', disambiguation: '' }],
  possible_misspelling: null,
  reasons: 'exact MusicBrainz match',
  split_into: null,
  override_is_artist: null,
  override_musicbrainz_id: null,
  aliases: [{ id: 2, name: 'Tim Armstrong', musicbrainz_id: null, active: true }],
  recordings: [
    { id: 10, title: 'Rancid (Tim)', length_seconds: 4.7, is_legal: true, artists: ['Rancid'], correction_id: null },
  ],
  ...fields,
});

const list = (artists: StationIdArtist[], waiting = 0): StationIdArtistList => ({
  total: artists.length,
  artists,
  waiting,
  recordings: 2258,
});

const summary = (fields: Partial<StationIdUploadSummary> = {}): StationIdUploadSummary => ({
  recordings: 2258,
  added_titles: [],
  removed_titles: [],
  new_names: [],
  inactive_names: [],
  orphaned_corrections: [],
  errors: [],
  imported_enriched: false,
  ...fields,
});

const renderPage = async () => {
  await renderAndSettle(
    <MemoryRouter>
      <StationIdsAdmin />
    </MemoryRouter>,
  );
  // The artist list loads after a short pause, for typing
  await screen.findByText('1 artist');
};

describe('StationIdsAdmin', () => {
  beforeEach(() => {
    vi.mocked(stationIdsAPI.list).mockResolvedValue(list([artist()], 3));
    vi.mocked(stationIdsAPI.listTitleCorrections).mockResolvedValue([]);
  });

  it('says how many names wait for the overnight lookup', async () => {
    await renderPage();
    expect(screen.getByText(/3 names waiting to be looked up/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Download the list (CSV)' })).toHaveAttribute(
      'href',
      '/api/pass-giveaway/admin/station-ids/export.csv',
    );
  });

  it('previews an upload, then applies it', async () => {
    vi.mocked(stationIdsAPI.upload).mockImplementation(async (_file, step) =>
      summary({
        added_titles: ['King Britt'],
        removed_titles: ['King Brit'],
        new_names: step === 'preview' ? ['King Britt'] : ['King Britt'],
      }),
    );
    await renderPage();
    const file = new File(['TITLE,LENGTH,Legal ID\n'], 'export.csv', { type: 'text/csv' });
    fireEvent.change(screen.getByLabelText('Station ID export (CSV)'), { target: { files: [file] } });

    expect(await screen.findByText('What this upload changes')).toBeInTheDocument();
    expect(stationIdsAPI.upload).toHaveBeenLastCalledWith(file, 'preview');
    expect(screen.getByText('New names, looked up tonight: 1')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Upload' }));
    expect(await screen.findByText('Uploaded')).toBeInTheDocument();
    expect(stationIdsAPI.upload).toHaveBeenLastCalledWith(file, 'apply');
    // The artist list reloads
    await waitFor(() => expect(stationIdsAPI.list).toHaveBeenCalledTimes(2));
  });

  it('saves an artist correction', async () => {
    vi.mocked(stationIdsAPI.setOverride).mockResolvedValue(
      artist({ is_artist: false, source: 'correction', override_is_artist: false }),
    );
    await renderPage();
    fireEvent.click(screen.getByText('Rancid', { selector: 'strong' }));
    fireEvent.change(screen.getByLabelText('Is it from an artist?'), { target: { value: 'no' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save correction' }));

    expect(await screen.findByText('Saved')).toBeInTheDocument();
    expect(stationIdsAPI.setOverride).toHaveBeenCalledWith(1, {
      override_is_artist: false,
      override_musicbrainz_id: null,
    });
    expect(screen.getByText('Not an artist', { selector: '.status-badge' })).toBeInTheDocument();
  });

  it('corrects a recording’s artists from its card', async () => {
    vi.mocked(stationIdsAPI.saveTitleCorrection).mockResolvedValue({
      id: 5,
      title: 'Rancid (Tim)',
      artist_names: ['Rancid', 'Tim Armstrong'],
      orphaned: false,
      created_by: 'promo@test.com',
      updated_at: '2026-12-09T10:00:00Z',
    });
    await renderPage();
    fireEvent.click(screen.getByText('Rancid', { selector: 'strong' }));
    fireEvent.click(screen.getByRole('button', { name: 'Correct artists' }));

    const editor = screen.getByRole('heading', { name: 'New title correction' }).closest('form')!;
    expect(within(editor).getByLabelText(/^Title/)).toHaveValue('Rancid (Tim)');
    fireEvent.change(within(editor).getByLabelText(/^Artists in this recording/), {
      target: { value: 'Rancid\nTim Armstrong\n' },
    });
    fireEvent.click(within(editor).getByRole('button', { name: 'Save' }));

    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'New title correction' })).not.toBeInTheDocument(),
    );
    expect(stationIdsAPI.saveTitleCorrection).toHaveBeenCalledWith(
      { title: 'Rancid (Tim)', artist_names: ['Rancid', 'Tim Armstrong'] },
      undefined,
    );
    await waitFor(() => expect(stationIdsAPI.listTitleCorrections).toHaveBeenCalledTimes(2));
  });

  it('lists orphaned title corrections to move', async () => {
    vi.mocked(stationIdsAPI.listTitleCorrections).mockResolvedValue([
      {
        id: 5,
        title: 'Five - 6 - 7 - 8s',
        artist_names: [],
        orphaned: true,
        created_by: null,
        updated_at: '2026-12-09T10:00:00Z',
      },
    ]);
    await renderPage();
    expect(screen.getByText('Not in the latest export')).toBeInTheDocument();
    expect(screen.getByText('No artist (a produced ID)')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Move or edit' }));
    expect(screen.getByRole('heading', { name: 'Edit title correction' })).toBeInTheDocument();
  });
});
