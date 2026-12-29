import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { showsAPI, passesAPI, lotteryAPI, alternatesAPI } from '../api';
import { Tooltip, BandTagReminder, EnrichedShowName, FeatureBinBadge, KalxLiveBadge, DatePicker, IdentityPicker, AlternateQueueList, WaitingGuestsList, TablerPassesSection, ShowInfoCards } from '../components';
import { formatPhone, formatLeave, isOnLeave, formatDateValue } from '../../common/utils';
import { useAuth } from '../../common/contexts/authHooks';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import { useScrollToSection } from '../../common/hooks/useScrollToSection';
import SectionLink from '../../common/components/SectionLink';
import type { ShowResponse, PreAssignmentData, LotteryStatus, PassResponse, DjSuggestion, DjLeave, AlternateEntry, WaitingGuest, Identity, IdentityChoice } from '../types';
import type { APIError, PromotionsStaffProfile } from '../../common/types';
import {
  KALX_TABLE_NAME,
  bandTagReminderApplies,
  seatedFallbackNote,
  specialtyShowLabel,
  waitingFallbackNote,
} from '../utils';
import { formatCalendarDate, formatCalendarDateRange, formatPacific, formatPacificTime, pacificDateString } from '../../common/dateTime';
import RepOnlyContacts from './shared/RepOnlyContacts';
import { venueReps } from './shared/formValues';

type SuggestMode = 'choose' | 'date' | 'genre' | null;

/** Just the persona or show of an identity or suggestion, for the API. */
const identityChoice = (identity: IdentityChoice): IdentityChoice =>
  identity.persona_id != null
    ? { persona_id: identity.persona_id }
    : { specialty_show_id: identity.specialty_show_id };

type ConfirmAction = 'close' | 'unpublish' | 'reopen' | 'notify' | null;

interface GuestToRemove {
  passId: number;
  guestName: string | null;
  hostName: string | null;
}

interface ConfirmModalProps {
  action: Exclude<ConfirmAction, null>;
  show: ShowResponse;
  userEmail: string | null;
  alternateCount: number;
  waitingGuestCount: number;
  onConfirm: () => void;
  onCancel: () => void;
}

const ConfirmModal = ({ action, show, userEmail, alternateCount, waitingGuestCount, onConfirm, onCancel }: ConfirmModalProps) => {
  // promotions_contacts are the reps of the show's promoter or, with none, its venue
  const isShowRep = userEmail
    ? show.promotions_contacts.some((c) => c.email === userEmail)
    : true;

  if (action === 'close') {
    return (
      <div className="modal-overlay" onClick={onCancel}>
        <div className="modal-content" onClick={(e) => e.stopPropagation()}>
          <div className="modal-header">
            <h3>Close Show</h3>
            <button className="btn-close" onClick={onCancel}>×</button>
          </div>
          {!isShowRep && (
            <div className="error-message" style={{ marginBottom: '1rem' }}>
              <strong>Note:</strong> You are not listed as a KALX promotions rep for{' '}
              {show.promoter_id != null ? "this show's promoter" : <strong>{show.venue.name}</strong>}.
              Closing a show you don't rep is unusual — please confirm this is intentional.
            </div>
          )}
          <p>
            Are you sure you want to close <strong>{show.event_name}</strong>?
            No further pass giveaways or staff claims will be allowed.
          </p>
          <div className="form-actions" style={{ marginTop: '1rem' }}>
            <button onClick={onCancel} className="btn-secondary">Cancel</button>
            <button onClick={onConfirm} className="btn-primary">Close Show</button>
          </div>
        </div>
      </div>
    );
  }

  if (action === 'notify') {
    const guestHostCount = show.passes.filter(
      (p) => p.pass_type === 'staff' && p.status === 'claimed' && p.has_guest
    ).length;
    const recipients = [
      guestHostCount > 0 &&
        `${guestHostCount} +1 ${guestHostCount === 1 ? 'host' : 'hosts'} that their guest is confirmed`,
      waitingGuestCount > 0 &&
        `${waitingGuestCount} +1 ${waitingGuestCount === 1 ? 'host' : 'hosts'} that their guest didn't get a pass`,
      alternateCount > 0 &&
        `${alternateCount} ${alternateCount === 1 ? 'alternate' : 'alternates'} that they didn't get a pass`,
    ].filter(Boolean);
    return (
      <div className="modal-overlay" onClick={onCancel}>
        <div className="modal-content" onClick={(e) => e.stopPropagation()}>
          <div className="modal-header">
            <h3>Notify Staff and Alternates</h3>
            <button className="btn-close" onClick={onCancel}>×</button>
          </div>
          <p>
            This will email {recipients.join(' and ')} for <strong>{show.event_name}</strong>.
          </p>
          <div className="form-actions" style={{ marginTop: '1rem' }}>
            <button onClick={onCancel} className="btn-secondary">Cancel</button>
            <button onClick={onConfirm} className="btn-primary">Send Notifications</button>
          </div>
        </div>
      </div>
    );
  }

  if (action === 'reopen') {
    return (
      <div className="modal-overlay" onClick={onCancel}>
        <div className="modal-content" onClick={(e) => e.stopPropagation()}>
          <div className="modal-header">
            <h3>Re-open Show</h3>
            <button className="btn-close" onClick={onCancel}>×</button>
          </div>
          <p>
            Are you sure you want to re-open <strong>{show.event_name}</strong>?
            The show will return to published status and pass giveaways and staff claims will be allowed again.
          </p>
          <div className="form-actions" style={{ marginTop: '1rem' }}>
            <button onClick={onCancel} className="btn-secondary">Cancel</button>
            <button onClick={onConfirm} className="btn-primary">Re-open Show</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="modal-overlay" onClick={onCancel}>
      <div className="modal-content" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3>Unpublish Show</h3>
          <button className="btn-close" onClick={onCancel}>×</button>
        </div>
        <p>
          Are you sure you want to unpublish <strong>{show.event_name}</strong>?
          The show will return to draft status and will no longer be visible to DJs.
        </p>
        <div className="form-actions" style={{ marginTop: '1rem' }}>
          <button onClick={onCancel} className="btn-secondary">Cancel</button>
          <button onClick={onConfirm} className="btn-primary">Unpublish Show</button>
        </div>
      </div>
    </div>
  );
};

const ShowDetail = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [show, setShow] = useState<ShowResponse | null>(null);
  usePageTitle(`${show?.event_name ?? 'Show'} · Promotions`);
  const [loading, setLoading] = useState(true);
  const sectionsRef = useScrollToSection(!loading);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  // Publish stopped because no bands are tagged in the event name
  const [bandReminderShown, setBandReminderShown] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [copySuccess, setCopySuccess] = useState(false);

  // Pre-assignment state
  const [preassignPassId, setPreassignPassId] = useState<number | null>(null);
  // The persona or show picked to pre-assign to
  const [preassignIdentity, setPreassignIdentity] = useState<Identity | null>(null);
  const [preassignDate, setPreassignDate] = useState('');

  // Lottery status
  const [lotteryStatus, setLotteryStatus] = useState<LotteryStatus | null>(null);

  // What pass pairs can be pre-assigned to: staff personas and shows
  const [identities, setIdentities] = useState<Identity[]>([]);

  // On-air schedule check for the picked persona or show, to restrict (and
  // warn about) the pre-assignment date.
  // null = unknown (nothing picked yet, or the check failed); [] = checked, no matching dates.
  const [scheduleDates, setScheduleDates] = useState<string[] | null>(null);
  // Persona only: dates it hosts a Talk & Info Show instead, by show name
  const [talkShowDates, setTalkShowDates] = useState<Record<string, string>>({});
  const [scheduleLoading, setScheduleLoading] = useState(false);
  // The picked persona's holder's current or upcoming leave of absence,
  // checked alongside the schedule; null when there's none (or for a show).
  const [preassignLeave, setPreassignLeave] = useState<DjLeave | null>(null);

  // "Suggest" flow for the Pre-assign to DJ box: pick a suggestion mode, then
  // browse and accept a suggested DJ/specialty-show name.
  const [suggestMode, setSuggestMode] = useState<SuggestMode>(null);
  const [suggestions, setSuggestions] = useState<DjSuggestion[] | null>(null);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [suggestError, setSuggestError] = useState<string | null>(null);

  const loadShow = useCallback(async (silent = false) => {
    if (!id) return;

    try {
      // `silent` skips the `loading` flag, which otherwise blanks the whole
      // page behind a "Loading show details…" message — used to quietly
      // re-sync after an action (like a pass claim) that can affect more
      // than the one pass we already know about (e.g. a guest hold pass),
      // without flashing the page for what should feel like a live update.
      if (!silent) setLoading(true);
      setError(null);
      const data = await showsAPI.get(parseInt(id));
      setShow(data);
    } catch (err) {
      const apiError = err as APIError;
      setError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : 'Failed to load show'
      );
    } finally {
      if (!silent) setLoading(false);
    }
  }, [id]);

  const loadLotteryStatus = useCallback(async () => {
    if (!id) return;
    try {
      const status = await lotteryAPI.getStatus(parseInt(id));
      setLotteryStatus(status);
    } catch {
      // non-fatal — section will not render
    }
  }, [id]);

  useEffect(() => {
    loadShow();
  }, [loadShow]);

  useEffect(() => {
    loadLotteryStatus();
  }, [loadLotteryStatus]);

  // Staff-pass alternate queue (read-only apart from removal).
  const [alternates, setAlternates] = useState<AlternateEntry[]>([]);
  const [alternateToRemove, setAlternateToRemove] = useState<AlternateEntry | null>(null);
  const [removingAlternateId, setRemovingAlternateId] = useState<number | null>(null);
  const [waitingGuests, setWaitingGuests] = useState<WaitingGuest[]>([]);
  const [guestToRemove, setGuestToRemove] = useState<GuestToRemove | null>(null);
  const [removingGuestPassId, setRemovingGuestPassId] = useState<number | null>(null);

  const loadAlternates = useCallback(async () => {
    if (!id) return;
    try {
      const queue = await alternatesAPI.getQueue(parseInt(id));
      setAlternates(queue.entries);
      setWaitingGuests(queue.waiting_guests ?? []);
    } catch {
      // non-fatal — section will not render
    }
  }, [id]);

  // Re-fetched whenever the show reloads, since claims and releases move the queue.
  useEffect(() => {
    if (show) loadAlternates();
  }, [show, loadAlternates]);

  const handleRemoveAlternate = async () => {
    if (!show || !alternateToRemove) return;
    const entry = alternateToRemove;
    setAlternateToRemove(null);
    setRemovingAlternateId(entry.id);
    setActionError(null);
    try {
      await alternatesAPI.remove(show.id, entry.id);
      await loadAlternates();
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to remove alternate'
      );
    } finally {
      setRemovingAlternateId(null);
    }
  };

  const handleRemoveGuest = async () => {
    if (!guestToRemove) return;
    const { passId } = guestToRemove;
    setGuestToRemove(null);
    setRemovingGuestPassId(passId);
    setActionError(null);
    try {
      await passesAPI.removeGuest(passId);
      await loadShow(true);
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to remove guest'
      );
    } finally {
      setRemovingGuestPassId(null);
    }
  };

  useEffect(() => {
    passesAPI.getPreassignIdentities().then(setIdentities).catch(() => {});
  }, []);

  // Check the schedule (and leave) whenever a different persona or show is picked
  const preassignPersonaId = preassignIdentity?.persona_id ?? null;
  const preassignShowId = preassignIdentity?.specialty_show_id ?? null;
  useEffect(() => {
    setScheduleDates(null);
    setTalkShowDates({});
    setPreassignLeave(null);
    if (preassignPersonaId === null && preassignShowId === null) return;
    const choice: IdentityChoice =
      preassignPersonaId !== null
        ? { persona_id: preassignPersonaId }
        : { specialty_show_id: preassignShowId };
    let cancelled = false;
    setScheduleLoading(true);
    Promise.all([
      passesAPI.getPreassignSchedule(choice),
      preassignPersonaId !== null
        ? passesAPI.getPreassignLeave(preassignPersonaId).catch(() => null)
        : Promise.resolve(null),
    ])
      .then(([schedule, leave]) => {
        if (cancelled) return;
        setScheduleDates(schedule.dates);
        setTalkShowDates(schedule.talk_show_dates);
        setPreassignLeave(leave);
      })
      .catch(() => {
        // Non-fatal — degrade to an unrestricted date picker with no warning.
      })
      .finally(() => {
        if (!cancelled) setScheduleLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [preassignPersonaId, preassignShowId]);

  const handlePublish = async (publishWithoutBands = false) => {
    if (!show || !id) return;

    const bandTagsMissing =
      (show.bands ?? []).length === 0 &&
      bandTagReminderApplies(show.venue.venue_type, show.expects_band_tags);
    if (bandTagsMissing && !publishWithoutBands) {
      setBandReminderShown(true);
      return;
    }
    setBandReminderShown(false);

    setActionLoading(true);
    setActionError(null);

    try {
      await showsAPI.publish(parseInt(id));
      await Promise.all([loadShow(), loadLotteryStatus()]);
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : 'Failed to publish show'
      );
    } finally {
      setActionLoading(false);
    }
  };

  const handleConfirmedAction = async () => {
    if (!show || !id || !confirmAction) return;

    setConfirmAction(null);
    setActionLoading(true);
    setActionError(null);

    try {
      if (confirmAction === 'close') {
        await showsAPI.close(parseInt(id));
      } else if (confirmAction === 'unpublish') {
        await showsAPI.unpublish(parseInt(id));
      } else if (confirmAction === 'reopen') {
        await showsAPI.reopen(parseInt(id));
      } else if (confirmAction === 'notify') {
        await showsAPI.sendCloseNotifications(parseInt(id));
      }
      await Promise.all([loadShow(), loadLotteryStatus()]);
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : confirmAction === 'notify'
            ? 'Failed to send notifications'
            : `Failed to ${confirmAction} show`
      );
    } finally {
      setActionLoading(false);
    }
  };

  const handlePassCallIn = async (calledIn: boolean) => {
    if (!id) return;
    setActionLoading(true);
    setActionError(null);
    try {
      const updated = calledIn
        ? await showsAPI.markPassesCalledIn(parseInt(id))
        : await showsAPI.undoPassesCalledIn(parseInt(id));
      setShow(updated);
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : calledIn
            ? 'Failed to mark the passes called in'
            : 'Failed to undo the call-in'
      );
    } finally {
      setActionLoading(false);
    }
  };

  const handlePreassignSubmit = async (passId: number) => {
    if (!preassignIdentity || !preassignDate) {
      setActionError('Pick a DJ or show, and a date, to pre-assign');
      return;
    }

    if (isVenueOwner && isOwnPersona(preassignIdentity)) {
      setActionError("You can't pre-assign passes to your own DJ name for a venue you rep.");
      return;
    }

    setActionLoading(true);
    setActionError(null);

    try {
      const data: PreAssignmentData = {
        ...identityChoice(preassignIdentity),
        assignment_date: preassignDate,
      };
      const updatedPass = await passesAPI.setPreassignment(passId, data);
      // Patch just this pass into local state instead of re-fetching the whole
      // show — loadShow() flips `loading`, which blanks the entire page behind
      // a "Loading show details…" message for what should be a quiet update.
      setShow((prev) =>
        prev
          ? { ...prev, passes: prev.passes.map((p) => (p.id === updatedPass.id ? updatedPass : p)) }
          : prev
      );
      setPreassignPassId(null);
      setPreassignIdentity(null);
      setPreassignDate('');
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : 'Failed to set pre-assignment'
      );
    } finally {
      setActionLoading(false);
    }
  };

  const resetPreassignForm = () => {
    setPreassignPassId(null);
    setPreassignIdentity(null);
    setPreassignDate('');
    setSuggestMode(null);
    setSuggestions(null);
    setSuggestError(null);
  };

  const fetchSuggestionsByDate = async (dateStr: string) => {
    setSuggestLoading(true);
    setSuggestError(null);
    try {
      const results = await passesAPI.getSuggestionsByDate(dateStr);
      setSuggestions(results);
    } catch {
      setSuggestions(null);
      setSuggestError('Failed to load suggestions for that date');
    } finally {
      setSuggestLoading(false);
    }
  };

  const fetchSuggestionsByGenre = async (showId: number) => {
    setSuggestLoading(true);
    setSuggestError(null);
    try {
      const results = await passesAPI.getSuggestionsByGenre(showId);
      setSuggestions(results);
    } catch {
      setSuggestions(null);
      setSuggestError('Failed to load genre-based suggestions');
    } finally {
      setSuggestLoading(false);
    }
  };

  useEffect(() => {
    if (suggestMode === 'date' && preassignDate) {
      fetchSuggestionsByDate(preassignDate);
    }
  }, [suggestMode, preassignDate]);

  useEffect(() => {
    if (suggestMode === 'genre' && show) {
      fetchSuggestionsByGenre(show.id);
    }
    // `show` is deliberately excluded: it gets a new object identity on every
    // pass-preassignment save, and the suggestions only need loading when
    // genre mode is entered.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [suggestMode]);

  /**
   * Save a suggestion's persona or show and date to `pass`, then open the
   * next available (unassigned) pass pair with a fresh form, so the next pair
   * starts from the beginning rather than from the last suggestion's date.
   */
  const saveSuggestionAndAdvance = async (
    pass: PassResponse,
    suggestion: DjSuggestion,
    dateStr: string
  ) => {
    if (isVenueOwner && isOwnPersona(suggestion)) {
      setActionError("You can't pre-assign passes to your own DJ name for a venue you rep.");
      return;
    }
    setActionLoading(true);
    setActionError(null);
    try {
      const data: PreAssignmentData = { ...identityChoice(suggestion), assignment_date: dateStr };
      const updatedPass = await passesAPI.setPreassignment(pass.id, data);
      const updatedPasses =
        show?.passes.map((p) => (p.id === updatedPass.id ? updatedPass : p)) ?? [];
      setShow((prev) => (prev ? { ...prev, passes: updatedPasses } : prev));

      const pairs = updatedPasses.filter((p) => p.pass_type === 'pair');
      const currentIndex = pairs.findIndex((p) => p.id === pass.id);
      const next = pairs
        .slice(currentIndex + 1)
        .find((p) => p.status === 'available' && !p.preassigned_dj);

      resetPreassignForm();
      if (next) {
        setPreassignPassId(next.id);
      }
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : 'Failed to set pre-assignment'
      );
    } finally {
      setActionLoading(false);
    }
  };

  const acceptSuggestion = (pass: PassResponse, suggestion: DjSuggestion) => {
    if (suggestMode === 'date') {
      // Guaranteed non-empty — suggestions for this mode only load once a date is set.
      saveSuggestionAndAdvance(pass, suggestion, preassignDate);
      return;
    }

    // Genre mode: only auto-save when a date was already chosen before suggesting.
    if (preassignDate) {
      saveSuggestionAndAdvance(pass, suggestion, preassignDate);
    } else {
      setPreassignIdentity(
        identities.find(
          (i) =>
            i.persona_id === (suggestion.persona_id ?? null) &&
            i.specialty_show_id === (suggestion.specialty_show_id ?? null)
        ) ?? null
      );
      setSuggestMode(null);
      setSuggestions(null);
    }
  };

  const handleRemovePreassignment = async (passId: number) => {
    setActionLoading(true);
    setActionError(null);

    try {
      const updatedPass = await passesAPI.removePreassignment(passId);
      // Patch just this pass into local state instead of re-fetching the whole
      // show — see handlePreassignSubmit for why loadShow() isn't used here.
      setShow((prev) =>
        prev
          ? { ...prev, passes: prev.passes.map((p) => (p.id === updatedPass.id ? updatedPass : p)) }
          : prev
      );
    } catch (err) {
      const apiError = err as APIError;
      setActionError(
        typeof apiError.detail === 'string'
          ? apiError.detail
          : 'Failed to remove pre-assignment'
      );
    } finally {
      setActionLoading(false);
    }
  };

  const formatDate = (dateStr: string): string =>
    formatCalendarDate(dateStr, {
      weekday: 'short',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });

  const formatDateTime = (dateTimeStr: string): string =>
    formatPacific(dateTimeStr, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });

  const formatShowDateTime = (dateStr: string, timeStr: string): string => {
    const [hours, minutes] = timeStr.split(':').map(Number);
    const weekday = formatCalendarDate(dateStr, { weekday: 'long' });
    const monthDayYear = formatCalendarDate(dateStr, { month: 'long', day: 'numeric', year: 'numeric' });
    const period = hours >= 12 ? 'pm' : 'am';
    const hour12 = hours % 12 || 12;
    const time = `${hour12}:${String(minutes).padStart(2, '0')}${period}`;
    return `${weekday}, ${monthDayYear} at ${time}`;
  };

  const formatDateRange = (startDateStr: string, endDateStr: string): string =>
    formatCalendarDateRange(startDateStr, endDateStr);

  const formatAttemptDateTime = (dateTimeStr: string): string => {
    const weekday = formatPacific(dateTimeStr, { weekday: 'long' });
    const monthDayYear = formatPacific(dateTimeStr, { month: 'long', day: 'numeric', year: 'numeric' });
    return `${weekday} ${monthDayYear} at ${formatPacificTime(dateTimeStr)}`;
  };

  const getStatusBadgeClass = (status: string): string => {
    switch (status) {
      case 'draft':
        return 'status-badge status-draft';
      case 'published':
        return 'status-badge status-published';
      case 'closed':
        return 'status-badge status-closed';
      default:
        return 'status-badge';
    }
  };

  const passPairs = show?.passes.filter((t) => t.pass_type === 'pair') || [];
  const staffPasses = show?.passes.filter((t) => t.pass_type === 'staff') || [];
  const isVenueOwner = user?.email ? (show?.venue.owner_emails.includes(user.email) ?? false) : false;
  const userDjName = (user?.profile as PromotionsStaffProfile | null)?.dj_name ?? null;
  const userPersonaIds = (user?.profile as PromotionsStaffProfile | null)?.spinitron_ids ?? [];
  const isOwnPersona = (choice: IdentityChoice): boolean =>
    choice.persona_id != null && userPersonaIds.includes(choice.persona_id);

  // The pass-pair reservation deadline the backend actually enforces — a
  // plain date comparison against `planned_close_date` (see
  // PassService.set_preassignment), not the show date itself. Falls back to
  // the show date when there's no planned close date.
  const maxPreassignDate = show ? show.planned_close_date ?? show.show_date : undefined;

  // Of the checked schedule dates, which fall on or before that deadline —
  // the actual pickable range.
  const scheduleDatesBeforeClose = show
    ? (scheduleDates?.filter((d) => d <= maxPreassignDate!) ?? null)
    : null;

  const reqPhone = show?.guest_list_requirements.requires_phone_number ?? false;
  const emailRequirement = show?.guest_list_requirements.email_address_requirement ?? 'none';
  const includeOnAirEmail = emailRequirement === 'all';
  const includeStaffEmail = emailRequirement !== 'none';

  const renderAlternateDetails = (entry: AlternateEntry) => (
    <>
      <p>
        <strong>Phone:</strong> {formatPhone(entry.staff_phone)}
      </p>
      {includeStaffEmail && (
        <p>
          <strong>Email:</strong> {entry.staff_email}
        </p>
      )}
      <p>
        <strong>Waiting since:</strong> {formatDateTime(entry.priority_at)}
      </p>
    </>
  );
  const staffGuestRequiresName = show?.guest_list_requirements.staff_guest_requires_name ?? false;

  const buildExtras = (phone: string | null, email: string | null): string => {
    const parts: string[] = [];
    if (reqPhone && phone) parts.push(formatPhone(phone));
    if (email) parts.push(email);
    return parts.length > 0 ? ` (${parts.join(', ')})` : '';
  };

  const buildStaffPassLines = (p: typeof staffPasses[number]): string[] => {
    if (!p.staff_name) return [];
    const extras = buildExtras(p.staff_phone, includeStaffEmail ? p.staff_email : null);
    if (!p.has_guest) return [`${p.staff_name} : 1 pass${extras}`];
    if (staffGuestRequiresName && p.guest_name) {
      return [`${p.staff_name} : 1 pass${extras}`, `${p.guest_name} : 1 pass`];
    }
    return [`${p.staff_name} : 1 pair of passes for them and a guest${extras}`];
  };

  const primaryStaffPasses = staffPasses.filter(
    (p) => p.status === 'claimed' && p.guest_of_pass_id == null
  );

  const onAirWinnerLines = passPairs
    .filter((p) => p.status === 'given_away' && p.recipient_name)
    .map((p) => `${p.recipient_name} : 1 pair of passes for them and a guest${buildExtras(p.recipient_phone, includeOnAirEmail ? p.recipient_email : null)}`);
  const staffWinnerLines = [
    ...primaryStaffPasses.flatMap((p) => buildStaffPassLines(p)),
    ...(show?.passes ?? [])
      .filter((p) => p.pass_type === 'tabler' && p.status === 'claimed' && p.staff_name)
      .map(
        (p) =>
          `${p.staff_name} : 1 pass (${KALX_TABLE_NAME})${buildExtras(p.staff_phone, includeStaffEmail ? p.staff_email : null)}`
      ),
  ];
  // Each part of the guest list starts with a heading line (match show_service.py)
  const guestListSections = [
    { heading: 'On-air giveaway winners:', lines: onAirWinnerLines },
    { heading: 'KALX staff:', lines: staffWinnerLines },
  ].filter((section) => section.lines.length > 0);
  const guestListLines = guestListSections.flatMap((section, i) => [
    ...(i > 0 ? [''] : []),
    section.heading,
    ...section.lines,
  ]);

  const introLine = show
    ? `Here are the pass winners for ${show.event_name} on ${show.show_start_date ? formatDateRange(show.show_start_date, show.show_date) : formatShowDateTime(show.show_date, show.show_time!)}. These guests won their passes through KALX radio's on-air giveaway and we'd love to have them attend the show!`
    : '';
  const emptyGuestListLine = show ? `No passes were claimed or given away for ${show.event_name}.` : '';

  const emailGreeting = show ? `Hi ${show.venue.name} team,` : '';
  const emailClosing = 'Thank you so much for partnering with KALX — we really appreciate it!\n\nBest,\nKALX Promotions';

  const failedAttempts = show?.attempts ?? [];

  const handleCopyGuestList = async () => {
    const lines = [
      emailGreeting,
      '',
      ...(guestListLines.length > 0 ? [introLine, ...guestListLines] : [emptyGuestListLine]),
      ...(failedAttempts.length > 0
        ? [
            '',
            "We also announced the show on-air but didn't get any callers.",
            ...failedAttempts.map(
              (a) => `DJ ${a.dj_name} announced the show on ${formatAttemptDateTime(a.attempted_at)}`
            ),
          ]
        : []),
      '',
      emailClosing,
    ];
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopySuccess(true);
      setTimeout(() => setCopySuccess(false), 2000);
    } catch {
      // clipboard API unavailable
    }
  };

  if (loading) {
    return <div className="loading">Loading show details...</div>;
  }

  if (error || !show) {
    return (
      <div className="error">
        <p>Error: {error || 'Show not found'}</p>
        <button onClick={() => loadShow()} className="btn-primary">Retry</button>
      </div>
    );
  }

  return (
    <div className="show-detail" ref={sectionsRef}>
      <div className="show-detail-header">
        <div>
          <h2><EnrichedShowName eventName={show.event_name} bands={show.bands ?? []} /></h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.25rem' }}>
            <span className={getStatusBadgeClass(show.status)}>{show.status}</span>
            {show.co_announce && <span className="co-announce-badge">📢 Co-Announce</span>}
            {show.in_feature_bin && <FeatureBinBadge releases={show.feature_bin_releases} />}
            {show.on_kalx_live && <KalxLiveBadge appearances={show.kalx_live_appearances} />}
          </div>
        </div>
        <div className="header-actions">
          {show.status === 'draft' && (
            <button
              onClick={() => handlePublish()}
              className="btn-primary"
              disabled={actionLoading}
              title="Make this show visible to DJs so they can give away pass pairs on air."
            >
              Publish Show
            </button>
          )}
          {show.status === 'published' && (
            <>
              <button
                onClick={() => setConfirmAction('unpublish')}
                className="btn-primary"
                disabled={actionLoading}
                title="Return this show to draft status, hiding it from DJs."
              >
                Unpublish Show
              </button>
              <button
                onClick={() => setConfirmAction('close')}
                className="btn-primary"
                disabled={actionLoading}
                title="Mark this show as complete. No further pass giveaways or staff claims will be allowed."
              >
                Close Show
              </button>
            </>
          )}
          {show.status === 'closed' && show.show_date >= pacificDateString() && (
            <button
              onClick={() => setConfirmAction('reopen')}
              className="btn-primary"
              disabled={actionLoading}
              title="Re-open this show so pass giveaways and staff claims are allowed again."
            >
              Re-open Show
            </button>
          )}
          <Link
            to={`/promotions/shows/${show.id}/edit`}
            className="btn-primary"
          >
            Edit
          </Link>
          <button
            onClick={() => navigate(-1)}
            className="btn-secondary"
          >
            Back to Shows
          </button>
        </div>
      </div>

      {bandReminderShown && show.status === 'draft' && (
        <BandTagReminder
          promoterName={show.promoter_name}
          venueName={show.venue.name}
          where="detail"
          confirmLabel="Publish anyway"
          onConfirm={() => handlePublish(true)}
          disabled={actionLoading}
        />
      )}

      {actionError && preassignPassId === null && (
        <div className="error-message">{actionError}</div>
      )}

      {show.status === 'closed' && (
        <div className="guest-list-summary" id="guest-list">
          <div className="guest-list-summary-header">
            <h3 className="section-heading">
              Guest List for Venue
              <SectionLink anchor="guest-list" title="Guest List for Venue" />
            </h3>
            <div className="guest-list-summary-actions">
              {show.close_notifications_pending && (
                <button
                  onClick={() => setConfirmAction('notify')}
                  className="btn-primary btn-small"
                  disabled={actionLoading}
                >
                  Notify Staff and Alternates
                </button>
              )}
              {show.track_pass_call_in && !show.passes_called_in_at && (
                <button
                  onClick={() => handlePassCallIn(true)}
                  className="btn-primary btn-small"
                  disabled={actionLoading}
                >
                  Mark Passes Called In
                </button>
              )}
              {(guestListLines.length > 0 || failedAttempts.length > 0) && (
                <button onClick={handleCopyGuestList} className="btn-secondary btn-small">
                  {copySuccess ? 'Copied!' : 'Copy'}
                </button>
              )}
            </div>
          </div>
          {show.close_notifications_pending && (
            <p className="field-hint">
              Staff with a +1 and alternates haven't been told the outcome yet.
            </p>
          )}
          {show.close_notifications_sent_at && (
            <p className="field-hint">
              Notifications sent {formatAttemptDateTime(show.close_notifications_sent_at)}
              {show.close_notifications_sent_by ? ` by ${show.close_notifications_sent_by}` : ''}
            </p>
          )}
          {show.track_pass_call_in && (
            show.passes_called_in_at ? (
              <p className="field-hint">
                Passes called in {formatAttemptDateTime(show.passes_called_in_at)}
                {show.passes_called_in_by ? ` by ${show.passes_called_in_by}` : ''}
                {' '}(
                <button
                  type="button"
                  onClick={() => handlePassCallIn(false)}
                  className="inline-link-button"
                  disabled={actionLoading}
                >
                  Undo
                </button>
                )
              </p>
            ) : (
              <p className="field-hint">Passes haven't been called in to the venue yet.</p>
            )
          )}
          <p className="guest-list-greeting">{emailGreeting}</p>
          {guestListLines.length > 0 ? (
            <>
              <p className="guest-list-intro">{introLine}</p>
              <pre className="guest-list-text">{guestListLines.join('\n')}</pre>
            </>
          ) : (
            <p className="guest-list-empty">{emptyGuestListLine}</p>
          )}
          {failedAttempts.length > 0 && (
            <div className="guest-list-attempts">
              <p>We also announced the show on-air but didn't get any callers.</p>
              <ul>
                {failedAttempts.map((attempt) => (
                  <li key={attempt.id}>
                    DJ {attempt.dj_name} announced the show on {formatAttemptDateTime(attempt.attempted_at)}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="guest-list-closing" style={{ whiteSpace: 'pre-line' }}>{emailClosing}</p>
        </div>
      )}

      {show.status === 'closed' && alternates.length > 0 && (
        <div className="guest-list-summary" id="alternates">
          <div className="guest-list-summary-header">
            <h3 className="section-heading">
              Alternates ({alternates.length})
              <SectionLink anchor="alternates" title="Alternates" />
            </h3>
          </div>
          <p>These staff were still on the alternate list when the show closed. They are not on the guest list.</p>
          <AlternateQueueList
            entries={alternates}
            renderDetails={renderAlternateDetails}
            hideDivider
          />
        </div>
      )}

      {show.status === 'closed' && waitingGuests.length > 0 && (
        <div className="guest-list-summary" id="waiting-guests">
          <div className="guest-list-summary-header">
            <h3 className="section-heading">
              Guests still waiting ({waitingGuests.length})
              <SectionLink anchor="waiting-guests" title="Guests still waiting" />
            </h3>
          </div>
          <p>These +1 guests were still on the alternate list when the show closed. They are not on the guest list.</p>
          <WaitingGuestsList guests={waitingGuests} heading="Guests" />
        </div>
      )}

      {show.status === 'closed' && (show.venue.pass_call_instructions || show.venue.contacts.length > 0 || show.venue.contacts_hidden) && (
        <div className="show-info">
          {show.venue.pass_call_instructions && (
            <div className="info-section" id="call-in-instructions">
              <h3 className="section-heading">
                Venue Call-In Instructions
                <SectionLink anchor="call-in-instructions" title="Venue Call-In Instructions" />
              </h3>
              <p style={{ whiteSpace: 'pre-wrap' }}>{show.venue.pass_call_instructions}</p>
            </div>
          )}
          {(show.venue.contacts.length > 0 || show.venue.contacts_hidden) && (
            <div className="info-section" id="venue-contacts">
              <h3 className="section-heading">
                Venue Contact{show.venue.contacts.length === 1 ? '' : 's'}
                <SectionLink anchor="venue-contacts" title="Venue Contacts" />
              </h3>
              <RepOnlyContacts
                noun="venue"
                reps={venueReps(show.venue)}
                restricted={show.venue.contacts_restricted}
                hidden={show.venue.contacts_hidden}
              >
                {show.venue.contacts.map((contact) => (
                  <dl key={contact.id}>
                    {contact.name && <><dt>Name:</dt><dd>{contact.name}</dd></>}
                    {contact.title && <><dt>Title:</dt><dd>{contact.title}</dd></>}
                    {contact.email && <><dt>Email:</dt><dd>{contact.email}</dd></>}
                    {contact.phone && <><dt>Phone:</dt><dd>{contact.phone}</dd></>}
                  </dl>
                ))}
              </RepOnlyContacts>
            </div>
          )}
        </div>
      )}

      <ShowInfoCards show={show} staffInstructionsNote="(shown only to staff)" />

      <div className="passes-section" id="pass-pairs">
        <h3 className="section-heading">
          Pass Pairs ({show.available_pair_count}/{show.num_pass_pairs} available)
          <Tooltip text="On-air giveaway pairs — each pair admits 2 people. DJs give these away on air." />
          <SectionLink anchor="pass-pairs" title="Pass Pairs" />
        </h3>
        {isVenueOwner && userDjName && (
          <p className="field-hint">
            As a KALX promotions rep for this venue, you cannot pre-assign pass pairs to your own DJ name ({userDjName}).
          </p>
        )}
        <div className="passes-list">
          {passPairs.map((pass) => (
            <div key={pass.id} className="pass-card">
              <div className="pass-header">
                <span className="pass-status">{pass.status}</span>
              </div>

              {pass.status === 'given_away' && (
                <div className="pass-details">
                  <p>
                    <strong>Winner:</strong> {pass.recipient_name}
                  </p>
                  <p>
                    <strong>Phone:</strong> {formatPhone(pass.recipient_phone)}
                  </p>
                  <p>
                    <strong>DJ:</strong> {pass.given_away_by_dj}
                  </p>
                  <p>
                    <strong>Given away:</strong>{' '}
                    {pass.given_away_at && formatDateTime(pass.given_away_at)}
                  </p>
                </div>
              )}

              {pass.status === 'available' && (
                <div className="pass-details">
                  {pass.preassigned_dj ? (
                    <div className="preassignment-info">
                      <p>
                        <strong>Pre-assigned to:</strong> {pass.preassigned_dj}
                      </p>
                      <p>
                        <strong>Date:</strong>{' '}
                        {pass.preassigned_date &&
                          formatDate(pass.preassigned_date)}
                      </p>
                      <button
                        onClick={() => handleRemovePreassignment(pass.id)}
                        className="btn-small btn-danger"
                        disabled={actionLoading}
                      >
                        Remove Pre-assignment
                      </button>
                    </div>
                  ) : preassignPassId === pass.id ? (
                    <div className="preassignment-form">
                      {actionError && (
                        <div className="error-message">{actionError}</div>
                      )}
                      {suggestMode === null && (
                        <>
                          <IdentityPicker
                            options={identities}
                            value={preassignIdentity}
                            onChange={setPreassignIdentity}
                            disabled={actionLoading}
                            placeholder="DJ or show"
                            aria-label="Pre-assign to"
                          />
                          {scheduleLoading && (
                            <p className="field-hint">Checking on-air schedule…</p>
                          )}
                          {scheduleDates !== null && scheduleDates.length === 0 && (
                            <p className="field-hint">
                              No scheduled on-air dates found for {preassignIdentity?.name} in the next
                              ~8 weeks. You can still pick a date below.
                            </p>
                          )}
                          {scheduleDates !== null &&
                            scheduleDates.length > 0 &&
                            scheduleDatesBeforeClose?.length === 0 && (
                              <p className="field-hint">
                                {preassignIdentity?.name} has upcoming on-air dates, but none
                                before this show closes on {formatDate(maxPreassignDate!)}. You can
                                still pick a date below.
                              </p>
                            )}
                          <DatePicker
                            value={preassignDate}
                            onChange={setPreassignDate}
                            max={maxPreassignDate}
                            disabled={actionLoading}
                            isDateDisabled={
                              scheduleDates && scheduleDates.length > 0
                                ? (date) => !scheduleDates.includes(formatDateValue(date))
                                : undefined
                            }
                          />
                          {preassignDate && preassignLeave && isOnLeave(preassignLeave, preassignDate) ? (
                            <p className="field-warning">
                              {preassignIdentity?.name} is on leave of absence{' '}
                              {formatLeave(preassignLeave)}, so they probably won't be on air on{' '}
                              {formatDate(preassignDate)}. Only save this if you're sure that's
                              correct.
                            </p>
                          ) : (
                            scheduleDates !== null &&
                            preassignDate &&
                            !scheduleDates.includes(preassignDate) &&
                            (talkShowDates[preassignDate] ? (
                              <p className="field-warning">
                                {preassignIdentity?.name} hosts {talkShowDates[preassignDate]} (Talk
                                &amp; Info Show) on {formatDate(preassignDate)}, so assign it to the
                                show instead.
                              </p>
                            ) : (
                              <p className="field-warning">
                                The on-air schedule doesn't show {preassignIdentity?.name} scheduled
                                on {formatDate(preassignDate)}. Only save this if you're sure that's
                                correct.
                              </p>
                            ))
                          )}
                          <button
                            onClick={() => handlePreassignSubmit(pass.id)}
                            className="btn-small btn-primary"
                            disabled={actionLoading}
                          >
                            Save
                          </button>
                          <button
                            onClick={() => setSuggestMode('choose')}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Suggest…
                          </button>
                          <button
                            onClick={resetPreassignForm}
                            className="btn-small btn-secondary"
                            disabled={actionLoading}
                          >
                            Cancel
                          </button>
                        </>
                      )}

                      {suggestMode === 'choose' && (
                        <div className="suggest-panel">
                          <p className="field-hint">How should we suggest DJs?</p>
                          <button
                            onClick={() => setSuggestMode('date')}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Suggest DJs by date
                          </button>
                          <button
                            onClick={() => setSuggestMode('genre')}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Suggest DJs by genre
                          </button>
                          <button
                            onClick={() => setSuggestMode(null)}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Back
                          </button>
                          <button
                            onClick={resetPreassignForm}
                            className="btn-small btn-secondary"
                            disabled={actionLoading}
                          >
                            Cancel
                          </button>
                        </div>
                      )}

                      {suggestMode === 'date' && (
                        <div className="suggest-panel">
                          {!preassignDate ? (
                            <>
                              <p className="field-hint">
                                Pick a date to see who's on-air that day.
                              </p>
                              <DatePicker
                                value={preassignDate}
                                onChange={setPreassignDate}
                                min={formatDateValue(new Date())}
                                max={maxPreassignDate}
                                disabled={actionLoading}
                              />
                            </>
                          ) : (
                            <>
                              <p className="field-hint">
                                On-air {formatDate(preassignDate)}:
                              </p>
                              {suggestLoading && (
                                <p className="field-hint">Loading suggestions…</p>
                              )}
                              {suggestError && (
                                <div className="error-message">{suggestError}</div>
                              )}
                              {!suggestLoading && suggestions && suggestions.length === 0 && (
                                <p className="field-hint">
                                  No DJs or specialty shows scheduled on this date.
                                </p>
                              )}
                              {!suggestLoading && suggestions && suggestions.length > 0 && (
                                <ul className="autocomplete-list suggestion-list">
                                  {suggestions.map((s) => (
                                    <li
                                      key={`${s.persona_id ?? ''}:${s.specialty_show_id ?? ''}`}
                                      className="autocomplete-item"
                                      onClick={() => acceptSuggestion(pass, s)}
                                    >
                                      <span>{s.name}</span>
                                      <span
                                        className={
                                          s.is_specialty ? 'specialty-show-badge' : 'dj-name-badge'
                                        }
                                      >
                                        {s.is_specialty ? specialtyShowLabel(s.specialty_category) : 'DJ'}
                                      </span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                              <button
                                onClick={() => {
                                  setPreassignDate('');
                                  setSuggestions(null);
                                }}
                                className="btn-small"
                                disabled={actionLoading}
                              >
                                Pick a different date
                              </button>
                            </>
                          )}
                          <button
                            onClick={() => {
                              setSuggestMode('choose');
                              setSuggestions(null);
                              setSuggestError(null);
                            }}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Back
                          </button>
                          <button
                            onClick={resetPreassignForm}
                            className="btn-small btn-secondary"
                            disabled={actionLoading}
                          >
                            Cancel
                          </button>
                        </div>
                      )}

                      {suggestMode === 'genre' && (
                        <div className="suggest-panel">
                          <p className="field-hint">
                            Sublist DJs whose liked genres match this show
                            {show?.genre && show.genre.length > 0
                              ? ` (${show.genre.join(', ')})`
                              : ''}
                            :
                          </p>
                          {suggestLoading && (
                            <p className="field-hint">Loading suggestions…</p>
                          )}
                          {suggestError && <div className="error-message">{suggestError}</div>}
                          {!suggestLoading && suggestions && suggestions.length === 0 && (
                            <p className="field-hint">
                              {show?.genre && show.genre.length > 0
                                ? 'No Sublist DJs have a genre match for this show.'
                                : 'This show has no genres set, so there is nothing to match.'}
                            </p>
                          )}
                          {!suggestLoading && suggestions && suggestions.length > 0 && (
                            <ul className="autocomplete-list suggestion-list">
                              {suggestions.map((s) => (
                                <li
                                  key={`${s.persona_id ?? ''}:${s.specialty_show_id ?? ''}`}
                                  className="autocomplete-item"
                                  onClick={() => acceptSuggestion(pass, s)}
                                >
                                  <span>
                                    {s.name}
                                    {s.matched_genres.length > 0 && (
                                      <span className="matched-genres">
                                        {' '}
                                        ({s.matched_genres.join(', ')})
                                      </span>
                                    )}
                                  </span>
                                  {s.on_leave && (
                                    <span className="leave-badge">On leave {formatLeave(s)}</span>
                                  )}
                                  <span
                                    className={
                                      s.is_specialty ? 'specialty-show-badge' : 'dj-name-badge'
                                    }
                                  >
                                    {s.is_specialty ? specialtyShowLabel(s.specialty_category) : 'DJ'}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          )}
                          {!preassignDate && suggestions && suggestions.length > 0 && (
                            <p className="field-hint">
                              No date set yet — picking a suggestion fills in the name; you'll
                              still need to pick a date and save.
                            </p>
                          )}
                          <button
                            onClick={() => {
                              setSuggestMode('choose');
                              setSuggestions(null);
                              setSuggestError(null);
                            }}
                            className="btn-small"
                            disabled={actionLoading}
                          >
                            Back
                          </button>
                          <button
                            onClick={resetPreassignForm}
                            className="btn-small btn-secondary"
                            disabled={actionLoading}
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                    </div>
                  ) : show.status === 'closed' ? (
                    <p className="pass-unavailable-note">Show is closed</p>
                  ) : (
                    <button
                      onClick={() => setPreassignPassId(pass.id)}
                      className="btn-small"
                      disabled={actionLoading}
                      title="Reserve this pass pair for a specific DJ on a chosen date. They will see it highlighted in their giveaway history."
                    >
                      Pre-assign to DJ
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {confirmAction && (
        <ConfirmModal
          action={confirmAction}
          show={show}
          userEmail={user?.email ?? null}
          alternateCount={alternates.length}
          waitingGuestCount={waitingGuests.length}
          onConfirm={handleConfirmedAction}
          onCancel={() => setConfirmAction(null)}
        />
      )}

      {show.attempts.length > 0 && (
        <div className="passes-section" id="on-air-attempts">
          <h3 className="section-heading">
            On-Air Attempts With No Callers ({show.attempts.length})
            <SectionLink anchor="on-air-attempts" title="On-Air Attempts With No Callers" />
          </h3>
          <div className="passes-list">
            {show.attempts.map((attempt) => (
              <div key={attempt.id} className="pass-card">
                <p>
                  <strong>DJ:</strong> {attempt.dj_name}
                </p>
                <p>
                  <strong>At:</strong> {formatDateTime(attempt.attempted_at)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {show.lottery_enabled && lotteryStatus && (
        <div className="passes-section" id="lottery">
          <h3 className="section-heading">
            Lottery
            <SectionLink anchor="lottery" title="Lottery" />
          </h3>
          {lotteryStatus.is_active ? (
            <div className="lottery-banner">
              Lottery is open. Closes:{' '}
              {lotteryStatus.deadline
                ? formatPacific(lotteryStatus.deadline, {
                    month: 'short',
                    day: 'numeric',
                    hour: 'numeric',
                    minute: '2-digit',
                  })
                : '—'}
            </div>
          ) : (
            <p className="field-hint">Lottery window has closed.</p>
          )}

          <div style={{ display: 'flex', gap: '2rem', flexWrap: 'wrap', marginTop: '1rem' }}>
            <div style={{ flex: 1, minWidth: '200px' }}>
              <h4 style={{ marginBottom: '0.5rem' }}>
                Staff Entries ({lotteryStatus.staff_entry_count})
              </h4>
              {(lotteryStatus.all_staff_entries ?? []).length === 0 ? (
                <p className="field-hint">No staff entries yet.</p>
              ) : (
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {(lotteryStatus.all_staff_entries ?? []).map((e) => (
                    <li key={e.id} style={{ marginBottom: '0.25rem' }}>
                      {e.staff_name ?? `Staff #${e.staff_id}`}
                      {e.has_guest && (
                        <span style={{ color: '#666', fontSize: '0.9em' }}>
                          {' '}+ {e.guest_name ? e.guest_name : 'guest'}
                          {e.guest_fallback === 'release' && ' (only with guest)'}
                          {waitingFallbackNote(e.guest_fallback)}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div style={{ flex: 1, minWidth: '200px' }}>
              <h4 style={{ marginBottom: '0.5rem' }}>
                DJ Entries ({lotteryStatus.dj_entry_count})
              </h4>
              {(lotteryStatus.all_dj_entries ?? []).length === 0 ? (
                <p className="field-hint">No DJ entries yet.</p>
              ) : (
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {(lotteryStatus.all_dj_entries ?? []).map((e) => (
                    <li key={e.id} style={{ marginBottom: '0.25rem' }}>
                      {e.dj_name}
                      {e.assignment_date && (
                        <span style={{ color: '#666', fontSize: '0.9em' }}>
                          {' '}({e.assignment_date})
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="passes-section" id="staff-passes">
        <h3 className="section-heading">
          Staff Passes ({staffPasses.filter((p) => p.status === 'claimed').length}/{staffPasses.length} claimed)
          <Tooltip text="Staff passes allow KALX staff to attend the show. These are separate from the on-air giveaway pairs and claimed directly by staff members." />
          <SectionLink anchor="staff-passes" title="Staff Passes" />
        </h3>
        <div className="passes-list">
          {staffPasses.map((pass) => {
            // A +1 guest hold is claimed in the staff member's name, but it's
            // their guest's tentative spot, not a second pass for them.
            const isGuestHold = pass.status === 'claimed' && pass.guest_of_pass_id != null;
            const guestOf = isGuestHold
              ? staffPasses.find((p) => p.id === pass.guest_of_pass_id) ?? null
              : null;
            return (
              <div key={pass.id} className="pass-card">
                <div className="pass-header">
                  <span className="pass-status">{isGuestHold ? '+1 guest hold' : pass.status}</span>
                </div>

                {isGuestHold && (
                  <div className="pass-details">
                    <p>
                      <strong>+1 guest of:</strong> {guestOf?.staff_name ?? pass.staff_name}
                      {guestOf?.guest_name ? ` (${guestOf.guest_name})` : ''}
                    </p>
                    <p className="pass-guest-note">
                      <em>{show.status === 'closed' ? 'Confirmed' : 'Not confirmed until the show closes'}</em>
                    </p>
                  </div>
                )}

                {pass.status === 'claimed' && !isGuestHold && (
                  <div className="pass-details">
                    <p>
                      <strong>Claimed by:</strong> {pass.staff_name}
                      {pass.staff_on_leave && (
                        <>
                          {' '}
                          <span
                            className="leave-badge"
                            title="Their leave of absence covers this show, so they may not attend."
                          >
                            On leave{' '}
                            {formatLeave({ loa_start: pass.staff_loa_start, loa_end: pass.staff_loa_end })}
                          </span>
                        </>
                      )}
                    </p>
                    {pass.has_guest && (
                      <p className="pass-guest-note">
                        +1 guest reserved
                        {pass.guest_name ? `: ${pass.guest_name}` : ''}
                        {show.status !== 'closed' && pass.guest_fallback === 'release' ? " (staff will release if guest can't attend)" : ''}
                        {show.status !== 'closed' && seatedFallbackNote(pass.guest_fallback)}
                        {' '}— <em>{show.close_notifications_pending
                            ? "not confirmed yet, staff hasn't been emailed"
                            : show.status === 'closed'
                              ? 'confirmed'
                              : 'not confirmed until show closes'}</em>
                      </p>
                    )}
                    {pass.guest_waiting && (
                      <p className="pass-guest-note">
                        {show.status === 'closed' ? (
                          <>
                            +1 guest didn't get a pass
                            {pass.guest_name ? `: ${pass.guest_name}` : ''}
                            {show.close_notifications_pending ? " — staff hasn't been emailed" : ''}
                          </>
                        ) : (
                          <>
                            +1 guest on the alternate list
                            {pass.guest_name ? `: ${pass.guest_name}` : ''}
                            {pass.guest_position ? ` (guest #${pass.guest_position})` : ''}
                            {pass.guest_fallback === 'wait_then_release'
                              ? " — staff's pass is released if they don't have one at close"
                              : ''}
                          </>
                        )}
                      </p>
                    )}
                    <p>
                      <strong>Phone:</strong> {formatPhone(pass.staff_phone)}
                    </p>
                    <p>
                      <strong>Claimed:</strong>{' '}
                      {pass.claimed_at && formatDateTime(pass.claimed_at)}
                    </p>
                  </div>
                )}

                {pass.status === 'available' && (
                  <div className="pass-details">
                    <p>{show.status === 'closed' ? 'Unavailable' : 'Available for staff to claim'}</p>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {show.status !== 'closed' && (
          <AlternateQueueList
            entries={alternates}
            renderDetails={renderAlternateDetails}
            onRemove={show.status === 'published' ? setAlternateToRemove : undefined}
            removingId={removingAlternateId}
          />
        )}
        {show.status !== 'closed' && (
          <WaitingGuestsList
            guests={waitingGuests}
            onRemove={
              show.status === 'published'
                ? (guest) =>
                    setGuestToRemove({
                      passId: guest.pass_id,
                      guestName: guest.guest_name,
                      hostName: guest.host_name,
                    })
                : undefined
            }
            removingPassId={removingGuestPassId}
          />
        )}
      </div>

      <TablerPassesSection
        anchor="tabler-passes"
        show={show}
        mode="promotions"
        myEmail={user?.email ?? null}
        onChanged={() => loadShow(true)}
      />

      {guestToRemove && (
        <div className="modal-overlay" onClick={() => setGuestToRemove(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Remove Guest</h3>
              <button className="btn-close" onClick={() => setGuestToRemove(null)}>×</button>
            </div>
            <p>
              Remove <strong>{guestToRemove.guestName || 'the +1 guest'}</strong> from{' '}
              {guestToRemove.hostName ?? 'this staff member'}'s pass? They will keep their own
              pass and will be emailed that you removed their guest.
            </p>
            <div className="form-actions" style={{ marginTop: '1rem' }}>
              <button onClick={() => setGuestToRemove(null)} className="btn-secondary">
                Cancel
              </button>
              <button onClick={handleRemoveGuest} className="btn-danger">
                Remove
              </button>
            </div>
          </div>
        </div>
      )}

      {alternateToRemove && (
        <div className="modal-overlay" onClick={() => setAlternateToRemove(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Remove Alternate</h3>
              <button className="btn-close" onClick={() => setAlternateToRemove(null)}>×</button>
            </div>
            <p>
              Remove <strong>{alternateToRemove.staff_name}</strong> (alternate #
              {alternateToRemove.position}) from the staff pass alternate list? They will be
              emailed that you removed them.
            </p>
            <div className="form-actions" style={{ marginTop: '1rem' }}>
              <button onClick={() => setAlternateToRemove(null)} className="btn-secondary">
                Cancel
              </button>
              <button onClick={handleRemoveAlternate} className="btn-danger">
                Remove
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default ShowDetail;
