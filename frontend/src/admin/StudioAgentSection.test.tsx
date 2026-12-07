import { describe, expect, it, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderAndSettle } from '../test/render';
import { adminAPI } from './api';
import StudioAgentSection from './StudioAgentSection';

vi.mock('./api', () => ({ adminAPI: { getStudioAgentStatus: vi.fn() } }));

describe('StudioAgentSection', () => {
  it('shows a problem and that the agent needs updating', async () => {
    vi.mocked(adminAPI.getStudioAgentStatus).mockResolvedValue({
      state: 'modem_disconnected',
      state_label: "A phone line's modem is disconnected",
      detail: 'Line 2 modem disconnected',
      since: '2026-12-07T20:00:00Z',
      last_report_at: '2026-12-07T20:30:00Z',
      agent_version: '0.1.0',
      expected_version: '0.2.0',
      update_available: true,
    });
    await renderAndSettle(<StudioAgentSection />);
    expect(
      screen.getByText(/A phone line's modem is disconnected: Line 2 modem disconnected, since Dec 7, 2026, 12:00 PM/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Studio agent 0.1.0 installed, 0.2.0 available/)).toBeInTheDocument();
  });

  it('says when no DJ page has reported', async () => {
    vi.mocked(adminAPI.getStudioAgentStatus).mockResolvedValue({
      state: null,
      state_label: null,
      detail: null,
      since: null,
      last_report_at: null,
      agent_version: null,
      expected_version: '0.1.0',
      update_available: false,
    });
    await renderAndSettle(<StudioAgentSection />);
    expect(screen.getByText('No DJ page in the studio has reported yet.')).toBeInTheDocument();
  });
});
