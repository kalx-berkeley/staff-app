import { useState, useEffect, useRef } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { showsAPI, venuesAPI, venuesMyAPI, promotersAPI } from '../api';
import { Tooltip, BandAnnotator, BandTagReminder, DatePicker, DescriptionCheckFeedback, useDescriptionCheck } from '../components';
import { formatPhone } from '../../common/utils';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import { MAX_ATTEMPTS, MusicBrainzBusyError, retryWhileBusy } from '../musicBrainzRetry';
import type { ShowCreate, ShowUpdate, ShowBand, MusicBrainzArtist, VenueResponse, AgeRestriction, MovieRating, PassResponse, PromoterResponse, PassAdjustmentResult, VenueType, WheelchairAccessible } from '../types';
import { DEFAULT_TABLER_OPEN_DAYS, DEFAULT_TABLER_PASSES, KALX_TABLE_NAME, MAX_STAFF_PASSES, MOVIE_RATING_LABELS, bandTagReminderApplies } from '../utils';
import type { APIError, ValidationError } from '../../common/types';
import EnteredWinnersSection from './EnteredWinnersSection';
import {
  enteredWinnersError,
  freePassesAfterAdjustment,
  toOnAirPayload,
  toStaffPayload,
} from './enteredWinners';
import type { OnAirWinnerRow, StaffWinnerRow } from './enteredWinners';
import { describeDayOffset, formatClockTime } from './splitShow';
import { showDefaults, type ShowDefaults } from './showDefaults';
import { addCalendarDays, calendarDaysBetween, formatCalendarDate, pacificDateString } from '../../common/dateTime';

interface DeleteConfirmModalProps {
  eventName: string;
  passes: PassResponse[];
  onConfirm: () => void;
  onCancel: () => void;
}

const DeleteConfirmModal = ({ eventName, passes, onConfirm, onCancel }: DeleteConfirmModalProps) => {
  const givenAwayPasses = passes.filter((p) => p.pass_type === 'pair' && p.status === 'given_away');
  const claimedPasses = passes.filter((p) => p.pass_type === 'staff' && p.status === 'claimed');
  const preassignedPasses = passes.filter((p) => p.pass_type === 'pair' && p.preassigned_dj);
  const hasContactWarning = givenAwayPasses.length > 0 || claimedPasses.length > 0;
  const hasPreassignWarning = preassignedPasses.length > 0;

  return (
    <div className="modal-overlay" onClick={onCancel}>
      <div className="modal-content" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3>Delete Show</h3>
          <button className="btn-close" onClick={onCancel}>×</button>
        </div>
        <p>
          Are you sure you want to delete <strong>{eventName}</strong>? It moves to
          Deleted Shows on the pass giveaway&apos;s Admin page, where a promotions admin can
          restore it as a draft.
        </p>

        {hasContactWarning && (
          <div className="error-message" style={{ marginBottom: '1rem' }}>
            <strong>Action required:</strong> This show has passes that have already been
            distributed. You will need to personally contact the following people to let
            them know the show has been cancelled. The show's KALX promotions reps will
            also receive an email notification.
            {givenAwayPasses.length > 0 && (
              <>
                <p style={{ marginTop: '0.5rem', marginBottom: '0.25rem' }}><strong>On-air winners:</strong></p>
                <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>
                  {givenAwayPasses.map((p) => (
                    <li key={p.id}>
                      {p.recipient_name} ({formatPhone(p.recipient_phone)})
                      {p.given_away_by_dj ? ` — given by ${p.given_away_by_dj}` : ''}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {claimedPasses.length > 0 && (
              <>
                <p style={{ marginTop: '0.5rem', marginBottom: '0.25rem' }}><strong>Staff who claimed passes:</strong></p>
                <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>
                  {claimedPasses.map((p) => (
                    <li key={p.id}>{p.staff_name} ({formatPhone(p.staff_phone)})</li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}

        {hasPreassignWarning && (
          <div className="error-message" style={{ marginBottom: '1rem', background: '#fff3cd', borderColor: '#ffc107', color: '#856404' }}>
            <strong>Heads up:</strong> The following DJs have passes pre-assigned for this show.
            They may be planning to give away tickets on an upcoming air shift. Please notify them
            that this show has been cancelled.
            <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.25rem' }}>
              {preassignedPasses.map((p) => (
                <li key={p.id}>
                  {p.preassigned_dj}
                  {p.preassigned_date ? ` (assigned for ${p.preassigned_date})` : ''}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="form-actions" style={{ marginTop: '1rem' }}>
          <button onClick={onCancel} className="btn-secondary">Cancel</button>
          <button onClick={onConfirm} className="btn-danger">Delete Show</button>
        </div>
      </div>
    </div>
  );
};

interface PassAdjustmentModalProps {
  eventName: string;
  adjustment: PassAdjustmentResult;
  onClose: () => void;
}

const PassAdjustmentModal = ({ eventName, adjustment, onClose }: PassAdjustmentModalProps) => (
  <div className="modal-overlay" onClick={onClose}>
    <div className="modal-content" onClick={(e) => e.stopPropagation()}>
      <div className="modal-header">
        <h3>Pass Count Reduced — Action Required</h3>
        <button className="btn-close" onClick={onClose}>×</button>
      </div>
      <p>
        The number of passes for <strong>{eventName}</strong> was reduced. The following
        people have been affected. A notification email has been sent to the show's KALX
        promotions reps. Please contact these individuals to let them know.
      </p>
      {adjustment.affected_djs.length > 0 && (
        <div style={{ marginBottom: '1rem' }}>
          <strong>DJs whose pre-assigned passes have been removed:</strong>
          <ul style={{ margin: '0.25rem 0 0', paddingLeft: '1.25rem' }}>
            {adjustment.affected_djs.map((dj, i) => (
              <li key={i}>{dj}</li>
            ))}
          </ul>
        </div>
      )}
      {adjustment.affected_staff.length > 0 && (
        <div style={{ marginBottom: '1rem' }}>
          <strong>Staff members who no longer have a claimed pass:</strong>
          <ul style={{ margin: '0.25rem 0 0', paddingLeft: '1.25rem' }}>
            {adjustment.affected_staff.map((s, i) => (
              <li key={i}>
                {s.name}
                {s.phone ? ` (${formatPhone(s.phone)})` : ''}
                {s.email ? ` — ${s.email}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="form-actions" style={{ marginTop: '1rem' }}>
        <button onClick={onClose} className="btn-primary">Understood</button>
      </div>
    </div>
  </div>
);

/** The 409 the server sends when a save would release claimed tabler passes. */
interface TablerReleaseConflict {
  code: 'tabler_claims_released';
  message: string;
  tablers: string[];
}

const isTablerReleaseConflict = (detail: unknown): detail is TablerReleaseConflict =>
  typeof detail === 'object' &&
  detail !== null &&
  !Array.isArray(detail) &&
  (detail as { code?: string }).code === 'tabler_claims_released';

interface TablerReleaseModalProps {
  tablers: string[];
  onConfirm: () => void;
  onCancel: () => void;
}

const TablerReleaseModal = ({ tablers, onConfirm, onCancel }: TablerReleaseModalProps) => (
  <div className="modal-overlay" onClick={onCancel}>
    <div className="modal-content" onClick={(e) => e.stopPropagation()}>
      <div className="modal-header">
        <h3>Release Tabler Passes?</h3>
        <button className="btn-close" onClick={onCancel}>×</button>
      </div>
      <p>
        Saving releases the tabler {tablers.length === 1 ? 'pass' : 'passes'} for the{' '}
        {KALX_TABLE_NAME} that {tablers.length === 1 ? 'this person has' : 'these people have'}{' '}
        claimed. {tablers.length === 1 ? "They'll" : "Each of them will"} get an email.
      </p>
      <ul style={{ margin: '0 0 1rem', paddingLeft: '1.25rem' }}>
        {tablers.map((name, i) => (
          <li key={i}>{name}</li>
        ))}
      </ul>
      <div className="form-actions">
        <button onClick={onCancel} className="btn-secondary">Cancel</button>
        <button onClick={onConfirm} className="btn-danger">Release and Save</button>
      </div>
    </div>
  </div>
);

// Genres are stored lower case, so this shows as "film"
const MOVIE_THEATER_GENRE = 'film';

const ShowForm = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const isEditing = !!id;

  const [venues, setVenues] = useState<VenueResponse[]>([]);
  const [promotersList, setPromotersList] = useState<PromoterResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [passAdjustment, setPassAdjustment] = useState<PassAdjustmentResult | null>(null);
  const [eventNameSnapshot, setEventNameSnapshot] = useState('');
  const [showPasses, setShowPasses] = useState<PassResponse[]>([]);
  const [showMineOnly, setShowMineOnly] = useState(true);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const venueToggleMounted = useRef(false);

  const descriptionCheck = useDescriptionCheck();

  // What to say about the genre suggestion, next to the Genre label
  const [genreLookupStatus, setGenreLookupStatus] = useState('');
  const genreLookupAbortRef = useRef<AbortController | null>(null);
  const [knownGenres, setKnownGenres] = useState<string[]>([]);
  const [bands, setBands] = useState<ShowBand[]>([]);

  // Form fields
  const [eventName, setEventName] = useState('');
  usePageTitle(`${isEditing ? `Edit ${eventName || 'Show'}` : 'New Show'} · Promotions`);
  const [genres, setGenres] = useState<string[]>([]);
  const [genreInput, setGenreInput] = useState('');
  const [venueId, setVenueId] = useState<number | ''>('');
  const [promoterId, setPromoterId] = useState<number | null>(null);
  const [showDate, setShowDate] = useState('');
  const [showTime, setShowTime] = useState('19:00');
  const [showStartDate, setShowStartDate] = useState('');
  const [isMultiDay, setIsMultiDay] = useState(false);
  const [onAirDescription, setOnAirDescription] = useState('');
  const [callerSpecialInstructions, setCallerSpecialInstructions] = useState('');
  const [staffInstructions, setStaffInstructions] = useState('');
  // The selected venue's type decides whether the show has an age
  // restriction or a movie rating
  const [venueType, setVenueType] = useState<VenueType>('music');
  const [ageRestriction, setAgeRestriction] = useState<AgeRestriction>('all_ages');
  const [movieRating, setMovieRating] = useState<MovieRating>('NR');
  const [wheelchairAccessible, setWheelchairAccessible] = useState<WheelchairAccessible>('yes');
  const [numPassPairs, setNumPassPairs] = useState<number>(1);
  const [storedStaffPassAdjustment, setStoredStaffPassAdjustment] = useState<number>(0);
  // A show loaded with no staff passes (such as the on-air half of a split
  // show) keeps none when its pair count changes, until the adjustment is changed.
  const [keepNoStaffPasses, setKeepNoStaffPasses] = useState(false);
  const setStaffPassAdjustment = (n: number) => {
    setStoredStaffPassAdjustment(n);
    setKeepNoStaffPasses(false);
  };
  // The adjustment is kept when the pass pair count changes, so the total follows
  // the pairs, but it can't drop below 0 when pairs are reduced.
  const staffPassAdjustment = keepNoStaffPasses
    ? -numPassPairs
    : Math.max(storedStaffPassAdjustment, -numPassPairs);
  const totalStaffPasses = numPassPairs + staffPassAdjustment;
  const [plannedCloseDate, setPlannedCloseDate] = useState('');
  const [plannedCloseTime, setPlannedCloseTime] = useState('');
  const [autoClose, setAutoClose] = useState(true);
  const [coAnnounce, setCoAnnounce] = useState(false);
  const [storedTablerPasses, setStoredTablerPasses] = useState<number>(DEFAULT_TABLER_PASSES);
  // Whether the count was loaded or typed, rather than the default
  const [tablerPassesChosen, setTablerPassesChosen] = useState(false);
  const setTablerPasses = (n: number) => {
    setStoredTablerPasses(n);
    setTablerPassesChosen(true);
  };
  // Tabler passes come out of the staff passes, so there can't be more of them
  const tablerPasses = coAnnounce ? Math.min(storedTablerPasses, totalStaffPasses) : 0;
  const tablerPassesLowered =
    coAnnounce && tablerPassesChosen && storedTablerPasses > totalStaffPasses;
  // Only students can hold the tabler passes; only saved with tabler passes
  const [studentsOnlyTablers, setStudentsOnlyTablers] = useState(false);
  const [savedStudentsOnlyTablers, setSavedStudentsOnlyTablers] = useState(false);
  const [tablerConflict, setTablerConflict] = useState<{ tablers: string[]; publish: boolean } | null>(null);
  // Days before the close that tabler passes open to all Staffers. Limited
  // to the days until the close; the default follows the close until it's typed.
  const [storedTablerOpenDays, setStoredTablerOpenDays] = useState<number>(DEFAULT_TABLER_OPEN_DAYS);
  const [tablerOpenDaysTyped, setTablerOpenDaysTyped] = useState(false);
  // The saved show's co-announce, days and close, so an edit that changes none
  // of them keeps a stored value that's now over the limit
  const [savedTablerSettings, setSavedTablerSettings] = useState<{
    coAnnounce: boolean;
    days: number;
    closeDate: string;
    closeTime: string;
  } | null>(null);
  const maxTablerOpenDays = plannedCloseDate
    ? Math.max(0, calendarDaysBetween(pacificDateString(), plannedCloseDate))
    : null;
  const tablerSettingsUnchanged =
    savedTablerSettings !== null &&
    savedTablerSettings.coAnnounce &&
    savedTablerSettings.closeDate === plannedCloseDate &&
    savedTablerSettings.closeTime === plannedCloseTime;
  const tablerOpenDays =
    tablerOpenDaysTyped || tablerSettingsUnchanged || maxTablerOpenDays === null
      ? storedTablerOpenDays
      : Math.min(storedTablerOpenDays, maxTablerOpenDays);
  const tablerOpenDaysOverLimit =
    coAnnounce &&
    maxTablerOpenDays !== null &&
    tablerOpenDays > maxTablerOpenDays &&
    !(tablerSettingsUnchanged && tablerOpenDays === savedTablerSettings?.days);
  const [lotteryEnabled, setLotteryEnabled] = useState(false);
  const [lotteryWindowHours, setLotteryWindowHours] = useState('24');
  const [djPreassignProhibitionDays, setDjPreassignProhibitionDays] = useState('');
  const isMovieTheater = venueType === 'movie_theater';
  const [showStatus, setShowStatus] = useState<string>('draft');
  const [enteredOnAir, setEnteredOnAir] = useState<OnAirWinnerRow[]>([]);
  const [enteredStaff, setEnteredStaff] = useState<StaffWinnerRow[]>([]);
  // Winners can be entered on draft and published shows, not closed ones
  const canEnterWinners = showStatus === 'draft' || showStatus === 'published';

  // A few venues give staff passes for a different date, so a new single-day
  // show there is created as two shows: the on-air show with the pass pairs
  // and the staff show with the staff passes. The staff show's date, time and
  // close follow the on-air show's until the rep changes them.
  const selectedVenue = venueId !== '' ? venues.find((v) => v.id === venueId) : undefined;
  const venueDayOffset = isEditing ? null : (selectedVenue?.staff_pass_day_offset ?? null);
  const splitting = !!venueDayOffset && !isMultiDay;

  // Publishing with no bands tagged in the event name asks the rep to tag them
  // first, unless the show's promoter (or, with none, its venue) has turned
  // the reminder off. See docs/pass-giveaway/specs/band-tag-reminder/plan.md.
  const showPromoter = promoterId !== null ? promotersList.find((p) => p.id === promoterId) : undefined;
  const bandTagsMissing =
    !!selectedVenue &&
    bands.length === 0 &&
    bandTagReminderApplies(
      venueType,
      promoterId !== null ? (showPromoter?.expects_band_tags ?? true) : selectedVenue.expects_band_tags
    );
  // Counts the publishes that stopped for the reminder, so each one scrolls to it
  const [bandReminderCount, setBandReminderCount] = useState(0);
  const showBandReminder = bandReminderCount > 0 && bandTagsMissing;
  const eventNameGroupRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (bandReminderCount > 0) {
      eventNameGroupRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
    }
  }, [bandReminderCount]);
  const [staffShowDateOverride, setStaffShowDateOverride] = useState<string | null>(null);
  const [staffShowTimeOverride, setStaffShowTimeOverride] = useState<string | null>(null);
  const [staffCloseDateOverride, setStaffCloseDateOverride] = useState<string | null>(null);
  const [staffCloseTimeOverride, setStaffCloseTimeOverride] = useState<string | null>(null);
  const staffShowDate =
    staffShowDateOverride ?? (showDate && venueDayOffset ? addCalendarDays(showDate, venueDayOffset) : '');
  const staffShowTime = staffShowTimeOverride ?? showTime;
  const staffCloseDate =
    staffCloseDateOverride ??
    (plannedCloseDate && showDate && staffShowDate
      ? addCalendarDays(plannedCloseDate, calendarDaysBetween(showDate, staffShowDate))
      : '');
  const staffCloseTime = staffCloseTimeOverride ?? plannedCloseTime;
  const resetStaffShowOverrides = () => {
    setStaffShowDateOverride(null);
    setStaffShowTimeOverride(null);
    setStaffCloseDateOverride(null);
    setStaffCloseTimeOverride(null);
  };

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        setApiError(null);

        // Load venues, genres, and promoters in parallel
        const [venuesData, genreList, promotersData] = await Promise.all([
          venuesMyAPI.listMy(),
          showsAPI.listGenres().catch(() => [] as string[]),
          promotersAPI.list().catch(() => [] as PromoterResponse[]),
        ]);
        setVenues(venuesData);
        setKnownGenres(genreList);
        setPromotersList(promotersData);

        // Auto-select venue for new shows when user owns exactly one
        if (!isEditing && venuesData.length === 1) {
          const only = venuesData[0];
          setVenueId(only.id);
          setPromoterId(only.promoter_id ?? null);
          if (only.default_wheelchair_accessible !== null && only.default_wheelchair_accessible !== undefined) {
            setWheelchairAccessible(only.default_wheelchair_accessible);
          }
          setVenueType(only.venue_type ?? 'music');
          if (only.venue_type === 'movie_theater') {
            setGenres([MOVIE_THEATER_GENRE]);
          }
          if (only.default_age_restriction) {
            setAgeRestriction(only.default_age_restriction);
          }
          if (only.default_movie_rating) {
            setMovieRating(only.default_movie_rating);
          }
          const defaults = showDefaults(
            only,
            promotersData.find((p) => p.id === only.promoter_id)
          );
          if (defaults.numPassPairs != null) {
            setNumPassPairs(defaults.numPassPairs);
          }
          setStaffPassAdjustment(defaults.staffPassAdjustment);
          setOnAirDescription(defaults.onAirDescription);
          setCallerSpecialInstructions(defaults.callerSpecialInstructions);
          setStaffInstructions(defaults.staffInstructions);
          setLotteryEnabled(defaults.lotteryEnabled);
          setLotteryWindowHours(String(defaults.lotteryWindowHours));
          setDjPreassignProhibitionDays(
            defaults.djPreassignProhibitionDays != null
              ? String(defaults.djPreassignProhibitionDays)
              : ''
          );
        }

        // Load show if editing
        if (isEditing && id) {
          const show = await showsAPI.get(parseInt(id));
          setEventName(show.event_name);
          setEventNameSnapshot(show.event_name);
          setShowPasses(show.passes);
          setShowStatus(show.status);
          setGenres(show.genre ?? []);
          setVenueId(show.venue.id);
          setPromoterId(show.promoter_id ?? null);
          if (!venuesData.some((v) => v.id === show.venue.id)) {
            setShowMineOnly(false);
          }
          setShowDate(show.show_date);
          setShowTime(show.show_time || '');
          setShowStartDate(show.show_start_date || '');
          setIsMultiDay(!!show.show_start_date);
          setOnAirDescription(show.on_air_description || '');
          setCallerSpecialInstructions(show.caller_special_instructions || '');
          setStaffInstructions(show.staff_instructions || '');
          setVenueType(show.venue.venue_type ?? 'music');
          setAgeRestriction(show.age_restriction ?? 'all_ages');
          setMovieRating(show.movie_rating ?? 'NR');
          setWheelchairAccessible(show.wheelchair_accessible);
          setNumPassPairs(show.num_pass_pairs);
          setStaffPassAdjustment(show.staff_pass_adjustment);
          setKeepNoStaffPasses(
            show.num_pass_pairs > 0 && show.num_pass_pairs + show.staff_pass_adjustment === 0
          );
          setPlannedCloseDate(show.planned_close_date ?? '');
          setPlannedCloseTime(show.planned_close_time ?? '');
          setAutoClose(show.auto_close ?? false);
          setCoAnnounce(show.co_announce ?? false);
          if (show.co_announce) {
            setTablerPasses(show.num_tabler_passes ?? 0);
          }
          setStoredTablerOpenDays(show.tabler_open_days ?? DEFAULT_TABLER_OPEN_DAYS);
          setStudentsOnlyTablers(show.students_only_tablers ?? false);
          setSavedStudentsOnlyTablers(show.students_only_tablers ?? false);
          setSavedTablerSettings({
            coAnnounce: show.co_announce ?? false,
            days: show.tabler_open_days ?? DEFAULT_TABLER_OPEN_DAYS,
            closeDate: show.planned_close_date ?? '',
            closeTime: show.planned_close_time ?? '',
          });
          setLotteryEnabled(show.lottery_enabled ?? false);
          setLotteryWindowHours(String(show.lottery_window_hours ?? 24));
          setDjPreassignProhibitionDays(
            show.dj_preassign_prohibition_days != null
              ? String(show.dj_preassign_prohibition_days)
              : ''
          );
          setBands(show.bands ?? []);
        }
      } catch (err) {
        const error = err as APIError;
        setApiError(
          typeof error.detail === 'string'
            ? error.detail
            : 'Failed to load data'
        );
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, [id, isEditing]);

  useEffect(() => {
    if (!venueToggleMounted.current) {
      venueToggleMounted.current = true;
      return;
    }
    const reloadVenues = async () => {
      try {
        const data = showMineOnly ? await venuesMyAPI.listMy() : await venuesAPI.list();
        setVenues(data);
      } catch (err) {
        const error = err as APIError;
        setApiError(
          typeof error.detail === 'string' ? error.detail : 'Failed to load venues'
        );
      }
    };
    reloadVenues();
  }, [showMineOnly]);

  const applyVenueCloseDefault = (date: string, time: string, hoursBeforeShow: number) => {
    const [year, month, day] = date.split('-').map(Number);
    const [hours, minutes] = time.split(':').map(Number);
    const dt = new Date(year, month - 1, day, hours, minutes);
    dt.setHours(dt.getHours() - hoursBeforeShow);
    const closeDate = [
      dt.getFullYear(),
      String(dt.getMonth() + 1).padStart(2, '0'),
      String(dt.getDate()).padStart(2, '0'),
    ].join('-');
    const closeTime = [
      String(dt.getHours()).padStart(2, '0'),
      String(dt.getMinutes()).padStart(2, '0'),
    ].join(':');
    setPlannedCloseDate(closeDate);
    setPlannedCloseTime(closeTime);
  };

  // The defaults from the venue and promoter picked now
  const currentShowDefaults = (): ShowDefaults =>
    showDefaults(
      venueId !== '' ? venues.find((v) => v.id === venueId) : undefined,
      promoterId !== null ? promotersList.find((p) => p.id === promoterId) : undefined
    );

  const handleShowDateChange = (newDate: string) => {
    setShowDate(newDate);
    const closeHours = currentShowDefaults().closeHoursBeforeShow;
    if (!plannedCloseDate && !plannedCloseTime && newDate && showTime && closeHours != null) {
      applyVenueCloseDefault(newDate, showTime, closeHours);
    }
  };

  const handleShowTimeChange = (newTime: string) => {
    setShowTime(newTime);
    const closeHours = currentShowDefaults().closeHoursBeforeShow;
    if (!plannedCloseDate && !plannedCloseTime && showDate && newTime && closeHours != null) {
      applyVenueCloseDefault(showDate, newTime, closeHours);
    }
  };

  // Fill the form from the venue's and promoter's defaults (showDefaults).
  // The on-air description, caller special instructions and staff
  // instructions are only filled when the field is empty or still holds the
  // previous default, so text the user wrote is kept.
  const applyShowDefaults = (previous: ShowDefaults | undefined, next: ShowDefaults) => {
    const pick = (current: string, oldDefault: string | undefined, newDefault: string) =>
      !current.trim() || current === (oldDefault ?? '') ? newDefault : current;
    setOnAirDescription((current) =>
      pick(current, previous?.onAirDescription, next.onAirDescription)
    );
    setCallerSpecialInstructions((current) =>
      pick(current, previous?.callerSpecialInstructions, next.callerSpecialInstructions)
    );
    setStaffInstructions((current) =>
      pick(current, previous?.staffInstructions, next.staffInstructions)
    );
    if (next.numPassPairs != null) {
      setNumPassPairs(next.numPassPairs);
    }
    // An existing show keeps its staff passes, which may already be claimed
    if (!isEditing) {
      setStaffPassAdjustment(next.staffPassAdjustment);
    }
    setLotteryEnabled(next.lotteryEnabled);
    setLotteryWindowHours(String(next.lotteryWindowHours));
    setDjPreassignProhibitionDays(
      next.djPreassignProhibitionDays != null ? String(next.djPreassignProhibitionDays) : ''
    );
    if (
      !plannedCloseDate &&
      !plannedCloseTime &&
      showDate &&
      showTime &&
      next.closeHoursBeforeShow != null
    ) {
      applyVenueCloseDefault(showDate, showTime, next.closeHoursBeforeShow);
    }
  };

  // A new show's promoter's defaults replace the venue's
  const handlePromoterChange = (newPromoterId: number | null) => {
    const previous = currentShowDefaults();
    setPromoterId(newPromoterId);
    if (!isEditing) {
      applyShowDefaults(
        previous,
        showDefaults(
          venueId !== '' ? venues.find((v) => v.id === venueId) : undefined,
          newPromoterId !== null ? promotersList.find((p) => p.id === newPromoterId) : undefined
        )
      );
    }
  };

  const handleVenueChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const newId = e.target.value ? parseInt(e.target.value) : '';
    const previous = currentShowDefaults();
    setVenueId(newId);
    resetStaffShowOverrides();
    if (newId !== '') {
      const selected = venues.find((v) => v.id === newId);
      const newPromoterId = selected?.promoter_id ?? null;
      setPromoterId(newPromoterId);
      if (selected?.default_wheelchair_accessible !== null && selected?.default_wheelchair_accessible !== undefined) {
        setWheelchairAccessible(selected.default_wheelchair_accessible);
      }
      setVenueType(selected?.venue_type ?? 'music');
      // A new show at a movie theater starts as a film, whatever genres were
      // picked before. Staff can still change them afterwards.
      if (!isEditing && selected?.venue_type === 'movie_theater') {
        setGenres([MOVIE_THEATER_GENRE]);
      }
      if (selected?.default_age_restriction) {
        setAgeRestriction(selected.default_age_restriction);
      }
      if (selected?.default_movie_rating) {
        setMovieRating(selected.default_movie_rating);
      }
      applyShowDefaults(
        previous,
        showDefaults(
          selected,
          newPromoterId !== null ? promotersList.find((p) => p.id === newPromoterId) : undefined
        )
      );
    }
  };

  // Adds each comma-separated genre in value, so pasting "rock, punk" adds both
  const addGenre = (value: string) => {
    const toAdd = value
      .split(',')
      .map((g) => g.trim().toLowerCase())
      .filter(Boolean);
    setGenres((prev) => [...new Set([...prev, ...toAdd])]);
    setGenreInput('');
  };

  const removeGenre = (index: number) => {
    setGenres((prev) => prev.filter((_, i) => i !== index));
  };

  const handleGenreKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addGenre(genreInput);
    } else if (e.key === 'Backspace' && !genreInput && genres.length > 0) {
      setGenres((prev) => prev.slice(0, -1));
    }
  };

  const handleEventNameBlur = async () => {
    if (!eventName.trim() || genres.length > 0) return;
    genreLookupAbortRef.current?.abort();
    const controller = new AbortController();
    genreLookupAbortRef.current = controller;
    const { signal } = controller;

    setGenreLookupStatus('looking up…');
    let outcome = '';
    try {
      const suggested = await retryWhileBusy(
        () => showsAPI.suggestGenre(eventName.trim(), signal),
        signal,
        (attempt) =>
          setGenreLookupStatus(
            `MusicBrainz is busy, trying again (attempt ${attempt} of ${MAX_ATTEMPTS})…`
          )
      );
      if (!signal.aborted && suggested.length > 0) {
        // Never replace genres entered while this was looking
        setGenres((prev) => (prev.length > 0 ? prev : suggested));
      }
    } catch (error) {
      // Only a suggestion, so nothing else needs saying
      if (error instanceof MusicBrainzBusyError) {
        outcome = 'MusicBrainz is too busy to suggest one';
      }
    }
    if (!signal.aborted) setGenreLookupStatus(outcome);
  };

  // A suggestion isn't needed once there's a genre, or after leaving the form
  useEffect(() => {
    if (genres.length === 0) return;
    genreLookupAbortRef.current?.abort();
    setGenreLookupStatus('');
  }, [genres]);
  useEffect(() => () => genreLookupAbortRef.current?.abort(), []);

  const handleBandAdded = (artist: MusicBrainzArtist) => {
    if (!artist.tags || artist.tags.length === 0) return;
    setGenres((prev) => {
      const toAdd = artist.tags!.filter((tag) => !prev.includes(tag));
      return toAdd.length > 0 ? [...prev, ...toAdd] : prev;
    });
  };

  // The promoter's or, when there's none, the venue's guest list rules apply
  const guestListRules =
    (promoterId !== null ? promotersList.find((p) => p.id === promoterId) : undefined) ??
    (venueId !== '' ? venues.find((v) => v.id === venueId) : undefined);
  const freeForWinners = isEditing
    ? freePassesAfterAdjustment(showPasses, numPassPairs, totalStaffPasses, tablerPasses)
    : { pairs: numPassPairs, staff: totalStaffPasses - tablerPasses };
  const claimedTablers = showPasses.filter(
    (p) => p.pass_type === 'tabler' && p.status === 'claimed'
  ).length;
  const enteredWinners = canEnterWinners
    ? { on_air_winners: toOnAirPayload(enteredOnAir), staff_winners: toStaffPayload(enteredStaff) }
    : {};

  const validateForm = (): boolean => {
    const newErrors: Record<string, string> = {};

    if (!eventName.trim()) {
      newErrors.event_name = 'Event name is required';
    }

    if (venueId === '') {
      newErrors.venue_id = 'Venue is required';
    }

    if (!showDate) {
      newErrors.show_date = 'Show date is required';
    }

    if (!showStartDate && !showTime) {
      newErrors.show_time = 'Show time is required';
    }

    if (isMultiDay && showStartDate && showDate && showStartDate > showDate) {
      newErrors.show_date = 'End date must be on or after the start date';
    }

    if (numPassPairs < 0 || numPassPairs > 5) {
      newErrors.num_pass_pairs = 'Number of pass pairs must be between 0 and 5';
    } else if (splitting && numPassPairs < 1) {
      newErrors.num_pass_pairs = 'The on-air show needs at least one pass pair';
    } else if (numPassPairs === 0 && totalStaffPasses === 0) {
      newErrors.num_pass_pairs = 'A show needs at least one pass pair or staff pass';
    }

    if (splitting) {
      if (totalStaffPasses < 1) {
        newErrors.staff_show = 'The staff show needs at least one staff pass';
      } else if (!staffShowDate || !staffShowTime) {
        newErrors.staff_show = 'The staff show needs a date and time';
      } else if (!staffCloseDate || !staffCloseTime) {
        newErrors.staff_show = 'The staff show needs a planned close date and time';
      } else if (
        staffCloseDate > staffShowDate ||
        (staffCloseDate === staffShowDate && staffCloseTime >= staffShowTime)
      ) {
        newErrors.staff_show = "The staff show's planned close must be before the staff show";
      }
    }

    if (!plannedCloseDate || !plannedCloseTime) {
      newErrors.planned_close_date = 'Planned close date and time are required';
    }

    if (plannedCloseDate && showDate) {
      const effectiveShowDate = isMultiDay && showStartDate ? showStartDate : showDate;
      const effectiveShowTime = isMultiDay ? '' : showTime;
      if (
        plannedCloseDate > effectiveShowDate ||
        (plannedCloseDate === effectiveShowDate &&
          (!effectiveShowTime ||
            (plannedCloseTime !== '' && plannedCloseTime >= effectiveShowTime)))
      ) {
        newErrors.planned_close_date = 'Planned close date/time must be before the show date/time';
      }
    }

    if (tablerOpenDaysOverLimit && maxTablerOpenDays !== null) {
      newErrors.tabler_open_days = `Can be at most ${maxTablerOpenDays} day${maxTablerOpenDays === 1 ? '' : 's'} (the close is ${maxTablerOpenDays} day${maxTablerOpenDays === 1 ? '' : 's'} away)`;
    }

    if (canEnterWinners) {
      const winnersError = enteredWinnersError(
        enteredOnAir,
        enteredStaff,
        freeForWinners,
        guestListRules?.requires_email_address ?? false,
        guestListRules?.staff_guest_requires_name ?? false,
      );
      if (winnersError) {
        newErrors.entered_winners = winnersError;
        setAdvancedOpen(true);
      }
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSave = async (publish: boolean, confirmReleaseTablers = false, publishWithoutBands = false) => {
    // Finalize any in-progress genre input before validating
    const pendingGenres = genreInput
      .split(',')
      .map((g) => g.trim().toLowerCase())
      .filter(Boolean);
    const finalGenres = [...new Set([...genres, ...pendingGenres])];
    if (genreInput.trim()) {
      setGenres(finalGenres);
      setGenreInput('');
    }

    setApiError(null);

    if (!validateForm()) {
      return;
    }

    // Saving a draft, or updating a draft or closed show, never reminds
    const publishing = isEditing ? showStatus === 'published' : publish;
    if (publishing && bandTagsMissing && !publishWithoutBands) {
      setBandReminderCount((n) => n + 1);
      return;
    }
    setBandReminderCount(0);

    setSubmitting(true);

    try {
      if (isEditing && id) {
        const updateData: ShowUpdate = {
          event_name: eventName.trim(),
          genre: finalGenres,
          venue_id: venueId as number,
          promoter_id: promoterId,
          show_date: showDate,
          show_time: showStartDate ? null : showTime,
          show_start_date: showStartDate || null,
          on_air_description: onAirDescription.trim() || null,
          caller_special_instructions: callerSpecialInstructions.trim() || null,
          staff_instructions: staffInstructions.trim() || null,
          age_restriction: isMovieTheater ? null : ageRestriction,
          movie_rating: isMovieTheater ? movieRating : null,
          wheelchair_accessible: wheelchairAccessible,
          num_pass_pairs: numPassPairs,
          staff_pass_adjustment: staffPassAdjustment,
          planned_close_date: plannedCloseDate || null,
          planned_close_time: plannedCloseTime || null,
          auto_close: autoClose,
          co_announce: coAnnounce,
          num_tabler_passes: tablerPasses,
          tabler_open_days: coAnnounce ? tablerOpenDays : undefined,
          students_only_tablers: tablerPasses > 0 && studentsOnlyTablers,
          lottery_enabled: lotteryEnabled,
          lottery_window_hours: parseInt(lotteryWindowHours) || 24,
          dj_preassign_prohibition_days: djPreassignProhibitionDays.trim()
            ? parseInt(djPreassignProhibitionDays)
            : null,
          bands: bands.map(({ musicbrainz_id, band_name, start_pos, end_pos, artist_type, artist_country, artist_disambiguation, artist_tags }) => ({
            musicbrainz_id, band_name, start_pos, end_pos, artist_type, artist_country, artist_disambiguation, artist_tags,
          })),
          ...enteredWinners,
          confirm_release_tablers: confirmReleaseTablers,
        };
        const updatedShow = await showsAPI.update(parseInt(id), updateData);
        if (updatedShow.pass_adjustment &&
            (updatedShow.pass_adjustment.affected_djs.length > 0 ||
             updatedShow.pass_adjustment.affected_staff.length > 0)) {
          setPassAdjustment(updatedShow.pass_adjustment);
          return; // Stay on page until user dismisses the modal
        }
      } else {
        const createData: ShowCreate = {
          event_name: eventName.trim(),
          genre: finalGenres,
          venue_id: venueId as number,
          promoter_id: promoterId,
          show_date: showDate,
          show_time: showStartDate ? null : showTime,
          show_start_date: showStartDate || null,
          on_air_description: onAirDescription.trim() || null,
          caller_special_instructions: callerSpecialInstructions.trim() || null,
          staff_instructions: staffInstructions.trim() || null,
          age_restriction: isMovieTheater ? null : ageRestriction,
          movie_rating: isMovieTheater ? movieRating : null,
          wheelchair_accessible: wheelchairAccessible,
          num_pass_pairs: numPassPairs,
          staff_pass_adjustment: staffPassAdjustment,
          planned_close_date: plannedCloseDate || null,
          planned_close_time: plannedCloseTime || null,
          auto_close: autoClose,
          co_announce: coAnnounce,
          num_tabler_passes: tablerPasses,
          tabler_open_days: coAnnounce ? tablerOpenDays : undefined,
          students_only_tablers: tablerPasses > 0 && studentsOnlyTablers,
          lottery_enabled: lotteryEnabled,
          lottery_window_hours: parseInt(lotteryWindowHours) || 24,
          dj_preassign_prohibition_days: djPreassignProhibitionDays.trim()
            ? parseInt(djPreassignProhibitionDays)
            : null,
          bands: bands.map(({ musicbrainz_id, band_name, start_pos, end_pos, artist_type, artist_country, artist_disambiguation, artist_tags }) => ({
            musicbrainz_id, band_name, start_pos, end_pos, artist_type, artist_country, artist_disambiguation, artist_tags,
          })),
          ...enteredWinners,
        };
        if (splitting) {
          const { on_air_show, staff_show } = await showsAPI.createSplit({
            ...createData,
            staff_show_date: staffShowDate,
            staff_show_time: staffShowTime,
            staff_planned_close_date: staffCloseDate || null,
            staff_planned_close_time: staffCloseTime || null,
          });
          if (publish) {
            await showsAPI.publish(on_air_show.id);
            await showsAPI.publish(staff_show.id);
            navigate(`/promotions/shows/${on_air_show.id}`);
            return;
          }
        } else {
          const newShow = await showsAPI.create(createData);
          if (publish) {
            await showsAPI.publish(newShow.id);
            navigate(`/promotions/shows/${newShow.id}`);
            return;
          }
        }
      }
      navigate('/promotions/shows');
    } catch (err) {
      const error = err as APIError;
      if (isTablerReleaseConflict(error.detail)) {
        setTablerConflict({ tablers: error.detail.tablers, publish });
      } else if (typeof error.detail === 'string') {
        setApiError(error.detail);
      } else if (Array.isArray(error.detail)) {
        const fieldErrors: Record<string, string> = {};
        const formErrors: string[] = [];
        error.detail.forEach((validationError: ValidationError) => {
          // An error about the whole show (loc ["body"]) has no field to go on
          if (validationError.loc.length < 2) {
            formErrors.push(validationError.msg.replace(/^Value error, /, ''));
            return;
          }
          const field = validationError.loc[validationError.loc.length - 1];
          fieldErrors[field.toString()] = validationError.msg;
        });
        if (formErrors.length > 0) setApiError(formErrors.join(' '));
        setErrors(fieldErrors);
      } else {
        setApiError('Failed to save show');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!id) return;
    setShowDeleteConfirm(false);
    setSubmitting(true);
    setApiError(null);
    try {
      await showsAPI.delete(parseInt(id));
      navigate('/promotions/shows');
    } catch (err) {
      const error = err as APIError;
      setApiError(
        typeof error.detail === 'string' ? error.detail : 'Failed to delete show'
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <div className="loading">Loading...</div>;
  }

  return (
    <div className="show-form-container">
      <div className="show-form-header">
        <h2>{isEditing ? 'Edit Show' : 'Create New Show'}</h2>
        <button
          onClick={() => navigate('/promotions/shows')}
          className="btn-secondary"
          disabled={submitting}
        >
          Cancel
        </button>
      </div>

      {apiError && <div className="error-message">{apiError}</div>}

      <form onSubmit={(e) => e.preventDefault()} className="show-form">
        <div className="form-group" ref={eventNameGroupRef}>
          <label htmlFor="event_name">
            Event Name <span className="required">*</span>
          </label>
          <p className="band-annotator-hint" style={{ margin: '0 0 0.35rem' }}>
            Type the show name here. Select any band or artist name to link it to a MusicBrainz record. On a phone, press and hold a word to select it, then tap Tag.
          </p>
          <BandAnnotator
            id="event_name"
            eventName={eventName}
            bands={bands}
            onEventNameChange={setEventName}
            onChange={setBands}
            onBandAdded={handleBandAdded}
            onBlur={handleEventNameBlur}
            hasError={!!errors.event_name || showBandReminder}
            disabled={submitting}
          />
          {errors.event_name && (
            <span className="field-error">{errors.event_name}</span>
          )}
          {showBandReminder && selectedVenue && (
            <BandTagReminder
              promoterName={promoterId !== null ? (showPromoter?.name ?? null) : null}
              venueName={selectedVenue.name}
              where="form"
              confirmLabel={isEditing ? 'Update anyway' : splitting ? 'Publish both anyway' : 'Publish anyway'}
              onConfirm={() => handleSave(true, false, true)}
              disabled={submitting}
            />
          )}
        </div>

        <div className="form-group">
          <label htmlFor="genre-input">
            Genre
            {genreLookupStatus && (
              <span role="status" style={{ marginLeft: '0.5rem', fontWeight: 'normal', color: '#666', fontSize: '0.85em' }}>
                {genreLookupStatus}
              </span>
            )}
          </label>
          <div className={`genre-tag-input${errors.genre ? ' input-error' : ''}`}>
            {genres.map((g, i) => (
              <span key={i} className="genre-tag">
                {g}
                <button
                  type="button"
                  className="genre-tag-remove"
                  onClick={() => removeGenre(i)}
                  disabled={submitting}
                  aria-label={`Remove ${g}`}
                >
                  ×
                </button>
              </span>
            ))}
            <input
              type="text"
              id="genre-input"
              list="genre-suggestions"
              value={genreInput}
              onChange={(e) => setGenreInput(e.target.value)}
              onKeyDown={handleGenreKeyDown}
              onBlur={() => { if (genreInput.trim()) addGenre(genreInput); }}
              placeholder={genres.length === 0 ? 'Type a genre and press Enter…' : ''}
              aria-describedby="genre-hint"
              disabled={submitting}
              className="genre-text-input"
            />
            <datalist id="genre-suggestions">
              {knownGenres
                .filter((g) => !genres.includes(g))
                .map((g) => (
                  <option key={g} value={g} />
                ))}
            </datalist>
          </div>
          <span className="field-hint" id="genre-hint">
            Type any genre, not just the suggestions, and press Enter or type a comma to add it.
            Separate several genres with commas.
          </span>
          {errors.genre && <span className="field-error">{errors.genre}</span>}
        </div>

        <div className="form-group">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
            <label htmlFor="venue_id" style={{ margin: 0 }}>
              Venue <span className="required">*</span>
            </label>
            <div className="mine-toggle">
              <button
                type="button"
                className={showMineOnly ? 'btn-primary btn-small' : 'btn-secondary btn-small'}
                onClick={() => setShowMineOnly(true)}
                disabled={submitting}
              >
                My Venues
              </button>
              <button
                type="button"
                className={!showMineOnly ? 'btn-primary btn-small' : 'btn-secondary btn-small'}
                onClick={() => setShowMineOnly(false)}
                disabled={submitting}
              >
                All Venues
              </button>
            </div>
          </div>
          <select
            id="venue_id"
            value={venueId}
            onChange={handleVenueChange}
            className={errors.venue_id ? 'input-error' : ''}
            disabled={submitting}
          >
            <option value="">Select a venue...</option>
            {venues.map((venue) => (
              <option key={venue.id} value={venue.id}>
                {venue.name}
              </option>
            ))}
          </select>
          {errors.venue_id && (
            <span className="field-error">{errors.venue_id}</span>
          )}
        </div>

        {(() => {
          const selectedVenue = venueId !== '' ? venues.find((v) => v.id === venueId) : undefined;
          const showPromoterField =
            (selectedVenue?.shows_have_external_promoter ?? false) ||
            (isEditing && promoterId !== null);
          return showPromoterField && promotersList.length > 0 ? (
            <div className="form-group">
              <label htmlFor="promoter_id">Promoter</label>
              <select
                id="promoter_id"
                value={promoterId ?? ''}
                onChange={(e) => handlePromoterChange(e.target.value ? Number(e.target.value) : null)}
                disabled={submitting}
              >
                <option value="">
                  {venueId !== '' && venues.find((v) => v.id === venueId)?.promoter_id
                    ? `${venues.find((v) => v.id === venueId)?.promoter?.name ?? 'Venue default'} (venue default)`
                    : 'Venue is its own promoter'}
                </option>
                {promotersList.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
              <span className="field-hint">
                Which promoter handles winner notifications for this show.
              </span>
            </div>
          ) : null;
        })()}

        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
            <span style={{ fontWeight: 500, fontSize: '0.9rem' }}>
              Date <span className="required">*</span>
            </span>
            <div className="mine-toggle">
              <button
                type="button"
                className={!isMultiDay ? 'btn-primary btn-small' : 'btn-secondary btn-small'}
                onClick={() => { setIsMultiDay(false); setShowStartDate(''); }}
                disabled={submitting}
              >
                Single Day
              </button>
              <button
                type="button"
                className={isMultiDay ? 'btn-primary btn-small' : 'btn-secondary btn-small'}
                onClick={() => setIsMultiDay(true)}
                disabled={submitting}
              >
                Multi-Day
              </button>
            </div>
          </div>

          {isMultiDay ? (
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="show_start_date">
                  Start Date <span className="required">*</span>
                </label>
                <DatePicker
                  id="show_start_date"
                  value={showStartDate}
                  max={showDate || undefined}
                  onChange={setShowStartDate}
                  disabled={submitting}
                />
              </div>

              <div className="form-group">
                <label htmlFor="show_date">
                  End Date <span className="required">*</span>
                </label>
                <DatePicker
                  id="show_date"
                  value={showDate}
                  min={showStartDate || undefined}
                  onChange={setShowDate}
                  className={errors.show_date ? 'input-error' : ''}
                  disabled={submitting}
                />
                {errors.show_date && (
                  <span className="field-error">{errors.show_date}</span>
                )}
              </div>
            </div>
          ) : (
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="show_date">
                  {splitting ? 'On-Air Show Date' : 'Show Date'} <span className="required">*</span>
                </label>
                <DatePicker
                  id="show_date"
                  value={showDate}
                  onChange={handleShowDateChange}
                  className={errors.show_date ? 'input-error' : ''}
                  disabled={submitting}
                />
                {errors.show_date && (
                  <span className="field-error">{errors.show_date}</span>
                )}
              </div>

              <div className="form-group">
                <label htmlFor="show_time">
                  {splitting ? 'On-Air Show Time' : 'Show Time'} <span className="required">*</span>
                </label>
                <input
                  type="time"
                  id="show_time"
                  value={showTime}
                  onChange={(e) => handleShowTimeChange(e.target.value)}
                  className={errors.show_time ? 'input-error' : ''}
                  disabled={submitting}
                />
                {errors.show_time && (
                  <span className="field-error">{errors.show_time}</span>
                )}
              </div>
            </div>
          )}
          {splitting && (
            <span className="field-hint" style={{ display: 'block', marginTop: '-0.5rem', marginBottom: '1rem' }}>
              This is the on-air show, with the pass pairs. {selectedVenue?.name} gives staff passes
              for a different night, so the staff show is set up under "Saving creates two shows"
              below.
            </span>
          )}
          {!!venueDayOffset && isMultiDay && (
            <div className="info-message">
              {selectedVenue?.name} usually gives staff passes for a different night, but multi-day
              shows aren't split. This creates one show with both the pass pairs and the staff passes.
            </div>
          )}
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="on_air_description">On-Air Description</label>
            <Tooltip text="Shown to DJs on the show detail page while they are on-air. Describe the show in a factual, value-neutral way. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
          </div>
          <textarea
            id="on_air_description"
            value={onAirDescription}
            onChange={(e) => setOnAirDescription(e.target.value)}
            onBlur={() => descriptionCheck.check(onAirDescription)}
            disabled={submitting}
            rows={3}
            placeholder="Optional on-air description of the show..."
          />
          <DescriptionCheckFeedback check={descriptionCheck} savedItem="show" />
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="caller_special_instructions">Caller Special Instructions</label>
            <Tooltip text="Shown to DJs on the give away page when recording a winner — e.g. age requirements, ID at door, or venue parking info. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
          </div>
          <textarea
            id="caller_special_instructions"
            value={callerSpecialInstructions}
            onChange={(e) => setCallerSpecialInstructions(e.target.value)}
            disabled={submitting}
            rows={3}
            placeholder="Optional instructions for DJs when recording the winner..."
          />
        </div>

        <div className="form-row">
          {isMovieTheater ? (
            <div className="form-group">
              <label htmlFor="movie_rating">
                Movie Rating <span className="required">*</span>
              </label>
              <select
                id="movie_rating"
                value={movieRating}
                onChange={(e) => setMovieRating(e.target.value as MovieRating)}
                disabled={submitting}
              >
                {(Object.keys(MOVIE_RATING_LABELS) as MovieRating[]).map((rating) => (
                  <option key={rating} value={rating}>{MOVIE_RATING_LABELS[rating]}</option>
                ))}
              </select>
            </div>
          ) : (
            <div className="form-group">
              <label htmlFor="age_restriction">
                Age Restriction <span className="required">*</span>
              </label>
              <select
                id="age_restriction"
                value={ageRestriction}
                onChange={(e) => setAgeRestriction(e.target.value as AgeRestriction)}
                disabled={submitting}
              >
                <option value="all_ages">All Ages</option>
                <option value="18+">18+</option>
                <option value="21+">21+</option>
              </select>
            </div>
          )}

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="num_pass_pairs">
                Number of Pass Pairs <span className="required">*</span>
              </label>
              <Tooltip text="How many pass pairs to create for on-air giveaways. Each pair admits 2 people. Maximum 5 per show. One staff pass is also created for each pair. Change that under Advanced → Staff Pass Adjustment." />
            </div>
            <input
              type="number"
              id="num_pass_pairs"
              value={numPassPairs}
              onChange={(e) => {
                const n = parseInt(e.target.value);
                setNumPassPairs(Number.isNaN(n) ? 0 : Math.max(0, Math.min(n, 5)));
              }}
              min={splitting ? 1 : 0}
              max={5}
              className={errors.num_pass_pairs ? 'input-error' : ''}
              disabled={submitting}
            />
            {errors.num_pass_pairs && (
              <span className="field-error">{errors.num_pass_pairs}</span>
            )}
          </div>
        </div>

        <div className="form-group">
          <label htmlFor="wheelchair_accessible">Wheelchair Accessible</label>
          <select
            id="wheelchair_accessible"
            value={wheelchairAccessible}
            onChange={(e) => setWheelchairAccessible(e.target.value as WheelchairAccessible)}
            disabled={submitting}
          >
            <option value="yes">Yes</option>
            <option value="no">No</option>
            <option value="unknown">Unknown</option>
          </select>
        </div>

        <div className="form-group checkbox-group">
          <label>
            <input
              type="checkbox"
              checked={coAnnounce}
              onChange={(e) => setCoAnnounce(e.target.checked)}
              disabled={submitting}
            />
            Co-Announce
          </label>
        </div>

        {coAnnounce && (
          <div className="form-group">
            <label htmlFor="num_tabler_passes">
              Tabler passes (for Publicity at the {KALX_TABLE_NAME})
            </label>
            <input
              type="number"
              id="num_tabler_passes"
              min={0}
              max={totalStaffPasses}
              value={tablerPasses}
              onChange={(e) => {
                const n = parseInt(e.target.value);
                setTablerPasses(Number.isNaN(n) ? 0 : Math.max(0, Math.min(n, totalStaffPasses)));
              }}
              className={errors.num_tabler_passes ? 'input-error' : ''}
              disabled={submitting}
              style={{ maxWidth: '6rem' }}
            />
            {errors.num_tabler_passes && (
              <span className="field-error">{errors.num_tabler_passes}</span>
            )}
            <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
              Comes out of the {totalStaffPasses} staff pass{totalStaffPasses === 1 ? '' : 'es'};{' '}
              {totalStaffPasses - tablerPasses} left for staff. To make room, raise the Staff
              Pass Adjustment under Advanced.
              {tablerPassesLowered &&
                ` Lowered to ${tablerPasses} because the show has only ${totalStaffPasses} staff pass${totalStaffPasses === 1 ? '' : 'es'}.`}
            </span>
            <label htmlFor="tabler_open_days" style={{ marginTop: '0.75rem' }}>
              Open to all Staffers (days before the close)
            </label>
            <input
              type="number"
              id="tabler_open_days"
              min={0}
              value={tablerOpenDays}
              onChange={(e) => {
                const n = parseInt(e.target.value);
                setStoredTablerOpenDays(Number.isNaN(n) ? 0 : Math.max(0, n));
                setTablerOpenDaysTyped(true);
              }}
              className={errors.tabler_open_days ? 'input-error' : ''}
              disabled={submitting}
              style={{ maxWidth: '6rem' }}
            />
            {errors.tabler_open_days && (
              <span className="field-error">{errors.tabler_open_days}</span>
            )}
            <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
              Until then, only Publicity members can claim them. 0 keeps them for Publicity
              until the close.
              {maxTablerOpenDays !== null &&
                ` At most ${maxTablerOpenDays}, the days until the close.`}
            </span>
            {tablerPasses > 0 && (
              <div className="checkbox-group" style={{ marginTop: '0.75rem' }}>
                <label>
                  <input
                    type="checkbox"
                    checked={studentsOnlyTablers}
                    onChange={(e) => setStudentsOnlyTablers(e.target.checked)}
                    disabled={submitting}
                  />
                  Tablers must be students
                </label>
                <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                  Only staff whose Airtable Status includes Student can claim or be given these
                  tabler passes.
                  {isEditing &&
                    studentsOnlyTablers &&
                    !savedStudentsOnlyTablers &&
                    claimedTablers > 0 &&
                    ' Saving releases any held by someone who isn\'t a student, after you confirm.'}
                </span>
              </div>
            )}
            {isEditing && tablerPasses < claimedTablers && (
              <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                {claimedTablers === 1
                  ? '1 tabler pass is claimed, so saving releases it.'
                  : `${claimedTablers} tabler passes are claimed, so saving releases ${claimedTablers - tablerPasses} of them.`}
              </span>
            )}
          </div>
        )}
        {isEditing && !coAnnounce && claimedTablers > 0 && (
          <span className="field-hint" style={{ display: 'block', marginBottom: '1rem' }}>
            Turning off Co-Announce releases the {claimedTablers} claimed tabler pass
            {claimedTablers === 1 ? '' : 'es'}.
          </span>
        )}

        <div className="form-group">
          <div style={{ fontWeight: 500, fontSize: '0.9rem', marginBottom: '0.5rem' }}>
            {splitting ? 'On-Air Show ' : ''}Planned Close Date / Time (Pacific){' '}
            <span className="required">*</span>
          </div>
          <div className="form-row">
            <div className="form-group">
              <label htmlFor="planned_close_date">Close Date</label>
              <DatePicker
                id="planned_close_date"
                value={plannedCloseDate}
                onChange={setPlannedCloseDate}
                max={(isMultiDay && showStartDate ? showStartDate : showDate) || undefined}
                className={errors.planned_close_date ? 'input-error' : ''}
                disabled={submitting}
              />
            </div>
            <div className="form-group">
              <label htmlFor="planned_close_time">Close Time</label>
              <input
                type="time"
                id="planned_close_time"
                value={plannedCloseTime}
                onChange={(e) => setPlannedCloseTime(e.target.value)}
                className={errors.planned_close_date ? 'input-error' : ''}
                disabled={submitting}
              />
            </div>
          </div>
          <div className="form-group checkbox-group" style={{ marginTop: '0.25rem' }}>
            <label>
              <input
                type="checkbox"
                checked={autoClose}
                onChange={(e) => setAutoClose(e.target.checked)}
                disabled={submitting}
              />
              Automatically close show at this time and email the guest list to the
              KALX promotions reps for this{' '}
              {promoterId !== null || (venueId !== '' && venues.find((v) => v.id === venueId)?.promoter_id != null)
                ? 'promoter'
                : 'venue'}
            </label>
          </div>
          {errors.planned_close_date && (
            <span className="field-error">{errors.planned_close_date}</span>
          )}
        </div>

        {splitting && (
          <section className="info-message split-show-box" aria-labelledby="split-show-heading">
            <h3 id="split-show-heading" style={{ margin: '0 0 0.5rem', fontSize: '1rem' }}>
              Saving creates two shows
            </h3>
            <p style={{ margin: '0 0 0.5rem' }}>
              {selectedVenue?.name} gives us staff passes for a different night than the on-air
              pass pairs (usually {describeDayOffset(venueDayOffset!)}), so this is saved as two
              shows with the same details:
            </p>
            <ol style={{ margin: '0 0 0.5rem', paddingLeft: '1.25rem' }}>
              <li style={{ marginBottom: '0.5rem' }}>
                <strong>On-air show</strong>
                {showDate ? `, ${formatCalendarDate(showDate)}` : ''}
                {showTime ? ` at ${formatClockTime(showTime)}` : ''}: {numPassPairs} pass pair
                {numPassPairs === 1 ? '' : 's'} for on-air giveaways and no staff passes.
                {plannedCloseDate && plannedCloseTime
                  ? ` Closes ${formatCalendarDate(plannedCloseDate)} at ${formatClockTime(plannedCloseTime)}.`
                  : ''}
              </li>
              <li>
                <strong>Staff show</strong>
                {staffShowDate ? `, ${formatCalendarDate(staffShowDate)}` : ''}
                {staffShowTime ? ` at ${formatClockTime(staffShowTime)}` : ''}: {totalStaffPasses}{' '}
                staff pass{totalStaffPasses === 1 ? '' : 'es'}
                {tablerPasses > 0
                  ? ` (${tablerPasses} of them tabler pass${tablerPasses === 1 ? '' : 'es'})`
                  : ''}{' '}
                and no pass pairs.
                {staffCloseDate && staffCloseTime
                  ? ` Closes ${formatCalendarDate(staffCloseDate)} at ${formatClockTime(staffCloseTime)}.`
                  : ''}
                <div className="form-row" style={{ marginTop: '0.5rem' }}>
                  <div className="form-group">
                    <label htmlFor="staff_show_date">Staff Show Date</label>
                    <DatePicker
                      id="staff_show_date"
                      value={staffShowDate}
                      onChange={setStaffShowDateOverride}
                      disabled={submitting}
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="staff_show_time">Staff Show Time</label>
                    <input
                      type="time"
                      id="staff_show_time"
                      value={staffShowTime}
                      onChange={(e) => setStaffShowTimeOverride(e.target.value)}
                      disabled={submitting}
                    />
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label htmlFor="staff_planned_close_date">Staff Show Close Date</label>
                    <DatePicker
                      id="staff_planned_close_date"
                      value={staffCloseDate}
                      max={staffShowDate || undefined}
                      onChange={setStaffCloseDateOverride}
                      disabled={submitting}
                    />
                  </div>
                  <div className="form-group">
                    <label htmlFor="staff_planned_close_time">Staff Show Close Time</label>
                    <input
                      type="time"
                      id="staff_planned_close_time"
                      value={staffCloseTime}
                      onChange={(e) => setStaffCloseTimeOverride(e.target.value)}
                      disabled={submitting}
                    />
                  </div>
                </div>
              </li>
            </ol>
            <p style={{ margin: 0 }}>
              The staff show's date and close follow the on-air show's until you change them here.
              After saving, they're two separate shows: edit, close or delete each one on its own.
            </p>
            {errors.staff_show && (
              <span className="field-error" style={{ display: 'block', marginTop: '0.5rem' }}>
                {errors.staff_show}
              </span>
            )}
          </section>
        )}

        <div style={{ borderTop: '1px solid var(--border-color)', marginTop: '0.5rem', paddingTop: '0.5rem' }}>
          <button
            type="button"
            onClick={() => setAdvancedOpen((o) => !o)}
            style={{
              background: 'none',
              border: 'none',
              padding: '0.25rem 0',
              cursor: 'pointer',
              color: 'var(--primary-color)',
              fontWeight: 500,
              fontSize: '0.9rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem',
            }}
          >
            <span style={{ fontSize: '0.75em' }}>{advancedOpen ? '▼' : '▶'}</span>
            Advanced
          </button>

          {advancedOpen && (
            <div style={{ marginTop: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0' }}>
              <div className="form-group checkbox-group">
                <label>
                  <input
                    type="checkbox"
                    checked={lotteryEnabled}
                    onChange={(e) => setLotteryEnabled(e.target.checked)}
                    disabled={submitting}
                  />
                  Enable lottery for this show
                </label>
                <span className="field-hint">
                  During the lottery window, pass claims and DJ reservations are held as entries and
                  randomly drawn when the window closes.
                </span>
              </div>
              {lotteryEnabled && (
                <div className="form-group">
                  <label htmlFor="lotteryWindowHours">Lottery window (hours)</label>
                  <input
                    id="lotteryWindowHours"
                    type="number"
                    min="1"
                    max="168"
                    value={lotteryWindowHours}
                    onChange={(e) => setLotteryWindowHours(e.target.value)}
                    disabled={submitting}
                    style={{ width: '6rem' }}
                  />
                  <span className="field-hint">How many hours after publication the lottery window stays open (default: 24).</span>
                </div>
              )}

              <div className="form-group">
                <div className="label-with-help">
                  <label htmlFor="dj_preassign_prohibition_days">DJ Reservation Prohibition (days before close)</label>
                  <Tooltip text="Prevents DJs from reserving passes for shifts within this many days of the planned close date. If blank, there is no restriction." />
                </div>
                <input
                  type="number"
                  id="dj_preassign_prohibition_days"
                  value={djPreassignProhibitionDays}
                  onChange={(e) => setDjPreassignProhibitionDays(e.target.value)}
                  min={1}
                  disabled={submitting || !plannedCloseDate || !plannedCloseTime}
                  placeholder="e.g. 2"
                  style={{ width: '10rem' }}
                />
                <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                  {(!plannedCloseDate || !plannedCloseTime)
                    ? 'Requires a planned close date and time to be set.'
                    : 'DJs cannot reserve passes for a shift date within this many days of the planned close date. Leave blank for no restriction.'}
                </span>
              </div>

              <div className="form-group">
                <div className="label-with-help">
                  <label id="staff_pass_adjustment_label">Staff Pass Adjustment</label>
                  <Tooltip text="Every show gets the standard one staff pass per pass pair. Only change this when the venue or promoter gives us more or fewer than that. A new show starts with its promoter's default adjustment, when the promoter has one, or else its venue's. Both are set on the promoter's and venue's pages." />
                </div>
                <div
                  role="group"
                  aria-labelledby="staff_pass_adjustment_label"
                  style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
                >
                  <button
                    type="button"
                    className="btn-small btn-secondary"
                    aria-label="One fewer staff pass"
                    onClick={() => setStaffPassAdjustment(staffPassAdjustment - 1)}
                    disabled={submitting || totalStaffPasses === 0}
                  >
                    −
                  </button>
                  <output style={{ minWidth: '2rem', textAlign: 'center', fontWeight: staffPassAdjustment === 0 ? undefined : 'bold' }}>
                    {staffPassAdjustment > 0 ? `+${staffPassAdjustment}` : staffPassAdjustment < 0 ? `−${-staffPassAdjustment}` : '0'}
                  </output>
                  <button
                    type="button"
                    className="btn-small btn-secondary"
                    aria-label="One more staff pass"
                    onClick={() => setStaffPassAdjustment(staffPassAdjustment + 1)}
                    disabled={submitting || totalStaffPasses >= MAX_STAFF_PASSES}
                  >
                    +
                  </button>
                </div>
                <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                  {staffPassAdjustment === 0
                    ? `No adjustment: the standard ${numPassPairs} staff pass${numPassPairs === 1 ? '' : 'es'}, one per pass pair.`
                    : `${Math.abs(staffPassAdjustment)} ${staffPassAdjustment > 0 ? 'more' : 'fewer'} than the standard ${numPassPairs}: this show will have ${totalStaffPasses} staff pass${totalStaffPasses === 1 ? '' : 'es'}.`}
                  {totalStaffPasses === 0 && ' Staff won\'t be able to claim a pass or enter a lottery for this show.'}
                </span>
              </div>

              <div className="form-group">
                <div className="label-with-help">
                  <label htmlFor="staff_instructions">Staff Instructions</label>
                  <Tooltip text="Shown only to staff on the staff show page, never to DJs in the DJ view — e.g. where to pick up passes or who to ask for at the door. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
                </div>
                <textarea
                  id="staff_instructions"
                  value={staffInstructions}
                  onChange={(e) => setStaffInstructions(e.target.value)}
                  disabled={submitting}
                  rows={3}
                  maxLength={2000}
                  placeholder="Optional instructions only staff will see..."
                />
              </div>

              {canEnterWinners && (
                <EnteredWinnersSection
                  onAirRows={enteredOnAir}
                  staffRows={enteredStaff}
                  onOnAirRowsChange={setEnteredOnAir}
                  onStaffRowsChange={setEnteredStaff}
                  free={freeForWinners}
                  requiresEmail={guestListRules?.requires_email_address ?? false}
                  guestRequiresName={guestListRules?.staff_guest_requires_name ?? false}
                  existingPasses={isEditing ? showPasses : []}
                  error={errors.entered_winners ?? null}
                  disabled={submitting}
                />
              )}
            </div>
          )}
        </div>

        <div className="form-actions">
          {isEditing && (
            <button
              type="button"
              onClick={() => setShowDeleteConfirm(true)}
              className="btn-danger"
              disabled={submitting}
            >
              Delete Show
            </button>
          )}
          <button
            type="button"
            onClick={() => navigate('/promotions/shows')}
            className="btn-secondary"
            disabled={submitting}
          >
            Cancel
          </button>
          {isEditing ? (
            <button
              type="button"
              className="btn-primary"
              disabled={submitting}
              onClick={() => handleSave(false)}
            >
              {submitting ? 'Saving...' : 'Update Show'}
            </button>
          ) : (
            <>
              <button
                type="button"
                className="btn-secondary"
                disabled={submitting}
                onClick={() => handleSave(false)}
              >
                {submitting ? 'Saving...' : splitting ? 'Save 2 Drafts' : 'Save Draft'}
              </button>
              <button
                type="button"
                className="btn-primary"
                disabled={submitting}
                onClick={() => handleSave(true)}
              >
                {submitting ? 'Publishing...' : splitting ? 'Publish 2 Shows' : 'Publish Show'}
              </button>
            </>
          )}
        </div>
      </form>

      {showDeleteConfirm && (
        <DeleteConfirmModal
          eventName={eventNameSnapshot}
          passes={showPasses}
          onConfirm={handleDelete}
          onCancel={() => setShowDeleteConfirm(false)}
        />
      )}

      {tablerConflict && (
        <TablerReleaseModal
          tablers={tablerConflict.tablers}
          onCancel={() => setTablerConflict(null)}
          onConfirm={() => {
            const { publish } = tablerConflict;
            setTablerConflict(null);
            handleSave(publish, true, true);
          }}
        />
      )}

      {passAdjustment && (
        <PassAdjustmentModal
          eventName={eventName}
          adjustment={passAdjustment}
          onClose={() => {
            setPassAdjustment(null);
            navigate('/promotions/shows');
          }}
        />
      )}
    </div>
  );
};

export default ShowForm;
