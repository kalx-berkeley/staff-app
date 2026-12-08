import { useEffect, useState } from 'react';
import { venuePassesAPI } from '../../api';
import type { WinnerEligibility } from '../../types';
import { addCalendarDays, formatCalendarDate } from '../../../common/dateTime';
import { useCallerId, type CallerIdCall } from './callerIdContext';
import { callAgeLabel, callerNumberLabel, lineLabel } from './callerDisplay';
import { callerNumberKey } from './protocol';
import MarkAbusiveButton from './MarkAbusiveButton';

/** The most calls the tray shows (only uncalibrated "Line ?" calls can pile up). */
export const TRAY_CALLS = 5;
const AGE_REFRESH_MS = 30 * 1000;

interface RecentCallsTrayProps {
  venueId: number;
  showId: number;
  /** Fill Winner Phone with a call's 10-digit number (`call.phone`) */
  onFill: (call: CallerIdCall) => void;
  disabled?: boolean;
}

/**
 * Each line's latest call, from calls newest first: once a line has a newer
 * caller, its older calls are gone. Calls on an uncalibrated modem (no line)
 * can't be told apart, so they all stay.
 */
function latestCallPerLine(calls: CallerIdCall[]): CallerIdCall[] {
  const seen = new Set<number>();
  return calls.filter((call) => {
    if (call.line === null) return true;
    if (seen.has(call.line)) return false;
    seen.add(call.line);
    return true;
  });
}

const shortDate = (date: string) => formatCalendarDate(date, { month: 'short', day: 'numeric' });

/** An ineligible result's "won passes to … " notice text, after the line. */
function frequentCallerText(result: WinnerEligibility): string {
  const who = result.last_winner_name || 'This caller';
  const where = result.last_win_venue ? ` at ${result.last_win_venue}` : '';
  const when = result.last_win_date ? ` (${shortDate(result.last_win_date)})` : '';
  const linked = result.linked_number ? ' (linked number)' : '';
  let text = `${who} won passes to ${result.last_win_show ?? 'a show'}${where}${when}${linked}.`;
  if (result.last_win_date && result.required_days) {
    text += ` Not eligible for shows here until ${shortDate(addCalendarDays(result.last_win_date, result.required_days))}.`;
  }
  return text;
}

/**
 * The giveaway page's recent calls, above Winner Phone (caller ID decisions
 * 10, 16 and 25): each line's latest call from the last 15 minutes, newest
 * first (so an older caller on a line goes once someone newer rings it). A
 * tap fills Winner Phone; nothing is ever filled by itself, since the winner
 * may not be a recent caller or may give another number. A caller who won
 * here too recently gets an amber notice, and a prohibited (abusive) caller
 * is red and can't be filled in. Any other number, except a staff member's,
 * can be marked as abusive.
 * Hidden when the studio agent isn't connected.
 */
const RecentCallsTray = ({ venueId, showId, onFill, disabled }: RecentCallsTrayProps) => {
  const { connected, calls } = useCallerId();
  const [eligibility, setEligibility] = useState<Map<string, WinnerEligibility>>(new Map());
  const [now, setNow] = useState(() => Date.now());

  const shown = latestCallPerLine(calls).slice(0, TRAY_CALLS);

  // Check each caller's number against this show's win limit, once
  const phones = [...new Set(shown.map((c) => c.phone).filter((p): p is string => !!p))];
  const phonesKey = phones.join(',');
  useEffect(() => {
    let cancelled = false;
    for (const phone of phonesKey ? phonesKey.split(',') : []) {
      const key = `${showId}:${phone}`;
      if (eligibility.has(key)) continue;
      venuePassesAPI
        .checkWinner(venueId, phone, showId, undefined, 'caller_id')
        .then((result) => {
          if (!cancelled) setEligibility((prev) => new Map(prev).set(key, result));
        })
        .catch(() => {});
    }
    return () => {
      cancelled = true;
    };
    // eligibility is read only to skip numbers already checked
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phonesKey, venueId, showId]);

  useEffect(() => {
    if (shown.length === 0) return;
    const timer = setInterval(() => setNow(Date.now()), AGE_REFRESH_MS);
    return () => clearInterval(timer);
  }, [shown.length]);

  if (!connected) return null;

  const ineligible = (call: CallerIdCall) => {
    const result = call.phone ? eligibility.get(`${showId}:${call.phone}`) : undefined;
    return result && !result.eligible ? result : null;
  };
  const notices = shown
    .map((call) => ({ call, result: ineligible(call) }))
    .filter((n): n is { call: CallerIdCall; result: WinnerEligibility } => n.result !== null)
    .sort((a, b) => (a.call.line ?? 99) - (b.call.line ?? 99));

  return (
    <section className="recent-calls" aria-label="Recent calls">
      <p className="recent-calls-heading">
        <span aria-hidden="true">📞 </span>Recent calls
        {shown.some((c) => c.phone) && (
          <span className="recent-calls-hint"> · tap a number to fill in Winner Phone</span>
        )}
      </p>
      {notices.map(({ call, result }) => (
        <p className="recent-calls-frequent" key={call.id} role="status">
          <span aria-hidden="true">⚠️ </span>
          <strong>{lineLabel(call.line)}:</strong> {frequentCallerText(result)}
        </p>
      ))}
      {shown.length === 0 ? (
        <p className="recent-calls-empty">No calls in the last 15 minutes.</p>
      ) : (
        <ul className="recent-calls-list">
          {shown.map((call) => {
            const staff = call.staff && call.staff.length > 0 ? call.staff : null;
            const details = (
              <>
                <span className="recent-call-line">{lineLabel(call.line)}</span>
                <span className="recent-call-number">{callerNumberLabel(call)}</span>
                {call.prohibited && (
                  <span className="recent-call-badge recent-call-badge-prohibited">🚫 Abusive caller</span>
                )}
                {ineligible(call) && <span className="recent-call-badge recent-call-badge-frequent">⚠️ Won recently</span>}
                {staff && (
                  <span className="recent-call-badge recent-call-badge-staff">
                    👤 {staff.map((s) => s.name).join(' or ')}
                  </span>
                )}
                {call.name && <span className="recent-call-cid-name">Caller ID name: {call.name}</span>}
                <span className="recent-call-age">{callAgeLabel(call, now)}</span>
              </>
            );
            const className = `recent-call${call.ended_at ? '' : ' recent-call-ringing'}${
              call.prohibited ? ' recent-call-prohibited' : ''
            }`;
            const number = callerNumberKey(call);
            return (
              <li key={call.id} className="recent-call-item">
                {/* A prohibited caller's number is never filled in */}
                {call.phone && !call.prohibited ? (
                  <button
                    type="button"
                    className={className}
                    onClick={() => onFill(call)}
                    disabled={disabled}
                    title="Fill in Winner Phone with this number"
                  >
                    {details}
                  </button>
                ) : (
                  <div className={className}>{details}</div>
                )}
                {/* Staff aren't abusive callers */}
                {number && !call.prohibited && !staff && <MarkAbusiveButton number={number} disabled={disabled} />}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

export default RecentCallsTray;
