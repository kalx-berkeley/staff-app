import { useState } from 'react';
import { passesAPI, showsAPI } from '../api';
import type { ShowResponse, StaffPassClaimant } from '../types';
import type { APIError } from '../../common/types';
import PersonAutocomplete from '../../common/components/PersonAutocomplete';
import { extractPersonEmail } from '../../common/components/personUtils';
import SectionLink from '../../common/components/SectionLink';
import Tooltip from './Tooltip';
import { KALX_TABLE_NAME } from '../utils';
import { formatPacific, parseInstant } from '../../common/dateTime';

interface TablerPassesSectionProps {
  show: ShowResponse;
  /** The section's ID, for its heading to link to. */
  anchor?: string;
  /** Promotions can release anyone's tabler pass and assign one; staff claim their own. */
  mode: 'promotions' | 'staff';
  /** The signed-in user's email, to find their own tabler pass. */
  myEmail: string | null;
  /** Whether the user is in Publicity and can claim a tabler pass at any time (staff mode). */
  canClaim?: boolean;
  /** Whether the user is a Staffer, who can claim once tabler passes open to all (staff mode). */
  canClaimWhenOpenToAll?: boolean;
  /** Whether the user's Airtable Status includes "Student" (staff mode). */
  isStudent?: boolean;
  /** Whether the user is a site admin, who can release anyone's tabler pass (staff mode). */
  canReleaseAny?: boolean;
  /** Why the user can't claim one right now, e.g. they hold a staff pass (staff mode). */
  blockedReason?: string | null;
  /** Reload the show after a change. */
  onChanged: () => Promise<void> | void;
}

/** "Fri, Dec 4, 12:00 PM" */
const OPENS_FORMAT = {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
} as const;

export const STUDENTS_ONLY_MESSAGE = 'Tabler passes for this show are for students only.';

const errorText = (err: unknown, fallback: string): string => {
  const detail = (err as APIError)?.detail;
  return typeof detail === 'string' ? detail : fallback;
};

/**
 * The tabler passes of a co-announce show: staff passes set aside for
 * Publicity members at the KALX Co-Announce Table. Everyone sees who's tabling.
 * Publicity members can claim, and so can all Staffers once the passes
 * open to all (`tabler_open_days` before the close). Promotions can release
 * and assign, and site admins can release.
 */
const TablerPassesSection = ({
  show,
  anchor,
  mode,
  myEmail,
  canClaim = false,
  canClaimWhenOpenToAll = false,
  isStudent = false,
  canReleaseAny = false,
  blockedReason = null,
  onChanged,
}: TablerPassesSectionProps) => {
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  // After assigning a tabler who might be under 21 on the date of a 21+ show
  const [ageNotice, setAgeNotice] = useState<string | null>(null);
  const [assignInput, setAssignInput] = useState('');
  const [staffList, setStaffList] = useState<StaffPassClaimant[] | null>(null);

  if (!show.co_announce || show.num_tabler_passes <= 0) return null;

  const tablerPasses = show.passes.filter((p) => p.pass_type === 'tabler');
  const claimed = tablerPasses.filter((p) => p.status === 'claimed');
  const openCount = tablerPasses.length - claimed.length;
  const myPass = myEmail
    ? claimed.find((p) => p.staff_email?.toLowerCase() === myEmail.toLowerCase()) ?? null
    : null;
  const isOpen = show.status !== 'closed' && show.status !== 'deleted';
  // With 0 days the opening is the close, so they never open to all
  const opensToAllAt =
    show.tabler_open_to_all_at && show.tabler_open_days > 0 ? show.tabler_open_to_all_at : null;
  const openToAll = opensToAllAt !== null && Date.now() >= parseInstant(opensToAllAt).getTime();
  const canClaimNow = canClaim || (canClaimWhenOpenToAll && openToAll);
  const studentsOnly = show.students_only_tablers;
  const notAllowedAsNonStudent = studentsOnly && !isStudent;

  const run = async (action: () => Promise<unknown>, fallback: string) => {
    setBusy(true);
    setActionError(null);
    setAgeNotice(null);
    try {
      await action();
      await onChanged();
    } catch (err) {
      setActionError(errorText(err, fallback));
    } finally {
      setBusy(false);
    }
  };

  const loadStaff = () => {
    if (staffList !== null) return;
    showsAPI
      .listStaffPassClaimants(true)
      .then(setStaffList)
      .catch(() => setActionError('Failed to load the staff list'));
  };

  const resolveStaff = (text: string): StaffPassClaimant | undefined => {
    const options = staffList ?? [];
    const email = extractPersonEmail(text);
    const byEmail = options.find((s) => s.email.toLowerCase() === email);
    if (byEmail) return byEmail;
    const name = text.trim().toLowerCase();
    const byName = options.filter((s) => (s.name ?? '').toLowerCase() === name);
    return byName.length === 1 ? byName[0] : undefined;
  };

  const assign = (text: string) => {
    const staff = resolveStaff(text);
    if (!staff) {
      setActionError('Pick a current staff member from the list');
      return;
    }
    if (studentsOnly && !staff.is_student) {
      setActionError(`${staff.name ?? staff.email} isn't a student. ${STUDENTS_ONLY_MESSAGE}`);
      return;
    }
    run(async () => {
      const assigned = await passesAPI.assignTablerPass(show.id, staff.id);
      setAssignInput('');
      if (assigned.staff_age_check === 'maybe_under_21') {
        setAgeNotice(
          `This show is 21+, and going by the birth year in their staff record, ${staff.name ?? staff.email} might be under 21 on the show date. Their email asks them to make sure they'll be 21 or over by then.`,
        );
      }
    }, 'Failed to assign the tabler pass');
  };

  return (
    <div className="pass-claim-section tabler-passes-section" id={anchor}>
      <h3 className="section-heading">
        🪑 {KALX_TABLE_NAME} ({claimed.length} of {tablerPasses.length} tabler pass
        {tablerPasses.length === 1 ? '' : 'es'} claimed)
        <Tooltip text="Tabler passes are staff passes set aside for Publicity members who sit at the KALX table at this show, hand out swag and promote KALX. They're first come, first served, with no +1 guest and no alternate list." />
        {anchor && <SectionLink anchor={anchor} title={KALX_TABLE_NAME} />}
      </h3>

      {studentsOnly && (
        <p className="tabler-students-only">
          <strong>🎓 Students only.</strong>{' '}
          <span className="field-hint">
            Only staff whose Airtable Status includes Student can hold these tabler passes.
          </span>
        </p>
      )}

      {claimed.length > 0 ? (
        <ul className="tabler-list" style={{ margin: '0 0 0.75rem', paddingLeft: '1.25rem' }}>
          {claimed.map((p) => {
            const mine = myPass?.id === p.id;
            const canRelease = isOpen && (mode === 'promotions' || canReleaseAny || mine);
            return (
              <li key={p.id} style={{ marginBottom: '0.25rem' }}>
                {p.staff_name ?? 'Unknown'}
                {mine && ' (you)'}
                {canRelease && (
                  <>
                    {' '}
                    <button
                      className="btn-small btn-secondary"
                      onClick={() =>
                        run(() => passesAPI.releaseClaim(p.id), 'Failed to release the tabler pass')
                      }
                      disabled={busy}
                    >
                      {mine ? 'Release my tabler pass' : 'Release'}
                    </button>
                  </>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="field-hint">No one has claimed a tabler pass yet.</p>
      )}

      {isOpen && opensToAllAt && (
        <p className="field-hint tabler-open-to-all">
          {openToAll
            ? 'Open to all Staffers.'
            : `Open to all Staffers from ${formatPacific(opensToAllAt, OPENS_FORMAT)}.`}
        </p>
      )}

      {mode === 'staff' && isOpen && !myPass && (
        canClaimNow ? (
          notAllowedAsNonStudent ? (
            <>
              <button className="btn-small btn-primary" disabled>
                Claim a tabler pass
              </button>
              <p className="field-hint">{STUDENTS_ONLY_MESSAGE}</p>
            </>
          ) : blockedReason ? (
            <p className="field-hint">{blockedReason}</p>
          ) : openCount > 0 ? (
            <button
              className="btn-small btn-primary"
              onClick={() =>
                run(() => passesAPI.claimTablerPass(show.id), 'Failed to claim the tabler pass')
              }
              disabled={busy}
            >
              {busy ? 'Claiming…' : 'Claim a tabler pass'}
            </button>
          ) : (
            <p className="field-hint">All the tabler passes have been claimed.</p>
          )
        ) : (
          <p className="field-hint">
            {openToAll
              ? 'Only Staffers can claim tabler passes.'
              : opensToAllAt
                ? 'Until then, only Publicity members can claim tabler passes.'
                : 'Only Publicity members can claim tabler passes.'}
          </p>
        )
      )}

      {mode === 'promotions' && isOpen && openCount > 0 && (
        <div className="form-group" style={{ maxWidth: '24rem' }}>
          <label htmlFor="assign-tabler">Give a tabler pass to</label>
          <div onFocus={loadStaff}>
            <PersonAutocomplete
              id="assign-tabler"
              value={assignInput}
              onChange={setAssignInput}
              onSubmit={assign}
              options={
                studentsOnly
                  ? (staffList ?? []).map((s) => ({
                      ...s,
                      name: s.is_student ? s.name : `${s.name ?? s.email} (not a student)`,
                    }))
                  : staffList ?? []
              }
              placeholder="Staff name or email"
              disabled={busy}
            />
          </div>
          <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
            {studentsOnly
              ? "Any current staff member who's a student. They'll get an email."
              : "Any current staff member. They'll get an email."}
          </span>
        </div>
      )}

      {ageNotice && (
        <p className="field-warning" role="alert">
          {ageNotice}
        </p>
      )}
      {actionError && <p className="field-error">{actionError}</p>}
    </div>
  );
};

export default TablerPassesSection;
