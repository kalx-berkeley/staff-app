import { formatPhone } from '../../../common/utils';
import type { CallerIdCall } from './callerIdContext';

/** "Line 1", or "Line ?" for a modem that hasn't been calibrated. */
export const lineLabel = (line: number | null) => `Line ${line ?? '?'}`;

/** The caller's number for display, or what's known instead of one. */
export function callerNumberLabel(call: CallerIdCall): string {
  switch (call.number_status) {
    case 'known':
      return formatPhone(call.phone ?? call.number);
    case 'private':
      return 'Private number';
    case 'unavailable':
      return 'Number unavailable';
    case 'pending':
      return 'Waiting for caller ID…';
    default:
      return 'No caller ID';
  }
}

/** "DJ Alexa", "DJ Alexa, Lexi", or nothing, for a staff caller's DJ names. */
export const djNamesLabel = (djNames: string[]) => djNames.join(', ');

/** "ringing", "just now" or "4 min ago", for a call at *now*. */
export function callAgeLabel(call: CallerIdCall, now: number): string {
  if (!call.ended_at) return 'ringing';
  const minutes = Math.floor((now - Date.parse(call.ended_at)) / 60000);
  return minutes < 1 ? 'just now' : `${minutes} min ago`;
}
