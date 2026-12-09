import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderAndSettle } from '../../test/render';
import DJLayout from './DJLayout';
import { onAirAPI, prohibitedCallersAPI } from '../api';

const auth = vi.hoisted(() => ({ user: null as Record<string, unknown> | null }));

vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({ user: auth.user, loading: false, error: null, refetchUser: vi.fn() }),
}));

vi.mock('../components', () => ({
  AppNav: () => null,
  BuildInfo: () => null,
  ViewBadge: () => null,
}));

vi.mock('../api', () => ({
  onAirAPI: {
    getCurrent: vi.fn(),
    getSpinMatches: vi.fn(),
    getStationIdMatches: vi.fn(),
  },
  prohibitedCallersAPI: { list: vi.fn().mockResolvedValue([]) },
  callerIdAPI: { reportStatus: vi.fn().mockResolvedValue(undefined), reportCall: vi.fn().mockResolvedValue(undefined) },
}));

const guest = (network: 'dj' | 'station_office') => ({
  email: null,
  role: 'dj',
  is_dj_network: network === 'dj',
  is_station_office_network: network === 'station_office',
  caller_id_enabled: true,
});

const renderAt = (path: string) =>
  renderAndSettle(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/dj" element={<DJLayout />}>
          <Route path="winner-search" element={<p>The winner search page</p>} />
          <Route path="shows" element={<p>Shows</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );

describe('DJLayout', () => {
  beforeEach(() => {
    vi.mocked(onAirAPI.getCurrent).mockReset().mockResolvedValue({
      current: null,
      next: null,
      current_title: null,
      current_ends_at: null,
      next_starts_at: null,
      can_switch_early: false,
    } as never);
    vi.mocked(onAirAPI.getSpinMatches).mockReset().mockResolvedValue([]);
    vi.mocked(onAirAPI.getStationIdMatches).mockReset().mockResolvedValue([]);
    vi.mocked(prohibitedCallersAPI.list).mockClear();
  });

  it("doesn't ask who's on air for a station office guest, whom it would refuse", async () => {
    auth.user = guest('station_office');
    await renderAt('/dj/winner-search');
    expect(screen.getByText('The winner search page')).toBeInTheDocument();
    expect(onAirAPI.getCurrent).not.toHaveBeenCalled();
    expect(onAirAPI.getSpinMatches).not.toHaveBeenCalled();
    expect(screen.queryByRole('region', { name: 'On air' })).not.toBeInTheDocument();
  });

  it("asks who's on air and for spin matches in the DJ studio", async () => {
    auth.user = guest('dj');
    await renderAt('/dj/shows');
    expect(onAirAPI.getCurrent).toHaveBeenCalled();
    expect(onAirAPI.getSpinMatches).toHaveBeenCalled();
  });

  it('asks for promotions staff in the station office', async () => {
    auth.user = { ...guest('station_office'), email: 'rep@kalx.berkeley.edu', role: 'promotions' };
    await renderAt('/dj/winner-search');
    expect(onAirAPI.getCurrent).toHaveBeenCalled();
  });

  // Caller ID is on when the page loads the abusive callers list ahead
  describe('caller ID', () => {
    it('is on in the DJ studio', async () => {
      auth.user = guest('dj');
      await renderAt('/dj/shows');
      expect(prohibitedCallersAPI.list).toHaveBeenCalled();
    });

    it('is on for a site admin impersonating the studio on staging', async () => {
      auth.user = { ...guest('dj'), is_impersonating_dj_network: true, is_staging: true };
      await renderAt('/dj/shows');
      expect(prohibitedCallersAPI.list).toHaveBeenCalled();
    });

    it('is off when impersonating the studio anywhere but staging', async () => {
      auth.user = { ...guest('dj'), is_impersonating_dj_network: true, is_staging: false };
      await renderAt('/dj/shows');
      expect(prohibitedCallersAPI.list).not.toHaveBeenCalled();
    });

    it('is off until CALLER_ID_ENABLED is on', async () => {
      auth.user = { ...guest('dj'), caller_id_enabled: false };
      await renderAt('/dj/shows');
      expect(prohibitedCallersAPI.list).not.toHaveBeenCalled();
    });

    it('is off in the station office', async () => {
      auth.user = guest('station_office');
      await renderAt('/dj/winner-search');
      expect(prohibitedCallersAPI.list).not.toHaveBeenCalled();
    });
  });
});
