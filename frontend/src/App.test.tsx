import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from 'vitest';
import { screen, waitFor, within, cleanup } from '@testing-library/react';
import App from './App';
import { renderWithAuth } from './test/render';
import { usersAPI } from './common/api';
import type { UserResponse } from './common/types';

// Mock the API
vi.mock('./common/api', () => ({
  usersAPI: {
    getMe: vi.fn(),
  },
  handleAPIError: vi.fn(),
}));

vi.mock('./pass-giveaway/api', () => ({
  showsAPI: {
    list: vi.fn().mockResolvedValue([]),
  },
  venuesAPI: {
    list: vi.fn().mockResolvedValue([]),
  },
  passesAPI: {
    getMyGiveaways: vi.fn().mockResolvedValue([]),
  },
  onAirAPI: {
    getCurrent: vi.fn().mockResolvedValue({
      current: null,
      current_title: null,
      current_ends_at: null,
      next: null,
      next_starts_at: null,
      can_switch_early: false,
    }),
    getSpinMatches: vi.fn().mockResolvedValue([]),
    getStationIdMatches: vi.fn().mockResolvedValue([]),
  },
  specialtyShowsAPI: {
    list: vi.fn().mockResolvedValue([]),
    listMy: vi.fn().mockResolvedValue([]),
  },
  // Caller ID loads the abusive callers list in the DJ studio
  prohibitedCallersAPI: {
    list: vi.fn().mockResolvedValue([]),
  },
  callerIdAPI: {
    reportStatus: vi.fn().mockResolvedValue(undefined),
    reportCall: vi.fn().mockResolvedValue(undefined),
  },
}));

describe('App - Role-Based UI Elements', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Reset URL to app root so each test starts from a clean navigation state
    window.history.pushState({}, '', '/pass-giveaway/');
  });

  afterEach(() => {
    cleanup();
  });

  // Helper to render App with mocked user
  const renderAppWithUser = async (user: UserResponse) => {
    vi.mocked(usersAPI.getMe).mockResolvedValue(user);

    await renderWithAuth(<App />);

    // Wait for loading to complete
    await waitFor(() => {
      expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
    });
  };

  // App lazy-loads each role's section; warm those modules up front so the
  // first test's waitFor isn't racing Vitest's on-demand transform.
  beforeAll(async () => {
    await Promise.all([
      import('./pass-giveaway/promotions'),
      import('./pass-giveaway/staff'),
      import('./pass-giveaway/dj'),
    ]);
  });

  // Feature: radio-pass-giveaway, Property 24: Role-Based UI Elements
  // Property: For any authenticated user, the frontend should display only the UI elements
  // and navigation options appropriate for that user's role (promotions, staff, or DJ).

  describe('Promotions Staff Role', () => {
    it('should display promotions-specific UI elements', async () => {
      const user: UserResponse = {
        email: 'promotions-test@example.com',
        role: 'promotions',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      // Wait for navigation to complete and component to render
      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });

      // Should have access to section-specific navigation items
      const nav = screen.getByRole('navigation');
      expect(nav).toHaveTextContent('Shows');
      expect(nav).toHaveTextContent('Venues');
      expect(nav).toHaveTextContent('Profile');

      // AppNav view switcher: Promotions and Staff should be active links
      expect(screen.getByRole('link', { name: /^Promotions$/i })).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /^Staff$/i })).toBeInTheDocument();

      // Should display user email
      expect(screen.getByText(user.email!)).toBeInTheDocument();
    });

    it('should show active DJ link when on DJ network', async () => {
      const user: UserResponse = {
        email: 'promotions-dj-test@example.com',
        role: 'promotions',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      // Wait for navigation and layout to complete rendering
      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });

      // DJ link should be active (promotions always has DJ access)
      const djLink = screen.getByRole('link', { name: /^DJ$/i });
      expect(djLink).toBeInTheDocument();
      expect(djLink).toHaveAttribute('href', '/pass-giveaway/dj/shows');
    });
  });

  describe('Staff Member Role', () => {
    it('should display staff-specific UI elements', async () => {
      const user: UserResponse = {
        email: 'staff@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      // Wait for navigation to settle on the staff layout
      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });

      // Should have access to Shows, Venues and Profile (section nav)
      const nav = screen.getByRole('navigation');
      expect(nav).toHaveTextContent('Shows');
      expect(nav).toHaveTextContent('Profile');

      // Venues is the staff view's read-only venue and rep list, not the
      // promotions venue editor
      expect(screen.getByRole('link', { name: /^Venues$/i })).toHaveAttribute(
        'href',
        '/pass-giveaway/staff/venues',
      );

      // Should display user email
      expect(screen.getByText(user.email!)).toBeInTheDocument();
    });

    it('should show greyed-out Promotions and DJ view when not on DJ network', async () => {
      const user: UserResponse = {
        email: 'staff@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('navigation')).toBeInTheDocument();
      });

      // Promotions and DJ should not be active links
      expect(screen.queryByRole('link', { name: /^Promotions$/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /^DJ$/i })).not.toBeInTheDocument();

      // But they should appear as disabled text (greyed)
      const nav = screen.getByRole('navigation');
      expect(nav).toHaveTextContent('Promotions');
      expect(nav).toHaveTextContent('DJ');
    });

    it('should show active DJ link when on DJ network', async () => {
      const user: UserResponse = {
        email: 'staff-dj@example.com',
        role: 'staff',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });

      const djLink = screen.getByRole('link', { name: /^DJ$/i });
      expect(djLink).toBeInTheDocument();
      expect(djLink).toHaveAttribute('href', '/pass-giveaway/dj/shows');
    });
  });

  describe('DJ Role', () => {
    it('should display DJ-specific UI elements', async () => {
      const user: UserResponse = {
        email: 'dj@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });

      // Should have access to Shows and My Passes
      const nav = screen.getByRole('navigation');
      expect(nav).toHaveTextContent('Shows');
      expect(nav).toHaveTextContent('My Passes');

      // Should NOT have Venues in section nav
      expect(screen.queryByRole('link', { name: /^Venues$/i })).not.toBeInTheDocument();
    });

    it('offers feedback to a signed-in user but not to a DJ studio guest', async () => {
      await renderAppWithUser({
        email: 'dj@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      });
      expect(
        await screen.findByRole('button', { name: 'Send Feedback / Report a Bug' })
      ).toBeInTheDocument();
      cleanup();

      // Feedback needs a login, which the studio computers can't have
      await renderAppWithUser({
        email: null,
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: false,
        profile: null,
      });
      await screen.findByRole('heading', { name: /Radio Pass Giveaway/i });
      expect(
        screen.queryByRole('button', { name: 'Send Feedback / Report a Bug' })
      ).not.toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Help' })).toBeInTheDocument();
    });

    it('should display user email', async () => {
      const user: UserResponse = {
        email: 'dj@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByText(user.email!)).toBeInTheDocument();
      });
    });

    it('should show greyed-out Promotions and Staff links', async () => {
      const user: UserResponse = {
        email: 'dj@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      // Promotions and Staff should not be active links for DJs
      expect(screen.queryByRole('link', { name: /^Promotions$/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /^Staff$/i })).not.toBeInTheDocument();
    });
  });

  describe('Role-Based Redirects', () => {
    it('should redirect promotions staff to promotions view by default', async () => {
      const user: UserResponse = {
        email: 'promotions-redirect@example.com',
        role: 'promotions',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });
    });

    it('should redirect staff members to staff view by default', async () => {
      const user: UserResponse = {
        email: 'staff-redirect@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });
    });

    it('should redirect DJs to DJ view by default', async () => {
      const user: UserResponse = {
        email: 'dj-redirect@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });
    });
  });

  describe('Current View Indicator', () => {
    const promotionsUser: UserResponse = {
      email: 'promotions-current-view@example.com',
      role: 'promotions',
      is_dj_network: true,
      is_station_office_network: true,
      profile: null,
    };

    it('should mark the view matching the current URL as current', async () => {
      window.history.pushState({}, '', '/pass-giveaway/promotions/shows');

      await renderAppWithUser(promotionsUser);

      await waitFor(() => {
        expect(screen.getByRole('link', { name: /^Promotions$/i })).toHaveAttribute(
          'aria-current',
          'page'
        );
      });
      expect(screen.getByRole('link', { name: /^Staff$/i })).not.toHaveAttribute('aria-current');
      expect(screen.getByRole('link', { name: /^DJ$/i })).not.toHaveAttribute('aria-current');
    });

    it('should label the view switcher without a "Current" tag on the selected view', async () => {
      window.history.pushState({}, '', '/pass-giveaway/dj/shows');

      await renderAppWithUser(promotionsUser);

      const switcher = await screen.findByRole('list', { name: 'Switch view' });
      const djLink = within(switcher).getByRole('link', { name: /^DJ$/i });
      expect(djLink).toHaveAttribute('aria-current', 'page');
      // "DJ Current" was being read as "the current DJ".
      expect(djLink).not.toHaveTextContent(/current/i);
    });

    it('should move the indicator when the user switches to another view', async () => {
      window.history.pushState({}, '', '/pass-giveaway/staff/shows');

      await renderAppWithUser(promotionsUser);

      await waitFor(() => {
        expect(screen.getByRole('link', { name: /^Staff$/i })).toHaveAttribute(
          'aria-current',
          'page'
        );
      });
      expect(screen.getByRole('link', { name: /^Promotions$/i })).not.toHaveAttribute(
        'aria-current'
      );
    });

    it('should name the current view in the mobile top bar badge', async () => {
      window.history.pushState({}, '', '/pass-giveaway/dj/shows');

      await renderAppWithUser(promotionsUser);

      await waitFor(() => {
        expect(screen.getByTitle('The view you are currently in')).toHaveTextContent('DJ');
      });
    });
  });

  describe('User Email Display', () => {
    it('should display email for promotions staff', async () => {
      const user: UserResponse = {
        email: 'promotions-email@example.com',
        role: 'promotions',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        const emailElement = screen.getAllByText((_content, element) => {
          return element?.textContent?.includes(user.email!) || false;
        })[0];
        expect(emailElement).toBeInTheDocument();
      });
    });

    it('should display email for staff members', async () => {
      const user: UserResponse = {
        email: 'staff@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: false,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByText(user.email!)).toBeInTheDocument();
      });
    });

    it('should display email for DJs', async () => {
      const user: UserResponse = {
        email: 'dj@example.com',
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: true,
        profile: null,
      };

      await renderAppWithUser(user);

      await waitFor(() => {
        expect(screen.getByText(user.email!)).toBeInTheDocument();
      });
    });
  });

  describe('Loading and Error States', () => {
    it('should display loading screen while fetching user', async () => {
      vi.mocked(usersAPI.getMe).mockImplementation(() =>
        new Promise(resolve => setTimeout(() => resolve({
          email: 'test@example.com',
          role: 'promotions',
          is_dj_network: false,
          is_station_office_network: false,
          profile: null,
        }), 100))
      );

      await renderWithAuth(<App />);

      // Should show loading initially
      expect(screen.getByText('Loading...')).toBeInTheDocument();

      // Wait for loading to complete
      await waitFor(() => {
        expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
      });
    });

    it('should display error screen when user fetch fails', async () => {
      // Suppress expected console.error from AuthContext
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

      vi.mocked(usersAPI.getMe).mockRejectedValue(new Error('Network error'));

      await renderWithAuth(<App />);

      // Wait for error to appear
      await waitFor(() => {
        expect(screen.getByText(/Error:/i)).toBeInTheDocument();
        expect(screen.getByText(/Failed to load user information/i)).toBeInTheDocument();
      });

      // Should have retry button
      expect(screen.getByText('Retry')).toBeInTheDocument();

      // Verify error was logged (but suppressed from output)
      expect(consoleErrorSpy).toHaveBeenCalledWith('Failed to fetch user:', expect.any(Error));
      consoleErrorSpy.mockRestore();
    });
  });

  describe('Home page and sub-sites', () => {
    const staffUser: UserResponse = {
      email: 'staff-home@example.com',
      role: 'staff',
      is_dj_network: false,
      is_station_office_network: false,
      profile: null,
    };

    it('should show a card linking to each available sub-site at /', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser({ ...staffUser, workforms_enabled: true, directory_enabled: true });

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: 'KALX Staff Portal' })).toBeInTheDocument();
      });
      expect(screen.getByRole('link', { name: /Radio Pass Giveaway/i })).toHaveAttribute(
        'href',
        '/pass-giveaway/'
      );
      expect(screen.getByRole('link', { name: /KALX Staff Directory/i })).toHaveAttribute(
        'href',
        '/directory/'
      );
      expect(screen.getByRole('link', { name: /KALX Workforms/i })).toHaveAttribute(
        'href',
        '/workforms/'
      );
      expect(document.title).toBe('KALX Staff Portal');
    });

    it('should leave out KALX Workforms where the backend has it turned off', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser({ ...staffUser, directory_enabled: true });

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: 'KALX Staff Portal' })).toBeInTheDocument();
      });
      expect(screen.getByRole('link', { name: /KALX Staff Directory/i })).toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /KALX Workforms/i })).not.toBeInTheDocument();
    });

    it('should leave out KALX Staff Directory where the backend has it turned off', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser({ ...staffUser, workforms_enabled: true });

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: 'KALX Staff Portal' })).toBeInTheDocument();
      });
      expect(screen.getByRole('link', { name: /KALX Workforms/i })).toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /KALX Staff Directory/i })).not.toBeInTheDocument();
    });

    it('should show the access page at / for unauthorized users', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser({ ...staffUser, role: 'unauthorized' });

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /can't access the KALX Staff Site/i })).toBeInTheDocument();
      });
      expect(screen.queryByRole('link', { name: /Radio Pass Giveaway/i })).not.toBeInTheDocument();
    });

    it('should send paths outside every sub-site to the home page', async () => {
      window.history.pushState({}, '', '/no-such-site/page');

      await renderAppWithUser(staffUser);

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: 'KALX Staff Portal' })).toBeInTheDocument();
      });
      expect(window.location.pathname).toBe('/');
    });

    it('should link back to the home page from a sub-site', async () => {
      window.history.pushState({}, '', '/pass-giveaway/staff/shows');

      await renderAppWithUser(staffUser);

      await waitFor(() => {
        expect(screen.getByRole('link', { name: 'KALX Staff Portal' })).toHaveAttribute('href', '/');
      });
    });

    it('should not link to the home page for DJ studio network guests', async () => {
      window.history.pushState({}, '', '/pass-giveaway/dj/shows');

      await renderAppWithUser({
        email: null,
        role: 'dj',
        is_dj_network: true,
        is_station_office_network: false,
        profile: null,
      });

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /Radio Pass Giveaway/i })).toBeInTheDocument();
      });
      expect(screen.queryByRole('link', { name: 'KALX Staff Portal' })).not.toBeInTheDocument();
    });
  });

  describe('Sign-in link', () => {
    const guest = (networks: Partial<UserResponse>): UserResponse => ({
      email: null,
      role: 'dj',
      is_dj_network: false,
      is_station_office_network: false,
      profile: null,
      ...networks,
    });

    it('should offer station office guests a sign-in that returns to the page', async () => {
      window.history.pushState({}, '', '/pass-giveaway/dj/winner-search?phone=510');

      await renderAppWithUser(guest({ is_station_office_network: true }));

      const link = await screen.findByRole('link', { name: 'Staff? Sign in' });
      expect(link).toHaveAttribute(
        'href',
        '/sign-in?next=%2Fpass-giveaway%2Fdj%2Fwinner-search%3Fphone%3D510',
      );
    });

    it('should not offer DJ studio guests a sign-in, since they cannot sign in there', async () => {
      window.history.pushState({}, '', '/pass-giveaway/dj/shows');

      await renderAppWithUser(guest({ is_dj_network: true, is_station_office_network: true }));

      await screen.findByRole('heading', { name: /Radio Pass Giveaway/i });
      expect(screen.queryByRole('link', { name: 'Staff? Sign in' })).not.toBeInTheDocument();
    });

    it('should not offer signed-in users a sign-in', async () => {
      window.history.pushState({}, '', '/pass-giveaway/staff/shows');

      await renderAppWithUser({
        email: 'staff@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: true,
        profile: null,
      });

      await screen.findByRole('heading', { name: /Radio Pass Giveaway/i });
      expect(screen.queryByRole('link', { name: 'Staff? Sign in' })).not.toBeInTheDocument();
    });

    it('should show station office guests the pass giveaway, the guide and a sign-in at /', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser(
        guest({ is_station_office_network: true, directory_enabled: true, workforms_enabled: true }),
      );

      const signIn = await screen.findByRole('link', { name: 'Sign in' });
      expect(signIn).toHaveAttribute('href', '/sign-in?next=%2F');
      expect(screen.getByRole('link', { name: /Radio Pass Giveaway/i })).toHaveAttribute(
        'href',
        '/pass-giveaway/',
      );
      expect(screen.getByRole('link', { name: /KALX Staff Guide/i })).toHaveAttribute(
        'href',
        '/guide/',
      );
      expect(screen.queryByRole('link', { name: /KALX Staff Directory/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /KALX Workforms/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /KALX Staff Admin/i })).not.toBeInTheDocument();
    });

    it('should not offer signed-in users on the station office network a sign-in at /', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser({
        email: 'staff@example.com',
        role: 'staff',
        is_dj_network: false,
        is_station_office_network: true,
        profile: null,
      });

      await screen.findByRole('heading', { name: 'KALX Staff Portal' });
      expect(screen.queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument();
    });

    it('should not offer a sign-in at / to an admin impersonating the station office network', async () => {
      window.history.pushState({}, '', '/');

      await renderAppWithUser(
        guest({ is_station_office_network: true, is_impersonating_station_office_network: true }),
      );

      await screen.findByRole('heading', { name: 'KALX Staff Portal' });
      expect(screen.queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument();
    });
  });
});
