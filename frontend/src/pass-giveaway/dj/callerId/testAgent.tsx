/** Test doubles for caller ID: a fake studio agent, and calls to send it. */

import { act, type ReactNode } from 'react';
import type { AgentConnectionHandlers, AgentConnector } from './agentConnection';
import { CallerIdContext, type CallerIdCall, type CallerIdState } from './callerIdContext';
import type { AgentCall, AgentModem } from './protocol';
import { callerPhone } from './protocol';
import type { ProhibitedCaller, ProhibitedCallerNote } from '../../types';

/** A call as the agent sends it, ringing on line 1 with a known number. */
export const agentCall = (overrides: Partial<AgentCall> = {}): AgentCall => ({
  id: 'call-1',
  line: 1,
  started_at: new Date().toISOString(),
  ended_at: null,
  rings: 1,
  number: '4155555555',
  number_status: 'known',
  name: '',
  ...overrides,
});

/** A call as pages see it, from useCallerId(). */
export const pageCall = (
  overrides: Partial<AgentCall> = {},
  staff?: CallerIdCall['staff'],
  prohibited?: CallerIdCall['prohibited'],
): CallerIdCall => {
  const call = agentCall(overrides);
  return { ...call, phone: callerPhone(call), staff, prohibited };
};

/** A prohibited caller's entry, as the server sends it. */
export const prohibitedEntry = (
  overrides: Partial<ProhibitedCaller> = {},
  notes: Partial<ProhibitedCallerNote>[] = [{}],
): ProhibitedCaller => ({
  id: 1,
  number: '4155555555',
  created_at: '2026-12-01T05:40:00Z',
  removed_at: null,
  removed_by: null,
  notes: notes.map((n, i) => ({
    id: i + 1,
    text: 'Threatened the DJ',
    created_at: '2026-12-01T05:40:00Z',
    updated_at: '2026-12-01T05:40:00Z',
    author: 'DJ Foo',
    can_edit: true,
    ...n,
  })),
  ...overrides,
});

/** Render *ui* with caller ID in a given state, without an agent. */
export const withCallerId = (ui: ReactNode, state: Partial<CallerIdState> = {}) => (
  <CallerIdContext.Provider value={{ connected: true, calls: [], refreshProhibited: () => {}, ...state }}>
    {ui}
  </CallerIdContext.Provider>
);

const STUDIO_MODEMS: AgentModem[] = [
  { id: 'usb:A', device: '/dev/cu.usbmodem14101', line: 1, connected: true },
  { id: 'usb:B', device: '/dev/cu.usbmodem14201', line: 2, connected: true },
];

/** A studio agent the test drives: pass `connect` to CallerIdProvider. */
export function fakeAgent() {
  let handlers: AgentConnectionHandlers | null = null;
  const connect: AgentConnector = (h) => {
    handlers = h;
    return () => {
      handlers = null;
    };
  };
  const send = (msg: object) =>
    act(async () => {
      handlers!.onMessage(JSON.stringify(msg));
    });
  return {
    connect,
    get isOpen() {
      return handlers !== null;
    },
    /** Two calibrated, connected modems unless *modems* says otherwise */
    hello: (calls: AgentCall[] = [], protocol = '1.0', modems: AgentModem[] = STUDIO_MODEMS) =>
      send({ type: 'hello', agent_version: '0.1.0', protocol, status: { modems }, calls }),
    call: (call: AgentCall) => send({ type: 'call', call }),
    send,
    drop: () =>
      act(async () => {
        handlers!.onDisconnect();
      }),
  };
}
