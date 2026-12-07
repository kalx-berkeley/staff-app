import { useState } from 'react';
import { errorMessage } from '../../common/utils';

interface ProhibitedNoteFormProps {
  /** Save the note; rejects with the error to show */
  onSave: (text: string) => Promise<unknown>;
  onCancel: () => void;
  initialText?: string;
  label?: string;
  saveLabel?: string;
}

/** A note on why to avoid a prohibited caller: add one, or edit one. */
const ProhibitedNoteForm = ({
  onSave,
  onCancel,
  initialText = '',
  label = 'Why to avoid this caller',
  saveLabel = 'Save note',
}: ProhibitedNoteFormProps) => {
  const [text, setText] = useState(initialText);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    // It can sit inside another form, such as the giveaway page's winner
    // form (React events bubble through portals too)
    e.stopPropagation();
    if (!text.trim()) {
      setError('Say why to avoid this caller');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSave(text.trim());
    } catch (err) {
      setError(errorMessage(err));
      setSaving(false);
    }
  };

  return (
    <form className="prohibited-note-form" onSubmit={save}>
      <label>
        {label}
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={2000} autoFocus />
      </label>
      {error && <p className="error-message">{error}</p>}
      <div className="prohibited-note-form-actions">
        <button type="submit" className="btn-primary" disabled={saving}>
          {saving ? 'Saving…' : saveLabel}
        </button>
        <button type="button" className="btn-secondary" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </form>
  );
};

export default ProhibitedNoteForm;
