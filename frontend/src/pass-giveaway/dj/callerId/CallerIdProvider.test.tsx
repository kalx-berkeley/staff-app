import { beforeEach, describe, expect, it, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderAndSettle } from '../../../test/render';
import { onAirAPI } from '../../api';
import CallerIdProvider from './CallerIdProvider';
import { useCallerId } from './callerIdContext';
import { agentCall, fakeAgent } from './testAgent';

vi.mock('../../api', () => ({
  onAirAPI: { callerLookup: vi.fn() },
}));

const Calls = () => {
  const { connected, calls } = useCallerId();
  return (
    <div>
      <p>{connected ? 'connected' : 'not connected'}</p>
      <ul>
        {calls.map((c) => (
          <li key={c.id}>
            {c.id} {c.number_status} {c.phone ?? '-'} {c.staff ? c.staff.map((s) => s.name).join('+') || 'not staff' : 'unknown'}
          </li>
        ))}
      </ul>
    </div>
  );
};

describe('CallerIdProvider', () => {
  beforeEach(() => {
    vi.mocked(onAirAPI.callerLookup).mockReset();
    vi.mocked(onAirAPI.callerLookup).mockResolvedValue({ staff: [] });
  });

  it('does not connect outside the DJ studio', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled={false} connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    expect(agent.isOpen).toBe(false);
    expect(screen.getByText('not connected')).toBeInTheDocument();
  });

  it('shows recent calls newest first and updates them by ID', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    expect(screen.getByText('not connected')).toBeInTheDocument();

    const older = agentCall({ id: 'a', started_at: '2026-12-07T20:00:00Z', ended_at: new Date().toISOString(), number: '5105551234' });
    await agent.hello([older]);
    expect(screen.getByText('connected')).toBeInTheDocument();

    await agent.call(agentCall({ id: 'b', started_at: new Date().toISOString(), number: '', number_status: 'pending' }));
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'b pending - unknown',
      'a known 5105551234 not staff',
    ]);

    vi.mocked(onAirAPI.callerLookup).mockResolvedValue({ staff: [{ name: 'Alex Kim', dj_names: ['DJ Alexa'] }] });
    await agent.call(agentCall({ id: 'b', number: '14155555555' }));
    expect(await screen.findByText('b known 4155555555 Alex Kim')).toBeInTheDocument();
    expect(onAirAPI.callerLookup).toHaveBeenCalledWith('4155555555');
  });

  it('looks each number up once', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    await agent.hello([agentCall({ id: 'a' })]);
    await agent.call(agentCall({ id: 'a', rings: 2 }));
    await agent.call(agentCall({ id: 'b' }));
    expect(await screen.findByText('b known 4155555555 not staff')).toBeInTheDocument();
    expect(onAirAPI.callerLookup).toHaveBeenCalledTimes(1);
  });

  it('treats an agent with another major protocol version as off', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    await agent.hello([agentCall()], '2.0');
    await agent.call(agentCall({ id: 'b' }));
    expect(screen.getByText('not connected')).toBeInTheDocument();
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });

  it('clears calls when the agent goes away, until it says hello again', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    await agent.hello([agentCall()]);
    await agent.drop();
    expect(screen.getByText('not connected')).toBeInTheDocument();
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });
});
