import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderAndSettle } from '../../test/render';
import { onAirAPI } from '../api';
import type { StationIdMatch } from '../types';
import SpinMatchNotifier from './SpinMatchNotifier';

vi.mock('../api', () => ({
  onAirAPI: {
    getSpinMatches: vi.fn(),
    dismissSpinMatch: vi.fn(),
    getStationIdMatches: vi.fn(),
    dismissStationIdMatch: vi.fn(),
    voteOnStationIdMatch: vi.fn(),
  },
}));

const stationId = (fields: Partial<StationIdMatch> = {}): StationIdMatch => ({
  spin_id: 5,
  spin_artist: 'Nemesis',
  spin_song: 'Birdforest',
  artist_id: 1,
  artist_name: 'Nemesis',
  member_name: null,
  recordings: [
    { title: 'Nemesis (Joe)', length_seconds: 7, is_legal: true },
    { title: 'Nemesis Tune', length_seconds: 31.5, is_legal: false },
  ],
  ambiguous: false,
  candidate_name: null,
  candidate_disambiguation: null,
  vote: null,
  ...fields,
});

const renderNotifier = () =>
  renderAndSettle(
    <MemoryRouter>
      <SpinMatchNotifier />
    </MemoryRouter>,
  );

describe('SpinMatchNotifier station ID cards', () => {
  beforeEach(() => {
    vi.mocked(onAirAPI.getSpinMatches).mockResolvedValue([]);
    vi.mocked(onAirAPI.dismissStationIdMatch).mockResolvedValue();
    vi.mocked(onAirAPI.voteOnStationIdMatch).mockResolvedValue();
  });

  it('shows what was played and every recording, legal first', async () => {
    vi.mocked(onAirAPI.getStationIdMatches).mockResolvedValue([stationId()]);
    await renderNotifier();
    expect(screen.getByText('Birdforest')).toBeInTheDocument();
    expect(screen.getByText('We have 2 station IDs from Nemesis:')).toBeInTheDocument();
    const items = screen.getAllByRole('listitem');
    expect(items.map((li) => li.textContent)).toEqual([
      'Legal Nemesis (Joe) 0:07.0',
      'Non-Legal Nemesis Tune 0:31.5',
    ]);
    expect(screen.queryByRole('button', { name: 'Same band' })).not.toBeInTheDocument();
  });

  it('names the band a member is in', async () => {
    vi.mocked(onAirAPI.getStationIdMatches).mockResolvedValue([
      stationId({
        spin_artist: 'Andy Bell',
        member_name: 'Andy Bell',
        artist_name: 'Ride',
        recordings: [{ title: 'Ride (Andy Bell)', length_seconds: 5, is_legal: true }],
      }),
    ]);
    await renderNotifier();
    expect(screen.getByText('We have a Legal ID from Ride:')).toBeInTheDocument();
    expect(screen.getByText(/You just played/).textContent).toBe(
      'You just played Birdforest by Andy Bell of Ride.',
    );
  });

  it('asks whether an unsure match is the same band', async () => {
    vi.mocked(onAirAPI.getStationIdMatches).mockResolvedValue([
      stationId({ ambiguous: true, candidate_name: 'Nemesis', candidate_disambiguation: 'Leeds punk' }),
    ]);
    await renderNotifier();
    expect(screen.getByText(/This may be a different/).textContent).toContain('(Leeds punk)');
    fireEvent.click(screen.getByRole('button', { name: 'Different band' }));
    expect(await screen.findByText('Thanks!')).toBeInTheDocument();
    expect(onAirAPI.voteOnStationIdMatch).toHaveBeenCalledWith(5, 1, 'different');
    expect(screen.getByRole('button', { name: 'Different band' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('removes a produced ID once voted not an artist', async () => {
    vi.mocked(onAirAPI.getStationIdMatches).mockResolvedValue([stationId()]);
    await renderNotifier();
    fireEvent.click(screen.getByRole('button', { name: 'This is a produced ID, not an artist' }));
    await waitFor(() => expect(screen.queryByText('Birdforest')).not.toBeInTheDocument());
    expect(onAirAPI.voteOnStationIdMatch).toHaveBeenCalledWith(5, 1, 'not_artist');
    expect(onAirAPI.dismissStationIdMatch).toHaveBeenCalledWith(5, 1);
  });

  it('dismisses a card in every tab', async () => {
    vi.mocked(onAirAPI.getStationIdMatches).mockResolvedValue([stationId()]);
    await renderNotifier();
    const card = screen.getByText('Birdforest').closest('.station-id-toast') as HTMLElement;
    fireEvent.click(within(card).getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByText('Birdforest')).not.toBeInTheDocument();
    await waitFor(() => expect(onAirAPI.dismissStationIdMatch).toHaveBeenCalledWith(5, 1));
  });
});
