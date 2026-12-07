import { useState } from 'react';
import type { ProhibitedCallersClient } from '../api';
import type { ProhibitedCaller } from '../types';
import { errorMessage, formatPhone } from '../../common/utils';
import { formatPacific } from '../../common/dateTime';
import ProhibitedNoteForm from './ProhibitedNoteForm';

/** What only admins can do to an entry (Promotions → Admin). */
export interface ProhibitedCallerAdminActions {
  changeNumber: (callerId: number, number: string) => Promise<ProhibitedCaller>;
  restore: (callerId: number) => Promise<ProhibitedCaller>;
}

interface ProhibitedCallerCardProps {
  caller: ProhibitedCaller;
  client: ProhibitedCallersClient;
  /** Called with the entry after any change */
  onChange: (caller: ProhibitedCaller) => void;
  admin?: ProhibitedCallerAdminActions;
}

/**
 * One prohibited caller on the DJ page's Abusive Callers list or in
 * Promotions → Admin: the number, its dated notes (newest first), and the
 * actions whoever is looking may take. A note can be edited or deleted by
 * whoever wrote it (its `can_edit`); deleting the last note removes the
 * number (caller ID decision 31).
 */
const ProhibitedCallerCard = ({ caller, client, onChange, admin }: ProhibitedCallerCardProps) => {
  const [adding, setAdding] = useState(false);
  const [editingNote, setEditingNote] = useState<number | null>(null);
  const [editingNumber, setEditingNumber] = useState(false);
  const [number, setNumber] = useState(caller.number);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const removed = caller.removed_at !== null;

  const act = async (change: () => Promise<ProhibitedCaller>) => {
    setBusy(true);
    setError(null);
    try {
      onChange(await change());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const confirmRemove = (message: string) => window.confirm(message);

  return (
    <li className={`prohibited-caller-card${removed ? ' prohibited-caller-removed' : ''}`}>
      <div className="prohibited-caller-header">
        {editingNumber && admin ? (
          <form
            className="prohibited-caller-number-form"
            onSubmit={(e) => {
              e.preventDefault();
              void act(() => admin.changeNumber(caller.id, number)).then(() => setEditingNumber(false));
            }}
          >
            <label>
              Number
              <input value={number} onChange={(e) => setNumber(e.target.value)} inputMode="tel" autoFocus />
            </label>
            <button type="submit" className="btn-primary" disabled={busy}>
              Save
            </button>
            <button type="button" className="btn-secondary" onClick={() => setEditingNumber(false)}>
              Cancel
            </button>
          </form>
        ) : (
          <h3 className="prohibited-caller-number">
            <span aria-hidden="true">🚫 </span>
            {formatPhone(caller.number)}
          </h3>
        )}
        {caller.call_count != null && (
          <span className="prohibited-caller-calls">
            {caller.call_count === 0
              ? 'No calls since caller ID started'
              : `${caller.call_count === 1 ? '1 call' : `${caller.call_count} calls`}${
                  caller.last_called_at ? `, last ${formatPacific(caller.last_called_at)}` : ''
                }`}
          </span>
        )}
        {removed && (
          <span className="prohibited-caller-removed-label">
            Removed by {caller.removed_by ?? 'someone'}, {formatPacific(caller.removed_at!)}
          </span>
        )}
        <div className="prohibited-caller-actions">
          {admin && !editingNumber && (
            <button type="button" className="btn-link" onClick={() => setEditingNumber(true)} disabled={busy}>
              Change number
            </button>
          )}
          {removed && admin ? (
            <button type="button" className="btn-secondary" onClick={() => act(() => admin.restore(caller.id))} disabled={busy}>
              Restore
            </button>
          ) : (
            !removed && (
              <button
                type="button"
                className="btn-link btn-link-danger"
                disabled={busy}
                onClick={() => {
                  if (confirmRemove(`Take ${formatPhone(caller.number)} off the list? DJs won't be warned when it calls.`)) {
                    void act(() => client.remove(caller.id));
                  }
                }}
              >
                Remove
              </button>
            )
          )}
        </div>
      </div>
      {error && <p className="error-message">{error}</p>}
      <ul className="prohibited-caller-notes">
        {caller.notes.map((note) => (
          <li key={note.id} className="prohibited-caller-note">
            {editingNote === note.id ? (
              <ProhibitedNoteForm
                initialText={note.text}
                label="Note"
                onCancel={() => setEditingNote(null)}
                onSave={async (text) => {
                  onChange(await client.editNote(note.id, text));
                  setEditingNote(null);
                }}
              />
            ) : (
              <>
                <p>{note.text}</p>
                <p className="prohibited-caller-note-meta">
                  {note.author}, {formatPacific(note.created_at)}
                  {Date.parse(note.updated_at) - Date.parse(note.created_at) > 60000 && (
                    <> (edited {formatPacific(note.updated_at)})</>
                  )}
                  {note.can_edit && !removed && (
                    <>
                      {' · '}
                      <button type="button" className="btn-link" onClick={() => setEditingNote(note.id)}>
                        Edit
                      </button>
                      {' · '}
                      <button
                        type="button"
                        className="btn-link btn-link-danger"
                        disabled={busy}
                        onClick={() => {
                          const last = caller.notes.length === 1;
                          if (
                            confirmRemove(
                              last
                                ? 'Delete the only note? That takes the number off the list too.'
                                : 'Delete this note?',
                            )
                          ) {
                            void act(() => client.deleteNote(note.id));
                          }
                        }}
                      >
                        Delete
                      </button>
                    </>
                  )}
                </p>
              </>
            )}
          </li>
        ))}
      </ul>
      {!removed &&
        (adding ? (
          <ProhibitedNoteForm
            label="What happened?"
            onCancel={() => setAdding(false)}
            onSave={async (text) => {
              onChange(await client.addNote(caller.id, text));
              setAdding(false);
            }}
          />
        ) : (
          <button type="button" className="btn-secondary" onClick={() => setAdding(true)}>
            Add a note
          </button>
        ))}
    </li>
  );
};

export default ProhibitedCallerCard;
