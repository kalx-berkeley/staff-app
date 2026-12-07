import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { onAirAPI, prohibitedCallersAPI } from '../../api';
import type { ProhibitedCaller, StaffCaller } from '../../types';
import { connectToAgent, type AgentConnector } from './agentConnection';
import { CallerIdContext, type CallerIdCall } from './callerIdContext';
import { callerNumberKey, callerPhone, isCompatible, parseAgentMessage, type AgentCall } from './protocol';
import { useCallerIdReporting, type AgentHealth } from './useCallerIdReporting';

/** Calls are shown for this long after they stop ringing. */
export const RECENT_CALL_MS = 15 * 60 * 1000;
const PRUNE_EVERY_MS = 30 * 1000;
// The prohibited list is loaded ahead, so a warning needs no request when a
// number rings; reloading it catches numbers added in other windows.
const PROHIBITED_REFRESH_MS = 60 * 1000;

interface CallerIdProviderProps {
  /** Only the DJ studio Mac runs the agent; elsewhere nothing connects. */
  enabled: boolean;
  /** Replaced in tests */
  connect?: AgentConnector;
  children: ReactNode;
}

const isRecent = (call: AgentCall, now: number) =>
  !call.ended_at || now - Date.parse(call.ended_at) < RECENT_CALL_MS;

/**
 * Connects to the studio agent on the DJ studio Mac and gives every DJ page
 * the calls ringing now and from the last 15 minutes
 * (docs/pass-giveaway/specs/caller-id/plan.md). Each new number is looked
 * up once, to name current staff, and matched against the prohibited
 * callers list, which is loaded ahead. Mounted in DJLayout.
 */
const CallerIdProvider = ({ enabled, connect = connectToAgent, children }: CallerIdProviderProps) => {
  const [connected, setConnected] = useState(false);
  const [health, setHealth] = useState<AgentHealth>({ kind: 'waiting' });
  const [calls, setCalls] = useState<Map<string, AgentCall>>(new Map());
  const [staffByPhone, setStaffByPhone] = useState<Map<string, StaffCaller[]>>(new Map());
  const lookedUp = useRef<Set<string>>(new Set());
  const [prohibitedList, setProhibitedList] = useState<ProhibitedCaller[]>([]);

  const refreshProhibited = useCallback(() => {
    if (!enabled) return;
    prohibitedCallersAPI
      .list()
      .then(setProhibitedList)
      .catch(() => {});
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return;
    refreshProhibited();
    const timer = setInterval(refreshProhibited, PROHIBITED_REFRESH_MS);
    return () => clearInterval(timer);
  }, [enabled, refreshProhibited]);

  useEffect(() => {
    if (!enabled) return;
    // Until a hello from an agent this page can read, nothing it sends counts
    let compatible = false;
    const close = connect({
      onMessage: (data) => {
        const msg = parseAgentMessage(data);
        if (!msg) return;
        if (msg.type === 'hello') {
          compatible = isCompatible(msg.protocol);
          setConnected(compatible);
          setHealth(
            compatible
              ? { kind: 'connected', version: msg.agent_version, modems: msg.status?.modems ?? [] }
              : { kind: 'too_old', version: msg.agent_version, protocol: msg.protocol },
          );
          setCalls(new Map(compatible ? msg.calls.map((c) => [c.id, c]) : []));
        } else if (msg.type === 'call' && compatible) {
          setCalls((prev) => new Map(prev).set(msg.call.id, msg.call));
        } else if (msg.type === 'status' && compatible) {
          setHealth((prev) =>
            prev.kind === 'connected' ? { ...prev, modems: msg.status.modems ?? [] } : prev,
          );
        }
      },
      onDisconnect: () => {
        compatible = false;
        setConnected(false);
        setHealth({ kind: 'waiting' });
        // The agent sends its recent calls again on reconnect
        setCalls(new Map());
      },
    });
    return () => {
      close();
      setConnected(false);
      setHealth({ kind: 'waiting' });
      setCalls(new Map());
    };
  }, [enabled, connect]);

  // The call log and the agent's health, for the server
  useCallerIdReporting(enabled, health, calls.values());

  // Forget calls once they're 15 minutes past
  useEffect(() => {
    if (calls.size === 0) return;
    const timer = setInterval(() => {
      const now = Date.now();
      setCalls((prev) => {
        const kept = [...prev.values()].filter((c) => isRecent(c, now));
        return kept.length === prev.size ? prev : new Map(kept.map((c) => [c.id, c]));
      });
    }, PRUNE_EVERY_MS);
    return () => clearInterval(timer);
  }, [calls.size]);

  // Look up each new number once, to name staff callers
  useEffect(() => {
    let newNumber = false;
    for (const call of calls.values()) {
      const phone = callerPhone(call);
      if (!phone || lookedUp.current.has(phone)) continue;
      lookedUp.current.add(phone);
      newNumber = true;
      onAirAPI
        .callerLookup(phone)
        .then(({ staff }) => setStaffByPhone((prev) => new Map(prev).set(phone, staff)))
        // Try again with the number's next call
        .catch(() => lookedUp.current.delete(phone));
    }
    // A number just added elsewhere is caught on its next call. The warning
    // doesn't wait for this: it uses the list already loaded.
    if (newNumber) refreshProhibited();
  }, [calls, refreshProhibited]);

  const value = useMemo(() => {
    const byNumber = new Map(prohibitedList.map((p) => [p.number, p]));
    const list: CallerIdCall[] = [...calls.values()]
      .map((call) => {
        const phone = callerPhone(call);
        const key = callerNumberKey(call);
        return {
          ...call,
          phone,
          staff: phone ? staffByPhone.get(phone) : undefined,
          prohibited: key ? byNumber.get(key) : undefined,
        };
      })
      .sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at));
    return { connected, calls: list, refreshProhibited };
  }, [connected, calls, staffByPhone, prohibitedList, refreshProhibited]);

  return <CallerIdContext.Provider value={value}>{children}</CallerIdContext.Provider>;
};

export default CallerIdProvider;
