import { useCallerId } from './callerIdContext';
import { djNamesLabel, lineLabel } from './callerDisplay';
import { useSharedDismissals } from './sharedDismissals';
import { callerNumberKey } from './protocol';
import MarkAbusiveButton from './MarkAbusiveButton';
import type { StaffCaller } from '../../types';

const staffLabel = (staff: StaffCaller) =>
  staff.dj_names.length > 0 ? `${staff.name} (${djNamesLabel(staff.dj_names)})` : staff.name;

/**
 * A toast on every DJ page while a current staff member's number is ringing
 * (caller ID decision 17). It closes when the call stops ringing, or when
 * dismissed in any DJ window.
 */
const StaffCallerToasts = () => {
  const { calls } = useCallerId();
  const [dismissed, dismiss] = useSharedDismissals('kalx-caller-id-staff');
  const ringing = calls
    .filter((c) => !c.ended_at && c.staff && c.staff.length > 0 && !dismissed.has(c.id))
    .sort((a, b) => (a.line ?? 99) - (b.line ?? 99));
  if (ringing.length === 0) return null;

  return (
    <div className="staff-caller-toast-container" role="status" aria-live="polite">
      {ringing.map((call) => (
        <div className="staff-caller-toast" key={call.id}>
          <button
            type="button"
            className="staff-caller-toast-close"
            onClick={() => dismiss(call.id)}
            aria-label="Dismiss"
          >
            ×
          </button>
          <p>
            <span aria-hidden="true">👤 </span>
            <strong>{lineLabel(call.line)}:</strong>{' '}
            {call.staff!.map(staffLabel).join(' or ')}, KALX staff
          </p>
          {!call.prohibited && callerNumberKey(call) && <MarkAbusiveButton number={callerNumberKey(call)!} />}
        </div>
      ))}
    </div>
  );
};

export default StaffCallerToasts;
