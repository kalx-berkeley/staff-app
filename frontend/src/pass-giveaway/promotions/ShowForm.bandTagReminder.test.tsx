/**
 * The reminder to tag bands in the event name when publishing a show. See
 * docs/pass-giveaway/specs/band-tag-reminder/plan.md.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ShowForm from './ShowForm';
import { promotersAPI, showsAPI, venuesAPI, venuesMyAPI } from '../api';
import type { PromoterResponse, ShowResponse, VenueResponse } from '../types';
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

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return { ...actual, useNavigate: () => mockNavigate };
});

const venue = (id: number, name: string, overrides: Partial<VenueResponse> = {}): VenueResponse => ({
  id, name, address: '1 Main St', show_sourcing_instructions: null, pass_call_instructions: null,
  win_frequency_days: null, default_wheelchair_accessible: null, venue_type: 'music',
  default_age_restriction: null, default_movie_rating: null, default_num_pass_pairs: null,
  requires_phone_number: false, email_address_requirement: 'none', requires_email_address: false,
  staff_guest_requires_name: false, hold_close_notifications: false, track_pass_call_in: false,
  expects_band_tags: true, default_lottery_enabled: false, default_lottery_window_hours: 24,
  default_dj_preassign_prohibition_days: null, default_close_hours_before_show: null,
  staff_pass_day_offset: null, default_on_air_description: null,
  default_caller_special_instructions: null, default_staff_instructions: null, has_logo: false,
  show_name_with_logo: false, deleted: false, shows_have_external_promoter: false,
  owner_emails: [], owner_details: [], contacts_restricted: false, contacts_hidden: false, contacts: [],
  ...overrides,
});

const promoter = (id: number, name: string, expects_band_tags: boolean): PromoterResponse => ({
  id, name, show_sourcing_instructions: null, pass_call_instructions: null,
  requires_phone_number: false, email_address_requirement: 'none', requires_email_address: false,
  staff_guest_requires_name: false, hold_close_notifications: false, track_pass_call_in: false,
  expects_band_tags, deleted: false, owner_emails: [], owner_details: [], contacts_restricted: false, contacts_hidden: false, contacts: [],
} as unknown as PromoterResponse);

const venues = [
  venue(1, 'Band Hall'),
  venue(2, 'Quiet Hall', { expects_band_tags: false }),
  venue(3, 'Cinema', { venue_type: 'movie_theater' }),
  venue(4, 'Promoted Hall', { shows_have_external_promoter: true }),
  venue(5, 'Split Club', { staff_pass_day_offset: 1 }),
];

const renderForm = (path = '/promotions/shows/new') =>
  renderAndSettle(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/promotions/shows/new" element={<ShowForm />} />
        <Route path="/promotions/shows/:id/edit" element={<ShowForm />} />
      </Routes>
    </MemoryRouter>
  );

/** Fills in a valid single-day show called "Wolf Parade Live". */
const fillShow = (venueId: string) => {
  const eventName = screen.getByLabelText(/event name/i);
  eventName.textContent = 'Wolf Parade Live';
  fireEvent.input(eventName);
  fireEvent.change(screen.getByRole('combobox', { name: /Venue/ }), { target: { value: venueId } });
  if (venueId === '5') {
    fireEvent.change(screen.getByLabelText(/^On-Air Show Date/), { target: { value: '2099-12-04' } });
    fireEvent.change(screen.getByLabelText(/^On-Air Show Time/), { target: { value: '20:00' } });
  } else {
    fireEvent.change(screen.getByLabelText(/show date/i), { target: { value: '2099-12-04' } });
    fireEvent.change(screen.getByLabelText(/show time/i), { target: { value: '20:00' } });
  }
  fireEvent.change(screen.getByLabelText('Close Date'), { target: { value: '2099-12-02' } });
  fireEvent.change(screen.getByLabelText('Close Time'), { target: { value: '12:00' } });
};

const reminder = () => screen.queryByRole('alert');

const existingShow = (status: string, overrides: Partial<ShowResponse> = {}) =>
  ({
    id: 5,
    event_name: 'Wolf Parade Live',
    genre: [],
    venue: venues[0],
    promoter_id: null,
    show_date: '2099-12-31',
    show_time: '20:00',
    show_start_date: null,
    wheelchair_accessible: 'yes',
    num_pass_pairs: 2,
    staff_pass_adjustment: 0,
    planned_close_date: '2099-12-30',
    planned_close_time: '18:00',
    status,
    passes: [],
    bands: [],
    ...overrides,
  }) as unknown as ShowResponse;

describe('ShowForm band tag reminder', () => {
  const scrollIntoView = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(venuesAPI.list).mockResolvedValue(venues);
    vi.mocked(venuesMyAPI.listMy).mockResolvedValue(venues);
    vi.mocked(promotersAPI.list).mockResolvedValue([
      promoter(1, 'Quiet Promotions', false),
      promoter(2, 'Band Promotions', true),
    ]);
    vi.mocked(showsAPI.listGenres).mockResolvedValue([]);
    vi.mocked(showsAPI.suggestGenre).mockResolvedValue(null as never);
    vi.mocked(showsAPI.create).mockResolvedValue({ id: 42 } as ShowResponse);
    vi.mocked(showsAPI.publish).mockResolvedValue({ id: 42 } as ShowResponse);
    Element.prototype.scrollIntoView = scrollIntoView;
    // jsdom doesn't lay out text, so ranges have no geometry of their own.
    Range.prototype.getBoundingClientRect = () => new DOMRect(0, 0, 10, 10);
    globalThis.ResizeObserver ??= class {
      observe() {}
      disconnect() {}
      unobserve() {}
    } as unknown as typeof ResizeObserver;
  });

  afterEach(() => {
    window.getSelection()?.removeAllRanges();
  });

  it('stops publishing, scrolls to the event name and explains', async () => {
    await renderForm();
    fillShow('1');

    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('No bands or artists are tagged in the event name.');
    expect(alert).toHaveTextContent('choose Tag “…” as an artist');
    expect(alert).toHaveTextContent(
      'If Band Hall never has taggable bands or artists, a promotions rep can turn off this reminder on the venue\'s edit page.'
    );
    expect(alert.querySelector('a')).toBeNull();
    expect(scrollIntoView).toHaveBeenCalled();
    expect(showsAPI.create).not.toHaveBeenCalled();
  });

  it('publishes anyway when asked', async () => {
    await renderForm();
    fillShow('1');
    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Publish anyway' }));

    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows/42'));
    expect(showsAPI.publish).toHaveBeenCalledWith(42);
  });

  it('goes away once a band is tagged, and then publishes', async () => {
    vi.mocked(showsAPI.searchMusicBrainz).mockResolvedValue([{ id: 'abc', name: 'Wolf Parade' }]);
    await renderForm();
    fillShow('1');
    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));
    await screen.findByRole('alert');

    const range = document.createRange();
    const text = screen.getByLabelText(/event name/i).firstChild!;
    range.setStart(text, 0);
    range.setEnd(text, 11);
    window.getSelection()!.removeAllRanges();
    window.getSelection()!.addRange(range);
    act(() => {
      document.dispatchEvent(new Event('selectionchange'));
    });
    fireEvent.click(screen.getByRole('button', { name: /tag “wolf parade” as an artist/i }));
    fireEvent.click(await screen.findByRole('button', { name: 'Select' }));

    await waitFor(() => expect(reminder()).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));
    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows/42'));
    expect(showsAPI.create).toHaveBeenCalledWith(
      expect.objectContaining({ bands: [expect.objectContaining({ band_name: 'Wolf Parade' })] })
    );
  });

  it('never reminds when saving a draft', async () => {
    await renderForm();
    fillShow('1');

    fireEvent.click(screen.getByRole('button', { name: 'Save Draft' }));

    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows'));
    expect(reminder()).not.toBeInTheDocument();
  });

  it.each([
    ['a movie theater', '3'],
    ['a venue that turned it off', '2'],
  ])('never reminds at %s', async (_label, venueId) => {
    await renderForm();
    fillShow(venueId);

    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));

    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows/42'));
    expect(reminder()).not.toBeInTheDocument();
  });

  it("goes by the show's promoter over the venue, and names it", async () => {
    await renderForm();
    fillShow('4');
    fireEvent.change(screen.getByRole('combobox', { name: 'Promoter' }), { target: { value: '2' } });

    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "If Band Promotions never has taggable bands or artists, a promotions rep can turn off this reminder on the promoter's edit page."
    );

    // Switching to a promoter that turned the reminder off clears it
    fireEvent.change(screen.getByRole('combobox', { name: 'Promoter' }), { target: { value: '1' } });
    await waitFor(() => expect(reminder()).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Publish Show' }));
    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows/42'));
  });

  it('checks both split shows once', async () => {
    vi.mocked(showsAPI.createSplit).mockResolvedValue({
      on_air_show: { id: 41 },
      staff_show: { id: 42 },
    } as Awaited<ReturnType<typeof showsAPI.createSplit>>);
    await renderForm();
    fillShow('5');

    fireEvent.click(screen.getByRole('button', { name: 'Publish 2 Shows' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Publish both anyway' }));

    await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows/41'));
    expect(showsAPI.publish).toHaveBeenCalledTimes(2);
  });

  describe('editing', () => {
    it('reminds when updating a published show', async () => {
      vi.mocked(showsAPI.get).mockResolvedValue(existingShow('published'));
      vi.mocked(showsAPI.update).mockResolvedValue(existingShow('published'));
      await renderForm('/promotions/shows/5/edit');

      fireEvent.click(screen.getByRole('button', { name: 'Update Show' }));
      fireEvent.click(await screen.findByRole('button', { name: 'Update anyway' }));

      await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows'));
      expect(showsAPI.update).toHaveBeenCalledTimes(1);
    });

    it.each(['draft', 'closed'])('never reminds when updating a %s show', async (status) => {
      vi.mocked(showsAPI.get).mockResolvedValue(existingShow(status));
      vi.mocked(showsAPI.update).mockResolvedValue(existingShow(status));
      await renderForm('/promotions/shows/5/edit');

      fireEvent.click(screen.getByRole('button', { name: 'Update Show' }));

      await waitFor(() => expect(mockNavigate).toHaveBeenCalledWith('/promotions/shows'));
      expect(reminder()).not.toBeInTheDocument();
    });
  });
});
