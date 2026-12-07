import { AGENT_URL } from './protocol';

export interface AgentConnectionHandlers {
  /** Each message the agent sends, as text */
  onMessage: (data: string) => void;
  /** The connection closed or couldn't open; it retries by itself */
  onDisconnect: () => void;
}

/** Stops connecting to the agent. */
export type CloseAgentConnection = () => void;

/** Opens the connection to the studio agent; replaced by a test double in tests. */
export type AgentConnector = (handlers: AgentConnectionHandlers) => CloseAgentConnection;

const FIRST_RETRY_MS = 1000;
const MAX_RETRY_MS = 30000;

/**
 * Connect to the studio agent's WebSocket, reconnecting after a drop: at
 * once after a connection that worked, then backing off to every 30 seconds
 * while the agent isn't running.
 */
export const connectToAgent: AgentConnector = ({ onMessage, onDisconnect }) => {
  let socket: WebSocket | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let retryMs = FIRST_RETRY_MS;
  let closed = false;

  const open = () => {
    retryTimer = null;
    try {
      socket = new WebSocket(AGENT_URL);
    } catch {
      scheduleRetry();
      return;
    }
    socket.onopen = () => {
      retryMs = FIRST_RETRY_MS;
    };
    socket.onmessage = (event) => {
      if (typeof event.data === 'string') onMessage(event.data);
    };
    socket.onclose = () => {
      socket = null;
      if (closed) return;
      onDisconnect();
      scheduleRetry();
    };
  };

  const scheduleRetry = () => {
    if (closed) return;
    retryTimer = setTimeout(open, retryMs);
    retryMs = Math.min(retryMs * 2, MAX_RETRY_MS);
  };

  open();
  return () => {
    closed = true;
    if (retryTimer) clearTimeout(retryTimer);
    socket?.close();
  };
};
