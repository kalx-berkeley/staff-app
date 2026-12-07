import { createContext, useContext } from 'react';
import type { ProhibitedCaller, StaffCaller } from '../../types';
import type { AgentCall } from './protocol';

/** A call, with what the page knows about its caller. */
export interface CallerIdCall extends AgentCall {
  /** The caller's US number as 10 digits, or null (see callerPhone) */
  phone: string | null;
  /** Current staff with this number; undefined until the lookup answers */
  staff?: StaffCaller[];
  /** The number's entry on the prohibited (abusive) callers list, if it's on it */
  prohibited?: ProhibitedCaller;
}

export interface CallerIdState {
  /** Connected to a studio agent this page can read */
  connected: boolean;
  /** Calls from the last 15 minutes, newest first */
  calls: CallerIdCall[];
  /** Load the prohibited callers list again, after changing it */
  refreshProhibited: () => void;
}

export const CallerIdContext = createContext<CallerIdState>({
  connected: false,
  calls: [],
  refreshProhibited: () => {},
});

/** Caller ID on the DJ pages (caller ID off outside the DJ studio). */
export const useCallerId = () => useContext(CallerIdContext);
