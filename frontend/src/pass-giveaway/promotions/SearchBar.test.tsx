import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useState } from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import SearchBar from './SearchBar';
import type { ShowSearchFilters } from '../showListUrlState';
import { venuesAPI } from '../api';
import type { VenueResponse, ShowSummary } from '../types';

vi.mock('../api', () => ({
  venuesAPI: {
    list: vi.fn(),
  },
}));

const makeVenue = (overrides: Partial<VenueResponse> = {}): VenueResponse => ({
  id: 1,
  name: 'Venue A',
  address: '123 Main St',
  show_sourcing_instructions: null,
  pass_call_instructions: null,
  win_frequency_days: null,
  default_wheelchair_accessible: null,
  default_age_restriction: null,
  deleted: false,
  default_lottery_enabled: false,
  default_lottery_window_hours: 24,
  default_dj_preassign_prohibition_days: null,
  owner_emails: [],
  contacts: [],
  ...overrides,
} as VenueResponse);

const venueA = makeVenue({ id: 1, name: 'Venue A', address: '123 Main St' });
const venueB = makeVenue({ id: 2, name: 'Venue B', address: '456 Oak Ave' });

const mockVenues: VenueResponse[] = [venueA, venueB];

const makeShow = (overrides: Partial<ShowSummary> = {}): ShowSummary => ({
  id: 1,
  event_name: 'Rock Concert',
  genre: ['Rock'],
  venue: venueA,
  show_date: '2024-12-31',
  show_time: '20:00',
  show_start_date: null,
  caller_special_instructions: null,
  age_restriction: 'all_ages',
  movie_rating: null,
  wheelchair_accessible: 'yes',
  num_pass_pairs: 2,
  staff_pass_adjustment: 0,
  num_staff_passes: 2,
  num_tabler_passes: 0,
  status: 'published',
  available_pair_count: 2,
  available_staff_count: 2,
  guest_hold_staff_count: 0,
  unassigned_pair_count: 2,
  clothespin_available: false,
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

const rockShow = makeShow({ id: 1, event_name: 'Rock Concert', genre: ['Rock'], venue: venueA });
const jazzShow = makeShow({ id: 2, event_name: 'Jazz Night', genre: ['Jazz'], venue: venueB });

const NO_FILTERS: ShowSearchFilters = { query: '', venueId: '', genre: '' };

// The page keeps the filters; this stands in for it.
const Harness = ({
  shows,
  onSearch,
  initial = NO_FILTERS,
}: {
  shows: ShowSummary[];
  onSearch: (results: ShowSummary[]) => void;
  initial?: ShowSearchFilters;
}) => {
  const [filters, setFilters] = useState(initial);
  return (
    <SearchBar
      shows={shows}
      onSearch={onSearch}
      filters={filters}
      onFiltersChange={(changes) => setFilters((f) => ({ ...f, ...changes }))}
    />
  );
};

describe('SearchBar', () => {
  const mockOnSearch = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(venuesAPI.list).mockResolvedValue(mockVenues);
  });

  describe('Client-Side Filtering', () => {
    it('should call onSearch with all shows when no filters are applied', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => {
        expect(mockOnSearch).toHaveBeenCalledWith(shows);
      });
    });

    it('should filter shows by freetext search', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/search/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/search/i), { target: { value: 'Rock' } });

      await waitFor(() => {
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(1);
        expect(lastCall[0].event_name).toBe('Rock Concert');
      });
    });

    it('should filter shows by genre', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/genre/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/genre/i), { target: { value: 'Jazz' } });

      await waitFor(() => {
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(1);
        expect(lastCall[0].event_name).toBe('Jazz Night');
      });
    });

    it('should filter shows by venue', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/venue/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/venue/i), { target: { value: '2' } });

      await waitFor(() => {
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(1);
        expect(lastCall[0].event_name).toBe('Jazz Night');
      });
    });

    it('should return empty array when no shows match', async () => {
      const shows = [rockShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/search/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/search/i), { target: { value: 'Nonexistent' } });

      await waitFor(() => {
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(0);
      });
    });
  });

  describe('Clear Filters', () => {
    it('should show clear button when filters are applied', async () => {
      render(<Harness shows={[rockShow]} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/search/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/search/i), { target: { value: 'Rock' } });

      await waitFor(() => {
        expect(screen.getByRole('button', { name: /clear/i })).toBeInTheDocument();
      });
    });

    it('should not show clear button when no filters are applied', async () => {
      render(<Harness shows={[rockShow]} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/search/i)).toBeInTheDocument());

      expect(screen.queryByRole('button', { name: /clear/i })).not.toBeInTheDocument();
    });

    it('should clear all filters when clear button is clicked', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} />);

      await waitFor(() => expect(screen.getByLabelText(/search/i)).toBeInTheDocument());

      fireEvent.change(screen.getByLabelText(/search/i), { target: { value: 'Rock' } });
      await waitFor(() => expect(screen.getByRole('button', { name: /clear/i })).toBeInTheDocument());

      fireEvent.click(screen.getByRole('button', { name: /clear/i }));

      await waitFor(() => {
        expect(screen.getByLabelText(/search/i)).toHaveValue('');
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(2);
      });
    });
  });

  describe('Venue Dropdown', () => {
    it('should populate venue dropdown from API', async () => {
      render(<Harness shows={[rockShow]} onSearch={mockOnSearch} />);

      await waitFor(() => {
        expect(screen.getByRole('option', { name: 'Venue A' })).toBeInTheDocument();
        expect(screen.getByRole('option', { name: 'Venue B' })).toBeInTheDocument();
      });
    });
  });

  describe('Initial Filters', () => {
    it('should apply a genre filter the page passes in', async () => {
      const shows = [rockShow, jazzShow];
      render(<Harness shows={shows} onSearch={mockOnSearch} initial={{ ...NO_FILTERS, genre: 'Jazz' }} />);

      await waitFor(() => {
        const lastCall = mockOnSearch.mock.calls[mockOnSearch.mock.calls.length - 1][0] as ShowSummary[];
        expect(lastCall).toHaveLength(1);
        expect(lastCall[0].genre).toEqual(['Jazz']);
      });
    });

    it('should open the filters with a venue the page passes in selected', async () => {
      render(<Harness shows={[rockShow, jazzShow]} onSearch={mockOnSearch} initial={{ ...NO_FILTERS, venueId: 2 }} />);

      expect(screen.getByRole('button', { name: /Filters \(1\)/ })).toHaveAttribute('aria-expanded', 'true');
      await waitFor(() => {
        expect(screen.getByLabelText('Venue')).toHaveValue('2');
      });
    });

    it('should start with the filters closed when none are set', async () => {
      render(<Harness shows={[rockShow]} onSearch={mockOnSearch} />);

      expect(screen.getByRole('button', { name: /Filters/ })).toHaveAttribute('aria-expanded', 'false');
      await screen.findByRole('option', { name: 'Venue A' });
    });
  });
});
