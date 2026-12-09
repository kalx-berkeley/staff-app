import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, waitFor, within, cleanup, fireEvent } from '@testing-library/react';
import App from '../App';
import { renderWithAuth } from '../test/render';
import { directoryAPI } from './api';
import { usersAPI } from '../common/api';
import type { DirectoryEntry } from './types';
import type { UserResponse } from '../common/types';

vi.mock('../common/api', () => ({
  AUTH_DIAG_KEY: 'kalx_auth_diag',
  // pass-giveaway/api.ts adds an interceptor to the client when it's imported
  default: { interceptors: { request: { use: vi.fn() } } },
  usersAPI: { getMe: vi.fn() },
  handleAPIError: vi.fn(),
}));

vi.mock('./api', () => ({
  directoryAPI: {
    list: vi.fn(),
    photoUrl: vi.fn(() => null),
  },
}));

const entry = (overrides: Partial<DirectoryEntry>): DirectoryEntry => ({
  id: 0,
  name: '',
  pronouns: null,
  email: '',
  phone: '',
  dj_name: null,
  dj_personas: [],
  departments: [],
  lifecycle: 'Staffer',
  statuses: [],
  titles_and_roles: null,
  photo_version: null,
  on_leave: false,
  loa_start: null,
  loa_end: null,
  dj_quiz_years: [],
  ...overrides,
});

const ENTRIES: DirectoryEntry[] = [
  entry({
    id: 1,
    name: 'Amy Adams',
    email: 'amy@example.com',
    phone: '510-555-0001',
    departments: ['Music'],
  }),
  entry({
    id: 2,
    name: 'Bea Brown',
    pronouns: 'she/her',
    email: 'bea@example.com',
    phone: '(510) 642-1111',
    dj_name: 'DJ Bea, Bea, Esq.',
    dj_personas: [
      { id: 42, name: 'DJ Bea' },
      { id: 43, name: 'Bea, Esq.' },
    ],
    departments: ['News'],
    lifecycle: 'Staffer',
    statuses: ['Paid Staff', 'Sublist DJ'],
    titles_and_roles: 'News Director\nOffice hours: Tue 2-4',
  }),
  entry({
    id: 3,
    name: 'Cal Chen',
    email: 'cal@example.com',
    phone: '510-555-0003',
    departments: ['Music', 'News'],
    dj_name: 'DJ Cal',
    dj_personas: [{ id: 7, name: 'DJ Cal' }],
    lifecycle: 'Staffer',
    statuses: ['Sublist DJ'],
    on_leave: true,
    loa_start: '2030-03-01',
    loa_end: '2030-06-01',
  }),
];

const staffUser: UserResponse = {
  email: 'amy@example.com',
  role: 'staff',
  is_dj_network: false,
  is_station_office_network: false,
  directory_enabled: true,
  profile: { id: 1, name: 'Amy Adams', phone: '510-555-0001', dj_name: null, is_sublist_dj: false },
};

const renderDirectory = async (path = '/directory') => {
  window.history.pushState({}, '', path);
  vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
  vi.mocked(directoryAPI.list).mockResolvedValue(ENTRIES);
  await renderWithAuth(<App />);
  await screen.findByRole('table');
};

const names = () =>
  within(screen.getByRole('table'))
    .queryAllByRole('link')
    .filter((link) => link.classList.contains('directory-name'))
    .map((link) => link.textContent);

describe('DirectoryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it('lists every staff member sorted by name, with contact links', async () => {
    await renderDirectory();

    expect(names()).toEqual(['Amy Adams', 'Bea Brown', 'Cal Chen']);
    expect(screen.getByRole('status')).toHaveTextContent('3 staff');
    expect(screen.getByRole('link', { name: 'bea@example.com' })).toHaveAttribute(
      'href',
      'mailto:bea@example.com',
    );
    expect(screen.getByRole('link', { name: '(510) 642-1111' })).toHaveAttribute(
      'href',
      'tel:(510) 642-1111',
    );
    expect(screen.getByRole('link', { name: 'DJ Bea' })).toHaveAttribute(
      'href',
      'https://spinitron.com/KALX/dj/42/',
    );
    expect(screen.getByRole('link', { name: 'Bea, Esq.' })).toHaveAttribute(
      'href',
      'https://spinitron.com/KALX/dj/43/',
    );
    expect(document.title).toBe('KALX Staff Directory');
  });

  it('puts the cursor in the search box on arrival', async () => {
    await renderDirectory();

    expect(screen.getByRole('searchbox', { name: /search the staff directory/i })).toHaveFocus();
  });

  it('focuses the detail panel, not the search box, when arriving at a staff member', async () => {
    await renderDirectory('/directory/2');

    const panel = await screen.findByRole('dialog', { name: /Bea Brown/ });
    expect(panel).toContainElement(document.activeElement as HTMLElement);
  });

  it('searches, including by phone digits and titles, and keeps the query in the URL', async () => {
    await renderDirectory();
    const search = screen.getByRole('searchbox', { name: /search the staff directory/i });

    fireEvent.change(search, { target: { value: '642 1111' } });
    await waitFor(() => expect(names()).toEqual(['Bea Brown']));
    expect(window.location.search).toBe('?q=642+1111');

    fireEvent.change(search, { target: { value: 'office hours' } });
    await waitFor(() => expect(names()).toEqual(['Bea Brown']));
    expect(screen.getByRole('status')).toHaveTextContent('1 of 3 staff');
  });

  it('filters by department from the URL and the filter menu', async () => {
    await renderDirectory('/directory?dept=News');

    expect(names()).toEqual(['Bea Brown', 'Cal Chen']);

    fireEvent.click(screen.getByRole('checkbox', { name: 'Music' }));
    await waitFor(() => expect(names()).toEqual(['Amy Adams', 'Bea Brown', 'Cal Chen']));
    expect(new URLSearchParams(window.location.search).getAll('dept')).toEqual(['News', 'Music']);

    fireEvent.click(screen.getByRole('button', { name: 'Clear all' }));
    await waitFor(() => expect(window.location.search).toBe(''));
  });

  it('filters by status', async () => {
    await renderDirectory('/directory?status=Paid+Staff');

    expect(names()).toEqual(['Bea Brown']);
  });

  it('filters on a department or status tag when it is clicked', async () => {
    await renderDirectory('/directory?q=b&status=Staffer');
    const row = screen.getByRole('link', { name: 'Bea Brown' }).closest('tr')!;

    const newsTag = within(row).getByRole('link', { name: 'News' });
    expect(newsTag).toHaveAttribute('href', '/directory?q=b&dept=News&status=Staffer');
    fireEvent.click(newsTag);
    await waitFor(() => expect(window.location.search).toBe('?q=b&dept=News&status=Staffer'));
    expect(window.location.pathname).toBe('/directory');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    fireEvent.click(within(row).getByRole('link', { name: 'Paid Staff' }));
    await waitFor(() => expect(window.location.search).toBe('?q=b&dept=News&status=Paid+Staff'));
    expect(names()).toEqual(['Bea Brown']);
  });

  it('sorts by a column header, keeping the sort in the URL', async () => {
    await renderDirectory();

    fireEvent.click(screen.getByRole('button', { name: /^Name/ }));

    await waitFor(() => expect(names()).toEqual(['Cal Chen', 'Bea Brown', 'Amy Adams']));
    expect(window.location.search).toBe('?sort=-name');
    expect(screen.getByRole('columnheader', { name: /^Name/ })).toHaveAttribute(
      'aria-sort',
      'descending',
    );
  });

  it('opens a shareable detail panel with Titles and Roles, and closes it', async () => {
    await renderDirectory('/directory?q=bea');

    fireEvent.click(screen.getByText('she/her'));

    const panel = await screen.findByRole('dialog', { name: /Bea Brown/ });
    expect(window.location.pathname).toBe('/directory/2');
    expect(window.location.search).toBe('?q=bea');
    expect(within(panel).getByText(/Office hours: Tue 2-4/)).toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'DJ Bea' })).toHaveAttribute(
      'href',
      'https://spinitron.com/KALX/dj/42/',
    );
    expect(within(panel).getByRole('link', { name: 'Bea, Esq.' })).toHaveAttribute(
      'href',
      'https://spinitron.com/KALX/dj/43/',
    );
    expect(document.title).toBe('Bea Brown · KALX Staff Directory');

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(window.location.pathname).toBe('/directory');
    expect(window.location.search).toBe('?q=bea');
  });

  it('sets apart staff on leave of absence and shows the dates in their detail panel', async () => {
    await renderDirectory('/directory/3');

    const row = screen.getByRole('link', { name: 'Cal Chen' }).closest('tr')!;
    expect(row).toHaveClass('directory-row-on-leave');
    expect(within(row).getByText('On leave')).toBeInTheDocument();
    const panel = await screen.findByRole('dialog', { name: /Cal Chen/ });
    expect(
      within(panel).getByText('On leave of absence: Mar 1, 2030 – Jun 1, 2030'),
    ).toBeInTheDocument();
    const amyRow = screen.getByRole('link', { name: 'Amy Adams' }).closest('tr')!;
    expect(amyRow).not.toHaveClass('directory-row-on-leave');
  });

  it('shows a leave that has not started yet only in the detail panel', async () => {
    window.history.pushState({}, '', '/directory/1');
    vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
    vi.mocked(directoryAPI.list).mockResolvedValue([
      entry({ id: 1, name: 'Amy Adams', email: 'amy@example.com', loa_start: '2030-03-01' }),
    ]);
    await renderWithAuth(<App />);

    const panel = await screen.findByRole('dialog', { name: /Amy Adams/ });
    expect(
      within(panel).getByText('Leave of absence scheduled: from Mar 1, 2030'),
    ).toBeInTheDocument();
    expect(screen.queryByText('On leave')).not.toBeInTheDocument();
  });

  it('marks Recruits with a badge, and filters to them by status', async () => {
    window.history.pushState({}, '', '/directory/7?status=Recruit');
    vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
    vi.mocked(directoryAPI.list).mockResolvedValue([
      entry({ id: 1, name: 'Amy Adams', email: 'amy@example.com' }),
      entry({ id: 7, name: 'Nia New', email: 'nia@example.com', lifecycle: 'Recruit' }),
    ]);
    await renderWithAuth(<App />);
    await screen.findByRole('table');

    expect(names()).toEqual(['Nia New']);
    const row = screen.getByRole('link', { name: 'Nia New' }).closest('tr')!;
    expect(within(row).getByText('Recruit', { selector: '.recruit-badge' })).toBeInTheDocument();
    const panel = await screen.findByRole('dialog', { name: /Nia New/ });
    expect(within(panel).getByText('Recruit', { selector: '.recruit-badge' })).toBeInTheDocument();
  });

  it('shows the first line of Titles and Roles under the name in the table', async () => {
    await renderDirectory();

    const nameCell = screen.getByRole('link', { name: 'Bea Brown' }).closest('td')!;
    expect(within(nameCell).getByText('News Director')).toBeInTheDocument();
    const row = nameCell.closest('tr')!;
    expect(within(row).queryByText(/Office hours/)).not.toBeInTheDocument();
  });

  it('greys out DJ names of DJs not on the sublist, and explains why in the detail panel', async () => {
    window.history.pushState({}, '', '/directory/4');
    vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
    vi.mocked(directoryAPI.list).mockResolvedValue([
      entry({ id: 4, name: 'Dee Diaz', dj_name: 'DJ Dee', dj_personas: [{ id: 8, name: 'DJ Dee' }] }),
    ]);
    await renderWithAuth(<App />);

    const panel = await screen.findByRole('dialog', { name: /Dee Diaz/ });
    const row = screen.getByRole('link', { name: 'Dee Diaz' }).closest('tr')!;
    expect(within(row).getByText('DJ Dee')).toHaveClass('dj-names-ineligible');
    expect(within(row).queryByRole('link', { name: 'DJ Dee' })).not.toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'DJ Dee' })).toHaveAttribute(
      'href',
      'https://spinitron.com/KALX/dj/8/',
    );
    expect(within(panel).getByText(/not on the DJ sublist/)).toBeInTheDocument();
  });

  it('greys out DJ names of DJs on leave, and explains why in the detail panel', async () => {
    await renderDirectory('/directory/3');

    const panel = await screen.findByRole('dialog', { name: /Cal Chen/ });
    const row = screen.getByRole('link', { name: 'Cal Chen' }).closest('tr')!;
    expect(within(row).getByText('DJ Cal')).toHaveClass('dj-names-ineligible');
    expect(within(row).queryByRole('link', { name: 'DJ Cal' })).not.toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'DJ Cal' })).toBeInTheDocument();
    expect(within(panel).getByText(/on leave of absence from the station/)).toBeInTheDocument();
    expect(within(panel).queryByText(/sublist/)).not.toBeInTheDocument();
  });

  it('treats an "On leave" status like a leave of absence for DJ names', async () => {
    window.history.pushState({}, '', '/directory/5');
    vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
    vi.mocked(directoryAPI.list).mockResolvedValue([
      entry({
        id: 5,
        name: 'Eve Ellis',
        dj_name: 'DJ Eve',
        dj_personas: [{ id: 9, name: 'DJ Eve' }],
        lifecycle: 'Staffer',
        statuses: ['On leave', 'Sublist DJ'],
        loa_start: '2000-01-01',
        loa_end: '2000-02-01',
      }),
    ]);
    await renderWithAuth(<App />);

    const panel = await screen.findByRole('dialog', { name: /Eve Ellis/ });
    const row = screen.getByRole('link', { name: 'Eve Ellis' }).closest('tr')!;
    expect(within(row).getByText('DJ Eve')).toHaveClass('dj-names-ineligible');
    expect(within(row).queryByRole('link', { name: 'DJ Eve' })).not.toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'DJ Eve' })).toBeInTheDocument();
    expect(within(panel).getByText(/on leave of absence from the station/)).toBeInTheDocument();
    expect(
      within(panel).getByText('On leave of absence: Jan 1, 2000 – Feb 1, 2000'),
    ).toBeInTheDocument();
  });

  it('says when an "On leave" status has no leave dates on record', async () => {
    window.history.pushState({}, '', '/directory/5');
    vi.mocked(usersAPI.getMe).mockResolvedValue(staffUser);
    vi.mocked(directoryAPI.list).mockResolvedValue([
      entry({ id: 5, name: 'Eve Ellis', statuses: ['On leave'] }),
    ]);
    await renderWithAuth(<App />);

    const panel = await screen.findByRole('dialog', { name: /Eve Ellis/ });
    expect(
      within(panel).getByText('On leave of absence: dates not on record'),
    ).toBeInTheDocument();
  });

  it('links to your own profile', async () => {
    await renderDirectory('/directory/1');

    const panel = await screen.findByRole('dialog', { name: /Amy Adams/ });
    expect(within(panel).getByText('You')).toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'View my full profile' })).toHaveAttribute(
      'href',
      '/directory/me',
    );
    expect(screen.getByRole('link', { name: 'My profile' })).toHaveAttribute('href', '/directory/me');
  });

  it("doesn't link to other people's profiles, except for site admins", async () => {
    await renderDirectory('/directory/2');
    const panel = await screen.findByRole('dialog', { name: /Bea Brown/ });
    expect(within(panel).queryByRole('link', { name: /full profile/ })).not.toBeInTheDocument();
    expect(within(panel).getByText('None on record')).toBeInTheDocument();
    cleanup();

    window.history.pushState({}, '', '/directory/2');
    vi.mocked(usersAPI.getMe).mockResolvedValue({ ...staffUser, is_site_admin: true });
    vi.mocked(directoryAPI.list).mockResolvedValue(ENTRIES);
    await renderWithAuth(<App />);
    const adminPanel = await screen.findByRole('dialog', { name: /Bea Brown/ });
    expect(within(adminPanel).getByRole('link', { name: 'View full profile' })).toHaveAttribute(
      'href',
      '/directory/2/profile',
    );
  });

  it('says so when a linked person is not in the directory', async () => {
    await renderDirectory('/directory/99');

    expect(await screen.findByRole('dialog')).toHaveTextContent("isn't in the staff directory");
  });
});
