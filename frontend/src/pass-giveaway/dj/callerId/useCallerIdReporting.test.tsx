import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act } from '@testing-library/react';
import { renderAndSettle } from '../../../test/render';
import { callerIdAPI } from '../../api';
import CallerIdProvider from './CallerIdProvider';
import { agentCall, fakeAgent } from './testAgent';
import { statusFor, UNREACHABLE_AFTER_MS } from './useCallerIdReporting';

vi.mock('../../api', () => ({
  onAirAPI: { callerLookup: vi.fn().mockResolvedValue({ staff: [] }) },
  prohibitedCallersAPI: { list: vi.fn().mockResolvedValue([]) },
  callerIdAPI: { reportStatus: vi.fn(), reportCall: vi.fn() },
}));

const modem = (line: number | null, connected: boolean) => ({ id: `m${line}`, device: '/dev/x', line, connected });

describe('statusFor', () => {
  it('describes the agent the way the webmaster email says it', () => {
    expect(statusFor({ kind: 'waiting' }, false)).toBeNull();
    expect(statusFor({ kind: 'waiting' }, true)?.state).toBe('agent_unreachable');
    expect(statusFor({ kind: 'too_old', version: '2.0.0', protocol: '2.0' }, false)).toEqual({
      state: 'agent_too_old',
      detail: 'Studio agent 2.0.0 speaks protocol 2.0',
      version: '2.0.0',
    });
    const connected = (modems: ReturnType<typeof modem>[]) =>
      statusFor({ kind: 'connected', version: '0.1.0', modems }, false);
    expect(connected([modem(1, true), modem(2, true)])?.state).toBe('ok');
    expect(connected([modem(2, false), modem(1, true), modem(null, false)])).toEqual({
      state: 'modem_disconnected',
      detail: 'Line 2 modem disconnected',
      version: '0.1.0',
    });
    expect(connected([])?.detail).toBe('No modems found');
  });
});

describe('reporting from the provider', () => {
  beforeEach(() => {
    vi.mocked(callerIdAPI.reportStatus).mockReset().mockResolvedValue(undefined);
    vi.mocked(callerIdAPI.reportCall).mockReset().mockResolvedValue(undefined);
  });
  afterEach(() => vi.useRealTimers());

  it('reports each ended call once, and the agent working', async () => {
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <div />
      </CallerIdProvider>,
    );
    await agent.hello([agentCall({ id: 'old-call-1', ended_at: '2026-12-07T20:01:00Z', number_status: 'known' })]);
    expect(callerIdAPI.reportStatus).toHaveBeenCalledWith('ok', null, '0.1.0');
    expect(callerIdAPI.reportCall).toHaveBeenCalledTimes(1);
    expect(callerIdAPI.reportCall).toHaveBeenCalledWith(
      expect.objectContaining({ call_id: 'old-call-1', number: '4155555555', number_status: 'known' }),
    );

    await agent.call(agentCall({ id: 'new-call-2', number: '', number_status: 'pending' }));
    expect(callerIdAPI.reportCall).toHaveBeenCalledTimes(1);
    await agent.call(agentCall({ id: 'new-call-2', number: '', number_status: 'none', ended_at: '2026-12-07T20:02:00Z' }));
    await agent.call(agentCall({ id: 'old-call-1', ended_at: '2026-12-07T20:01:00Z' }));
    expect(callerIdAPI.reportCall).toHaveBeenCalledTimes(2);
    expect(callerIdAPI.reportCall).toHaveBeenLastCalledWith(
      expect.objectContaining({ call_id: 'new-call-2', number: '', number_status: 'none' }),
    );

    await agent.send({ type: 'status', status: { modems: [modem(1, true), modem(2, false)] } });
    expect(callerIdAPI.reportStatus).toHaveBeenLastCalledWith('modem_disconnected', 'Line 2 modem disconnected', '0.1.0');
  });

  it('reports the agent unreachable only after 30 seconds without it', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const agent = fakeAgent();
    await renderAndSettle(
      <CallerIdProvider enabled connect={agent.connect}>
        <div />
      </CallerIdProvider>,
    );
    await act(async () => {
      vi.advanceTimersByTime(UNREACHABLE_AFTER_MS - 1000);
    });
    expect(callerIdAPI.reportStatus).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(2000);
    });
    expect(callerIdAPI.reportStatus).toHaveBeenCalledWith('agent_unreachable', null, null);
  });

  it('reports nothing outside the DJ studio', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await renderAndSettle(
      <CallerIdProvider enabled={false} connect={fakeAgent().connect}>
        <div />
      </CallerIdProvider>,
    );
    await act(async () => {
      vi.advanceTimersByTime(UNREACHABLE_AFTER_MS * 2);
    });
    expect(callerIdAPI.reportStatus).not.toHaveBeenCalled();
  });
});
