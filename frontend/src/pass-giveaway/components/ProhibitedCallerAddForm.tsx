import { useState } from 'react';
import type { ProhibitedCaller } from '../types';
import { errorMessage } from '../../common/utils';

interface ProhibitedCallerAddFormProps {
  /** Add the number with its first note */
  onAdd: (number: string, note: string) => Promise<ProhibitedCaller>;
  onAdded: (caller: ProhibitedCaller) => void;
}

/** Add an abusive caller's number by hand, with why to avoid them. */
const ProhibitedCallerAddForm = ({ onAdd, onAdded }: ProhibitedCallerAddFormProps) => {
  const [number, setNumber] = useState('');
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!number.trim() || !note.trim()) {
      setError('Enter the number and why to avoid this caller');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onAdded(await onAdd(number, note.trim()));
      setNumber('');
      setNote('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="prohibited-caller-add" onSubmit={submit}>
      <h3>Add a number</h3>
      <label>
        Phone number
        <input value={number} onChange={(e) => setNumber(e.target.value)} inputMode="tel" placeholder="(510) 555-0123" />
      </label>
      <label>
        Why to avoid this caller
        <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={2000} />
      </label>
      {error && <p className="error-message">{error}</p>}
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? 'Adding…' : 'Add number'}
      </button>
    </form>
  );
};

export default ProhibitedCallerAddForm;
