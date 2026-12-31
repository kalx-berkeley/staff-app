/** The genre suggested from MusicBrainz when the event name is filled in. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ShowForm from './ShowForm';
import { promotersAPI, showsAPI, venuesAPI, venuesMyAPI } from '../api';
import { MAX_ATTEMPTS, MusicBrainzBusyError } from '../musicBrainzRetry';
import { renderAndSettle } from '../../test/render';

vi.mock('../api', () => ({
  showsAPI: {
    create: vi.fn(),
    createSplit: vi.fn(),
    update: vi.fn(),
    get: vi.fn(),
    publish: vi.fn(),
    listGenres: vi.fn(),
    analyzeDescription: vi.fn(),
    listStaffPassClaimants: vi.fn(),
    searchMusicBrainz: vi.fn(),
    suggestGenre: vi.fn(),
  },
  venuesAPI: { list: vi.fn() },
  venuesMyAPI: { listMy: vi.fn() },
  promotersAPI: { list: vi.fn() },
  passesAPI: { getPreassignIdentities: vi.fn().mockResolvedValue([]) },
}));

const suggestGenre = vi.mocked(showsAPI.suggestGenre);
const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

const fillEventName = async () => {
  const eventName = screen.getByLabelText(/event name/i);
  eventName.textContent = 'Wolf Parade';
  fireEvent.input(eventName);
  await act(async () => {
    fireEvent.blur(eventName);
  });
};

describe('ShowForm genre suggestion', () => {
  beforeEach(async () => {
    vi.useFakeTimers();
    suggestGenre.mockReset();
    vi.mocked(venuesAPI.list).mockResolvedValue([]);
    vi.mocked(venuesMyAPI.listMy).mockResolvedValue([]);
    vi.mocked(promotersAPI.list).mockResolvedValue([]);
    vi.mocked(showsAPI.listGenres).mockResolvedValue([]);
    await renderAndSettle(
      <MemoryRouter>
        <ShowForm />
      </MemoryRouter>
    );
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('says it is trying again while MusicBrainz is busy, then fills in the genre', async () => {
    suggestGenre.mockRejectedValueOnce(new MusicBrainzBusyError());
    suggestGenre.mockResolvedValue(['Indie Rock']);
    await fillEventName();
    expect(screen.getByRole('status')).toHaveTextContent(
      `MusicBrainz is busy, trying again (attempt 2 of ${MAX_ATTEMPTS})`
    );

    await advance(1000);
    expect(screen.getByText('Indie Rock')).toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('says so when MusicBrainz stays busy', async () => {
    suggestGenre.mockRejectedValue(new MusicBrainzBusyError());
    await fillEventName();
    await advance(60_000);
    expect(suggestGenre).toHaveBeenCalledTimes(MAX_ATTEMPTS);
    expect(screen.getByRole('status')).toHaveTextContent('MusicBrainz is too busy to suggest one');
  });

  it('stops trying once a genre is entered, and keeps it', async () => {
    suggestGenre.mockRejectedValueOnce(new MusicBrainzBusyError());
    suggestGenre.mockResolvedValue(['Indie Rock']);
    await fillEventName();

    const input = document.getElementById('genre-input')!;
    fireEvent.change(input, { target: { value: 'punk' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await advance(60_000);

    expect(suggestGenre).toHaveBeenCalledTimes(1);
    expect(screen.getByText('punk')).toBeInTheDocument();
    expect(screen.queryByText('Indie Rock')).not.toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
