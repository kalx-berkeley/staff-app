import { useState } from 'react';
import { createPortal } from 'react-dom';
import { prohibitedCallersAPI } from '../../api';
import { formatPhone } from '../../../common/utils';
import ProhibitedNoteForm from '../../components/ProhibitedNoteForm';
import { useCallerId } from './callerIdContext';

interface MarkAbusiveButtonProps {
  /** The caller's number, digits only */
  number: string;
  disabled?: boolean;
}

/**
 * "🚫 Mark as abusive" for a call (caller ID decision 21): adds its number
 * to the prohibited callers list, with a note saying why, credited to who
 * is on air.
 */
const MarkAbusiveButton = ({ number, disabled }: MarkAbusiveButtonProps) => {
  const { refreshProhibited } = useCallerId();
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        className="mark-abusive-btn"
        onClick={() => setOpen(true)}
        disabled={disabled}
        aria-label={`Mark ${formatPhone(number)} as abusive`}
      >
        🚫 Mark as abusive
      </button>
      {/* In a portal: the tray is inside the winner form, and forms can't nest */}
      {open && createPortal(
        <div className="modal-overlay mark-abusive-overlay" onClick={() => setOpen(false)}>
          <div
            className="mark-abusive-dialog"
            role="dialog"
            aria-label="Mark as abusive"
            onClick={(e) => e.stopPropagation()}
          >
            <h3>Mark {formatPhone(number)} as abusive</h3>
            <p>
              DJs will be warned not to answer when this number calls the studio. Say why, so
              the next DJ knows.
            </p>
            <ProhibitedNoteForm
              saveLabel="Mark as abusive"
              onCancel={() => setOpen(false)}
              onSave={async (text) => {
                await prohibitedCallersAPI.add(number, text);
                refreshProhibited();
                setOpen(false);
              }}
            />
          </div>
        </div>,
        document.body,
      )}
    </>
  );
};

export default MarkAbusiveButton;
