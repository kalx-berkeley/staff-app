import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, fireEvent, within } from '@testing-library/react';
import { BrowserRouter, MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { renderAndSettle } from '../../test/render';
import ShowBrowser from './ShowBrowser';
import { passesAPI, showsAPI } from '../api';
import type { MyIdentity, ShowSummary } from '../types';

vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({ user: { email: 'me@example.com', role: 'staff', profile: { name: 'Me' } } }),
}));

vi.mock('../api', () => ({
  showsAPI: { list: vi.fn(), getMyAgeChecks: vi.fn().mockResolvedValue({}) },
  passesAPI: { getMyPreassignIdentities: vi.fn().mockResolvedValue([]) },
  venuesAPI: { list: vi.fn().mockResolvedValue([]) },
}));

const show = (overrides: Partial<ShowSummary>): ShowSummary => ({
  id: 1,
  event_name: 'Rock Concert',
  genre: ['Rock'],
  venue: { id: 1, name: 'The Venue', venue_type: 'music' },
  show_date: '2030-12-31',
  show_time: '20:00',
  show_start_date: null,
  caller_special_instructions: null,
  age_restriction: '21+',
  movie_rating: null,
  wheelchair_accessible: 'yes',
  num_pass_pairs: 3,
  staff_pass_adjustment: 0,
  num_staff_passes: 3,
  num_tabler_passes: 0,
  status: 'published',
  available_pair_count: 3,
  available_staff_count: 3,
  guest_hold_staff_count: 0,
  unassigned_pair_count: 3,
  clothespin_available: true,
  planned_close_date: null,
  planned_close_time: null,
  planned_close_passed: false,
  announced: false,
  co_announce: false,
  published_at: null,
  bands: [],
  is_mine: false,
  in_feature_bin: false,
  feature_bin_releases: [],
  on_kalx_live: false,
  kalx_live_appearances: [],
  ...overrides,
});

const shows: ShowSummary[] = [
  show({ id: 1, event_name: 'Has Passes' }),
  show({ id: 2, event_name: 'All Claimed', available_staff_count: 0 }),
  // Its only staff pass is held for another staff member's +1 guest, which a claim takes over.
  show({ id: 3, event_name: 'Guest Hold Only', available_staff_count: 0, guest_hold_staff_count: 1 }),
  show({ id: 4, event_name: 'Past Planned Close', planned_close_passed: true }),
  show({ id: 5, event_name: 'Closed Show', status: 'closed' }),
];

const renderBrowser = async () => {
  await renderAndSettle(
    <BrowserRouter>
      <ShowBrowser />
    </BrowserRouter>
  );
  await screen.findByText('Has Passes');
};

const chooseFilter = (value: string) =>
  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by status' }), { target: { value } });

describe('Staff ShowBrowser status filter', () => {
  beforeEach(() => {
    // The filters live in the URL, which BrowserRouter shares between tests.
    window.history.replaceState(null, '', '/');
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(showsAPI.list).mockResolvedValue(shows);
  });

  it('shows every published show by default', async () => {
    await renderBrowser();

    expect(screen.getByRole('combobox', { name: 'Filter by status' })).toHaveValue('published');
    expect(screen.getByText('All Claimed')).toBeInTheDocument();
    expect(screen.getByText('Past Planned Close')).toBeInTheDocument();
    expect(screen.queryByText('Closed Show')).not.toBeInTheDocument();
  });

  it("hides shows with no staff passes (such as a split show's on-air show)", async () => {
    vi.mocked(showsAPI.list).mockResolvedValue([
      ...shows,
      show({ id: 6, event_name: 'Pairs Only', num_staff_passes: 0, available_staff_count: 0 }),
    ]);
    await renderBrowser();

    expect(screen.queryByText('Pairs Only')).not.toBeInTheDocument();
  });

  it('shows only shows with staff passes left to claim', async () => {
    await renderBrowser();

    chooseFilter('available');

    expect(await screen.findByText('Guest Hold Only')).toBeInTheDocument();
    expect(screen.getByText('Has Passes')).toBeInTheDocument();
    expect(screen.queryByText('All Claimed')).not.toBeInTheDocument();
    expect(screen.queryByText('Past Planned Close')).not.toBeInTheDocument();
    expect(screen.queryByText('Closed Show')).not.toBeInTheDocument();
  });

  it('says so when no show has staff passes available', async () => {
    vi.mocked(showsAPI.list).mockResolvedValue([shows[0], shows[1]].map((s) => ({ ...s, available_staff_count: 0 })));
    await renderAndSettle(
      <BrowserRouter>
        <ShowBrowser />
      </BrowserRouter>
    );
    await screen.findByText('All Claimed');

    chooseFilter('available');

    expect(await screen.findByText('No shows have staff passes available at this time.')).toBeInTheDocument();
  });
});

describe('Staff ShowBrowser for people who can reserve pass pairs', () => {
  const noStaffPasses = { available_staff_count: 0 };
  const djShows: ShowSummary[] = [
    show({ id: 1, event_name: 'Has Passes' }),
    show({ id: 2, event_name: 'Pairs Left', ...noStaffPasses, unassigned_pair_count: 2 }),
    show({ id: 3, event_name: 'Nothing Left', ...noStaffPasses, unassigned_pair_count: 0 }),
    show({ id: 4, event_name: 'On-Air Half', ...noStaffPasses, num_staff_passes: 0 }),
    show({ id: 5, event_name: 'Closed Show', ...noStaffPasses, status: 'closed' }),
    show({ id: 6, event_name: 'Past Close', ...noStaffPasses, planned_close_passed: true }),
  ];
  const identity: MyIdentity = {
    kind: 'persona',
    name: 'DJ Me',
    persona_id: 9,
    specialty_show_id: null,
    dates: [],
    talk_show_dates: {},
    schedule_known: false,
  };

  const card = (name: string) => screen.getByText(name).closest('.show-card') as HTMLElement;

  beforeEach(() => {
    window.history.replaceState(null, '', '/');
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(showsAPI.list).mockResolvedValue(djShows);
    vi.mocked(passesAPI.getMyPreassignIdentities).mockResolvedValue([identity]);
  });

  afterEach(() => {
    vi.mocked(passesAPI.getMyPreassignIdentities).mockResolvedValue([]);
  });

  it('greys out only shows with no staff passes and no pass pairs left', async () => {
    window.history.replaceState(null, '', '/?status=all');
    await renderBrowser();

    expect(card('Has Passes')).not.toHaveClass('show-card-dimmed');
    expect(card('Pairs Left')).not.toHaveClass('show-card-dimmed');
    for (const name of ['Nothing Left', 'Closed Show', 'Past Close']) {
      expect(card(name)).toHaveClass('show-card-dimmed');
    }
    const pairs = within(card('Pairs Left')).getByText(/Pass Pairs to Reserve:/);
    expect(pairs.nextElementSibling).toHaveTextContent('2');
    const closedPairs = within(card('Closed Show')).getByText(/Pass Pairs to Reserve:/);
    expect(closedPairs.nextElementSibling).toHaveTextContent('0');
  });

  it('shows the pass pairs in the list view too', async () => {
    localStorage.setItem('kalx_staff_view_mode', 'compact');
    await renderBrowser();

    expect(screen.getByRole('columnheader', { name: /Pass Pairs to Reserve/ })).toBeInTheDocument();
    const row = screen.getByText('Pairs Left').closest('tr') as HTMLElement;
    expect(row).not.toHaveClass('show-dimmed');
    expect(within(row).getByRole('cell', { name: '2' })).toBeInTheDocument();
    expect(screen.getByText('Nothing Left').closest('tr')).toHaveClass('show-dimmed');
  });

  it("includes a split show's on-air show", async () => {
    await renderBrowser();

    // Without the schedule, so the page doesn't depend on Spinitron
    expect(passesAPI.getMyPreassignIdentities).toHaveBeenCalledWith(false);
    expect(card('On-Air Half')).not.toHaveClass('show-card-dimmed');
  });

  it('filters to shows with pass pairs to reserve', async () => {
    await renderBrowser();

    chooseFilter('reservable');

    expect(await screen.findByText('Pairs Left')).toBeInTheDocument();
    expect(screen.getByText('On-Air Half')).toBeInTheDocument();
    for (const name of ['Nothing Left', 'Closed Show', 'Past Close']) {
      expect(screen.queryByText(name)).not.toBeInTheDocument();
    }
  });

  it('keeps the page as it was for everyone else', async () => {
    vi.mocked(passesAPI.getMyPreassignIdentities).mockResolvedValue([]);
    window.history.replaceState(null, '', '/?status=reservable');
    await renderBrowser();

    expect(card('Pairs Left')).toHaveClass('show-card-dimmed');
    expect(screen.queryByText(/Pass Pairs to Reserve/)).not.toBeInTheDocument();
    expect(screen.queryByText('On-Air Half')).not.toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Filter by status' })).toHaveValue('published');
  });

  it('still lists shows when checking for pass pair access fails', async () => {
    vi.mocked(passesAPI.getMyPreassignIdentities).mockRejectedValue(new Error('down'));
    await renderBrowser();

    expect(card('Pairs Left')).toHaveClass('show-card-dimmed');
  });
});

describe('Staff ShowBrowser filters in the URL', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(showsAPI.list).mockResolvedValue(shows);
  });

  it('keeps every filter after opening a show and going back', async () => {
    const ShowPage = () => {
      const navigate = useNavigate();
      return <button onClick={() => navigate(-1)}>Back</button>;
    };
    await renderAndSettle(
      <MemoryRouter initialEntries={['/staff/shows']}>
        <Routes>
          <Route path="/staff/shows" element={<ShowBrowser />} />
          <Route path="/staff/shows/:id" element={<ShowPage />} />
        </Routes>
      </MemoryRouter>
    );
    await screen.findByText('Has Passes');

    chooseFilter('all');
    fireEvent.change(screen.getByLabelText('Sort by:'), { target: { value: 'venue' } });
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'Closed' } });
    fireEvent.change(screen.getByLabelText('Genre'), { target: { value: 'Rock' } });
    fireEvent.change(screen.getByLabelText('To:'), { target: { value: '12/31/2031' } });
    expect(await screen.findByText('Closed Show')).toBeInTheDocument();
    expect(screen.queryByText('Has Passes')).not.toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('link', { name: 'View' })[0]);
    fireEvent.click(await screen.findByRole('button', { name: 'Back' }));

    expect(await screen.findByText('Closed Show')).toBeInTheDocument();
    expect(screen.queryByText('Has Passes')).not.toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Filter by status' })).toHaveValue('all');
    expect(screen.getByLabelText('Sort by:')).toHaveValue('venue');
    expect(screen.getByLabelText('Search')).toHaveValue('Closed');
    expect(screen.getByLabelText('Genre')).toHaveValue('Rock');
    expect(screen.getByLabelText('To:')).toHaveValue('12/31/2031');
  });
});

describe('Staff ShowBrowser 21+ badges', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/');
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(showsAPI.list).mockResolvedValue([
      show({ id: 1, event_name: 'Has Passes' }),
      show({ id: 2, event_name: 'Maybe Show' }),
      show({ id: 3, event_name: 'Fine Show' }),
    ]);
  });

  it('marks 21+ shows the staff member is, or might be, too young for', async () => {
    vi.mocked(showsAPI.getMyAgeChecks).mockResolvedValue({ 1: 'under_21', 2: 'maybe_under_21' });

    await renderBrowser();

    expect(await screen.findByText("21+: you're under 21")).toHaveAttribute(
      'title',
      expect.stringContaining("you'll be under 21 on Dec 31, 2030"),
    );
    expect(screen.getByText('21+: check your age')).toBeInTheDocument();
    expect(screen.getAllByText(/^21\+: /)).toHaveLength(2);
  });
});
