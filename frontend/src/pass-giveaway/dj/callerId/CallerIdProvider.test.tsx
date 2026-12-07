import { beforeEach, describe, expect, it, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderAndSettle } from '../../../test/render';
import { onAirAPI, prohibitedCallersAPI } from '../../api';
import CallerIdProvider from './CallerIdProvider';
import { useCallerId } from './callerIdContext';
import { agentCall, fakeAgent, prohibitedEntry } from './testAgent';

vi.mock('../../api', () => ({
  onAirAPI: { callerLookup: vi.fn() },
  prohibitedCallersAPI: { list: vi.fn() },
  callerIdAPI: { reportStatus: vi.fn().mockResolvedValue(undefined), reportCall: vi.fn().mockResolvedValue(undefined) },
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
            {c.prohibited ? ' prohibited' : ''}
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
    vi.mocked(prohibitedCallersAPI.list).mockReset();
    vi.mocked(prohibitedCallersAPI.list).mockResolvedValue([]);
  });

  it('marks calls from prohibited numbers, from the list loaded ahead', async () => {
    vi.mocked(prohibitedCallersAPI.list).mockResolvedValue([
      prohibitedEntry({ number: '4155555555' }),
      prohibitedEntry({ id: 2, number: '442071234567' }),
    ]);
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <Calls />
      </CallerIdProvider>,
    );
    expect(prohibitedCallersAPI.list).toHaveBeenCalledTimes(1);
    await agent.hello([
      agentCall({ id: 'a', number: '14155555555' }),
      agentCall({ id: 'b', number: '442071234567', started_at: '2026-12-07T20:00:00Z' }),
      agentCall({ id: 'c', number: '5105550000', started_at: '2026-12-07T19:00:00Z' }),
    ]);
    expect(await screen.findByText('a known 4155555555 not staff prohibited')).toBeInTheDocument();
    // Not a US number, so nothing to fill in or look up, but still prohibited
    expect(screen.getByText('b known - unknown prohibited')).toBeInTheDocument();
    expect(await screen.findByText('c known 5105550000 not staff')).toBeInTheDocument();
  });

  it('does not load the prohibited list outside the DJ studio', async () => {
    await renderAndSettle(
      <CallerIdProvider enabled={false} connect={fakeAgent().connect}>
        <Calls />
      </CallerIdProvider>,
    );
    expect(prohibitedCallersAPI.list).not.toHaveBeenCalled();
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
