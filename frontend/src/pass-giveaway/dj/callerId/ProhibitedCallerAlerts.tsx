import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { prohibitedCallersAPI } from '../../api';
import { formatPhone } from '../../../common/utils';
import { formatPacific } from '../../../common/dateTime';
import ProhibitedNoteForm from '../../components/ProhibitedNoteForm';
import type { ProhibitedCaller } from '../../types';
import { playAlertSound } from './alertSound';
import { useCallerId, type CallerIdCall } from './callerIdContext';
import { lineLabel } from './callerDisplay';
import { useSharedDismissals } from './sharedDismissals';

const GIVEAWAY_PATH = /^\/dj\/shows\/[^/]+\/giveaway\/?$/;

const noteCount = (caller: ProhibitedCaller) =>
  caller.notes.length === 1 ? '1 note' : `${caller.notes.length} notes`;

/** One ringing prohibited call: its line, number and latest note. */
const ProhibitedCallCard = ({
  call,
  variant,
  onDismiss,
}: {
  call: CallerIdCall;
  variant: 'overlay' | 'banner';
  onDismiss?: () => void;
}) => {
  const { refreshProhibited } = useCallerId();
  const caller = call.prohibited!;
  const [adding, setAdding] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [latest, ...earlier] = caller.notes;

  return (
    <div className={`prohibited-call prohibited-call-${variant}`}>
      <p className="prohibited-call-heading">
        {lineLabel(call.line)}: abusive caller, don't answer
      </p>
      <p className="prohibited-call-number">{formatPhone(caller.number)}</p>
      {latest && (
        <blockquote className="prohibited-call-note">
          <p>{latest.text}</p>
          <footer>
            {latest.author}, {formatPacific(latest.created_at)}
            {caller.notes.length > 1 && <> · {noteCount(caller)}</>}
          </footer>
        </blockquote>
      )}
      {showAll &&
        earlier.map((note) => (
          <blockquote className="prohibited-call-note prohibited-call-note-earlier" key={note.id}>
            <p>{note.text}</p>
            <footer>
              {note.author}, {formatPacific(note.created_at)}
            </footer>
          </blockquote>
        ))}
      {adding ? (
        <ProhibitedNoteForm
          label="What happened?"
          onCancel={() => setAdding(false)}
          onSave={async (text) => {
            await prohibitedCallersAPI.addNote(caller.id, text);
            refreshProhibited();
            setAdding(false);
          }}
        />
      ) : (
        <div className="prohibited-call-actions">
          {onDismiss && (
            <button type="button" className="btn-primary" onClick={onDismiss}>
              Dismiss
            </button>
          )}
          <button type="button" className="btn-secondary" onClick={() => setAdding(true)}>
            Add a note
          </button>
          {earlier.length > 0 && (
            <button type="button" className="btn-link" onClick={() => setShowAll((v) => !v)}>
              {showAll ? 'Hide earlier notes' : 'Show all notes'}
            </button>
          )}
        </div>
      )}
    </div>
  );
};

/**
 * The warning while a prohibited (abusive) caller's number rings (caller ID
 * decisions 7, 15 and 26). On the giveaway page it's a red banner at the
 * top, so the DJ can still give passes away; on every other DJ page it's a
 * large card over the dimmed page. It closes when the phone stops ringing,
 * or the overlay when dismissed (in every window). A short alert sounds once
 * per call.
 */
const ProhibitedCallerAlerts = () => {
  const { calls } = useCallerId();
  const { pathname } = useLocation();
  const [dismissed, dismiss] = useSharedDismissals('kalx-caller-id-prohibited');
  const sounded = useRef<Set<string>>(new Set());

  const ringing = calls
    .filter((c) => !c.ended_at && c.prohibited)
    .sort((a, b) => (a.line ?? 99) - (b.line ?? 99));
  const ringingKey = ringing.map((c) => c.id).join(',');

  useEffect(() => {
    for (const id of ringingKey ? ringingKey.split(',') : []) {
      if (sounded.current.has(id)) continue;
      sounded.current.add(id);
      playAlertSound();
    }
  }, [ringingKey]);

  if (ringing.length === 0) return null;

  if (GIVEAWAY_PATH.test(pathname)) {
    return (
      <div className="prohibited-banners" role="alert">
        {ringing.map((call) => (
          <ProhibitedCallCard key={call.id} call={call} variant="banner" />
        ))}
      </div>
    );
  }

  const shown = ringing.filter((c) => !dismissed.has(c.id));
  if (shown.length === 0) return null;
  return (
    <div className="prohibited-overlay">
      <div className="prohibited-overlay-cards" role="alertdialog" aria-label="Abusive caller">
        {shown.map((call) => (
          <ProhibitedCallCard key={call.id} call={call} variant="overlay" onDismiss={() => dismiss(call.id)} />
        ))}
      </div>
    </div>
  );
};

export default ProhibitedCallerAlerts;
