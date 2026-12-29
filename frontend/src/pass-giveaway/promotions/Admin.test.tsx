import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderAndSettle } from '../../test/render';
import Admin from './Admin';

vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({ user: { is_staging: true } }),
}));

vi.mock('../api', () => ({
  adminAPI: {
    getAutoCloseSchedules: vi.fn(() => Promise.resolve([])),
    getLotterySchedules: vi.fn(() => Promise.resolve([])),
    getSeedStatus: vi.fn(() => Promise.resolve({ seeded: false })),
  },
  showsAPI: { listDeleted: vi.fn(() => Promise.resolve([])) },
  venuesAPI: { listDeleted: vi.fn(() => Promise.resolve([])) },
}));

// These sections fetch their own data and have their own tests
vi.mock('./GiveawayCreditSection', () => ({ default: () => null }));
vi.mock('./LinkedCallersSection', () => ({ default: () => null }));
vi.mock('./ProhibitedCallersSection', () => ({ default: () => null }));

const renderAdmin = (hash = '') =>
  renderAndSettle(
    <MemoryRouter initialEntries={[`/promotions/admin${hash}`]}>
      <Admin />
    </MemoryRouter>,
  );

describe('Admin section links', () => {
  const scrollIntoView = vi.fn();

  beforeEach(() => {
    scrollIntoView.mockClear();
    Element.prototype.scrollIntoView = scrollIntoView;
  });

  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView;
  });

  it.each([
    ['Station IDs', 'station-ids'],
    ['Auto-close Schedules', 'auto-close-schedules'],
    ['Lottery Schedules', 'lottery-schedules'],
    ['Seed Test Data', 'seed-test-data'],
    ['Deleted Shows', 'deleted-shows'],
    ['Deleted Venues', 'deleted-venues'],
  ])('links to %s', async (title, anchor) => {
    await renderAdmin();
    const link = screen.getByRole('link', { name: `Link to "${title}" (copies the link)` });
    expect(link).toHaveAttribute('href', `#${anchor}`);
    expect(link.closest('section')).toHaveAttribute('id', anchor);
  });

  it("copies the section's full URL", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    await renderAdmin();
    fireEvent.click(screen.getByRole('link', { name: 'Link to "Deleted Shows" (copies the link)' }));
    const { origin, pathname } = window.location;
    expect(writeText).toHaveBeenCalledWith(`${origin}${pathname}#deleted-shows`);
    expect(await screen.findByText('Link copied')).toBeInTheDocument();
  });

  it('scrolls to the section in the URL', async () => {
    await renderAdmin('#deleted-venues');
    expect(scrollIntoView).toHaveBeenCalled();
    expect(scrollIntoView.mock.contexts[0]).toHaveAttribute('id', 'deleted-venues');
  });

  it("doesn't scroll without a section in the URL", async () => {
    await renderAdmin();
    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});
