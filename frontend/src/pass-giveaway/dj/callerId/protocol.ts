/**
 * The studio agent's messages (studio-agent/, docs/pass-giveaway/studio-agent.md).
 * Keep PROTOCOL_MAJOR in step with ProtocolVersion in studio-agent/version.go.
 */

/** The agent protocol major version this page understands. */
export const PROTOCOL_MAJOR = 1;

/** Where the studio agent listens, on the DJ studio Mac itself. */
export const AGENT_URL: string =
  (import.meta.env.VITE_CALLER_ID_AGENT_URL as string | undefined) ?? 'wss://localhost:8765/events';

export type NumberStatus = 'pending' | 'known' | 'private' | 'unavailable' | 'none';

/** One call on one phone line, as the agent sends it. */
export interface AgentCall {
  id: string;
  /** null when the agent's modems haven't been calibrated */
  line: number | null;
  started_at: string;
  /** Set once it stops ringing: answered or hung up, which the agent can't tell apart */
  ended_at: string | null;
  rings: number;
  /** Digits as the line sent them; empty unless number_status is "known" */
  number: string;
  number_status: NumberStatus;
  /** The caller ID name, when the phone line sends one */
  name: string;
}

export interface AgentModem {
  id: string;
  device: string;
  line: number | null;
  connected: boolean;
}

export interface AgentStatus {
  modems: AgentModem[];
}

export type AgentMessage =
  | { type: 'hello'; agent_version: string; protocol: string; status: AgentStatus; calls: AgentCall[] }
  | { type: 'call'; call: AgentCall }
  | { type: 'status'; status: AgentStatus };

/** Whether this page can read an agent speaking *protocol* ("major.minor"). */
export function isCompatible(protocol: string): boolean {
  return Number.parseInt(protocol, 10) === PROTOCOL_MAJOR;
}

/**
 * Parse one message from the agent, or null for anything this page doesn't
 * know (a newer agent's message types are ignored).
 */
export function parseAgentMessage(data: string): AgentMessage | null {
  let msg: unknown;
  try {
    msg = JSON.parse(data);
  } catch {
    return null;
  }
  if (!msg || typeof msg !== 'object') return null;
  const m = msg as Record<string, unknown>;
  switch (m.type) {
    case 'hello':
      return typeof m.protocol === 'string' && Array.isArray(m.calls)
        ? (m as unknown as AgentMessage)
        : null;
    case 'call':
      return m.call && typeof m.call === 'object' ? (m as unknown as AgentMessage) : null;
    case 'status':
      return m.status && typeof m.status === 'object' ? (m as unknown as AgentMessage) : null;
    default:
      return null;
  }
}

/**
 * A caller's US number as 10 digits (a leading country code 1 removed), or
 * null when the call has no full US number to fill in or look up.
 */
export function callerPhone(call: Pick<AgentCall, 'number' | 'number_status'>): string | null {
  if (call.number_status !== 'known') return null;
  let digits = call.number.replace(/\D/g, '');
  if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1);
  return digits.length === 10 ? digits : null;
}

/**
 * The number a prohibited caller is listed under, as the server stores it:
 * digits only, a US number without its country code. Null for a call with
 * no number.
 */
export function callerNumberKey(call: Pick<AgentCall, 'number' | 'number_status'>): string | null {
  if (call.number_status !== 'known') return null;
  return normalizeNumber(call.number);
}

/** Digits only, without a US country code (as the server stores numbers). */
export function normalizeNumber(number: string): string | null {
  let digits = number.replace(/\D/g, '');
  if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1);
  return digits || null;
}
