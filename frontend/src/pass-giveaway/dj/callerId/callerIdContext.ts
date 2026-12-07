import { createContext, useContext } from 'react';
import type { StaffCaller } from '../../types';
import type { AgentCall } from './protocol';

/** A call, with what the page knows about its caller. */
export interface CallerIdCall extends AgentCall {
  /** The caller's US number as 10 digits, or null (see callerPhone) */
  phone: string | null;
  /** Current staff with this number; undefined until the lookup answers */
  staff?: StaffCaller[];
}

export interface CallerIdState {
  /** Connected to a studio agent this page can read */
  connected: boolean;
  /** Calls from the last 15 minutes, newest first */
  calls: CallerIdCall[];
}

export const CallerIdContext = createContext<CallerIdState>({ connected: false, calls: [] });

/** Caller ID on the DJ pages (caller ID off outside the DJ studio). */
export const useCallerId = () => useContext(CallerIdContext);
