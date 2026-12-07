import { useEffect, useRef, useState } from 'react';
import { callerIdAPI, type CallerIdState } from '../../api';
import type { AgentCall, AgentModem } from './protocol';

/** How the studio agent looks to this page. */
export type AgentHealth =
  | { kind: 'waiting' }
  | { kind: 'connected'; version: string; modems: AgentModem[] }
  | { kind: 'too_old'; version: string; protocol: string };

/** Not reaching the agent for this long counts as it being unreachable. */
export const UNREACHABLE_AFTER_MS = 30 * 1000;
/** Pages repeat their report this often, so a change that lasts is noticed. */
export const REPORT_EVERY_MS = 60 * 1000;

/**
 * The status a page reports for the agent's health, or null while it's
 * still trying to connect.
 */
export function statusFor(
  health: AgentHealth,
  unreachable: boolean,
): { state: CallerIdState; detail: string | null; version: string | null } | null {
  switch (health.kind) {
    case 'too_old':
      return {
        state: 'agent_too_old',
        detail: `Studio agent ${health.version} speaks protocol ${health.protocol}`,
        version: health.version,
      };
    case 'connected': {
      if (health.modems.length === 0) {
        return { state: 'modem_disconnected', detail: 'No modems found', version: health.version };
      }
      const down = health.modems
        .filter((m) => m.line !== null && !m.connected)
        .map((m) => `Line ${m.line} modem disconnected`)
        .sort();
      return down.length > 0
        ? { state: 'modem_disconnected', detail: down.join(', '), version: health.version }
        : { state: 'ok', detail: null, version: health.version };
    }
    default:
      return unreachable ? { state: 'agent_unreachable', detail: null, version: null } : null;
  }
}

/**
 * Tell the server what caller ID looks like from the DJ studio (caller ID
 * decisions 3 and 14): each call once it stops ringing, for the call log,
 * and the agent's health on every change and once a minute, so the
 * webmaster hears about a problem that lasts. The server stores each call
 * once however many windows report it.
 */
export function useCallerIdReporting(enabled: boolean, health: AgentHealth, calls: Iterable<AgentCall>) {
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    setUnreachable(false);
    if (!enabled || health.kind !== 'waiting') return;
    const timer = setTimeout(() => setUnreachable(true), UNREACHABLE_AFTER_MS);
    return () => clearTimeout(timer);
  }, [enabled, health.kind]);

  const status = enabled ? statusFor(health, unreachable) : null;
  const statusKey = status ? `${status.state}|${status.detail}|${status.version}` : '';
  const latest = useRef(status);
  latest.current = status;

  useEffect(() => {
    if (!statusKey) return;
    const send = () => {
      const s = latest.current;
      if (s) callerIdAPI.reportStatus(s.state, s.detail, s.version).catch(() => {});
    };
    send();
    const timer = setInterval(send, REPORT_EVERY_MS);
    return () => clearInterval(timer);
  }, [statusKey]);

  const reported = useRef<Set<string>>(new Set());
  const callList = [...calls];
  useEffect(() => {
    if (!enabled || health.kind !== 'connected') return;
    for (const call of callList) {
      if (!call.ended_at || reported.current.has(call.id)) continue;
      reported.current.add(call.id);
      callerIdAPI
        .reportCall({
          call_id: call.id,
          line: call.line,
          started_at: call.started_at,
          number: call.number_status === 'known' ? call.number : '',
          number_status: call.number_status === 'pending' ? 'none' : call.number_status,
        })
        // Try again with the next change
        .catch(() => reported.current.delete(call.id));
    }
  });
}
