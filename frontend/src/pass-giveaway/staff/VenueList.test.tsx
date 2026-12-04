import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, fireEvent, within, cleanup } from '@testing-library/react';
import { MemoryRouter, Routes, Route, useNavigate } from 'react-router-dom';
import VenueList from './VenueList';
import { venuesAPI } from '../api';
import { renderAndSettle } from '../../test/render';
import type { VenueResponse } from '../types';

vi.mock('../api', () => ({
  venuesAPI: { list: vi.fn() },
}));

const venues = [
  {
    id: 1,
    name: 'The Fox Theater',
    address: '1807 Telegraph Ave',
    owner_details: [
      { name: 'Ana Lopez', email: 'ana@kalx.berkeley.edu', phone: '5105551234' },
      { name: 'Ben Ito', email: 'ben@kalx.berkeley.edu', phone: null },
    ],
  },
  { id: 2, name: 'Cornerstone', address: '2367 Shattuck Ave', owner_details: [] },
] as unknown as VenueResponse[];

const rowFor = (venueName: string) => screen.getByText(venueName).closest('tr')!;

describe('staff VenueList', () => {
  beforeEach(() => {
    vi.mocked(venuesAPI.list).mockResolvedValue(venues);
  });

  afterEach(() => {
    cleanup();
  });

  it('lists every rep of a venue, each with a mailto link and any phone number', async () => {
    await renderAndSettle(<MemoryRouter><VenueList /></MemoryRouter>);

    const fox = within(rowFor('The Fox Theater'));
    expect(fox.getByText('Ana Lopez')).toBeInTheDocument();
    expect(fox.getByText('Ben Ito')).toBeInTheDocument();
    expect(fox.getByRole('link', { name: 'ben@kalx.berkeley.edu' })).toHaveAttribute(
      'href',
      'mailto:ben@kalx.berkeley.edu',
    );
    expect(fox.getByRole('link', { name: '(510) 555-1234' })).toHaveAttribute(
      'href',
      'tel:5105551234',
    );
    expect(fox.queryAllByRole('link', { name: /^\(/ })).toHaveLength(1);
    expect(within(rowFor('Cornerstone')).getByText('No rep')).toBeInTheDocument();
  });

  it('filters by rep name or email', async () => {
    await renderAndSettle(<MemoryRouter><VenueList /></MemoryRouter>);
    const search = screen.getByRole('textbox', { name: 'Search venues' });

    fireEvent.change(search, { target: { value: 'ben@' } });
    expect(screen.getByText('The Fox Theater')).toBeInTheDocument();
    expect(screen.queryByText('Cornerstone')).not.toBeInTheDocument();

    fireEvent.change(search, { target: { value: 'nobody' } });
    expect(screen.getByText('No venues match your search.')).toBeInTheDocument();
  });

  it("links each venue's name to the shows page filtered to that venue", async () => {
    await renderAndSettle(<MemoryRouter><VenueList /></MemoryRouter>);

    expect(screen.getByRole('link', { name: 'The Fox Theater' })).toHaveAttribute(
      'href',
      '/staff/shows?venue=1',
    );
  });

  it('keeps the search after opening a venue\'s shows and going back', async () => {
    const ShowsPage = () => {
      const navigate = useNavigate();
      return <button onClick={() => navigate(-1)}>Back</button>;
    };
    await renderAndSettle(
      <MemoryRouter initialEntries={['/staff/venues']}>
        <Routes>
          <Route path="/staff/venues" element={<VenueList />} />
          <Route path="/staff/shows" element={<ShowsPage />} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByRole('textbox', { name: 'Search venues' }), {
      target: { value: 'fox' },
    });

    fireEvent.click(screen.getByRole('link', { name: 'The Fox Theater' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Back' }));

    expect(await screen.findByRole('textbox', { name: 'Search venues' })).toHaveValue('fox');
    expect(screen.queryByText('Cornerstone')).not.toBeInTheDocument();
  });
});
