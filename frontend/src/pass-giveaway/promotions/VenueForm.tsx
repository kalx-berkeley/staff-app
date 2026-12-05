import { useState, useEffect, useRef } from 'react';
import { venuesAPI, promotersAPI } from '../api';
import { Tooltip, DescriptionCheckFeedback, useDescriptionCheck } from '../components';
import type { VenueResponse, VenueCreate, VenueUpdate, AgeRestriction, MovieRating, PromoterResponse, VenueType, WheelchairAccessible } from '../types';
import { MOVIE_RATING_LABELS, VENUE_TYPE_LABELS, addressHasStateOrZip } from '../utils';
import type { APIError, ValidationError } from '../../common/types';
import { describeDayOffset } from './splitShow';
import EntityFormPage from './shared/EntityFormPage';
import GuestListRequirementsFields from './shared/GuestListRequirementsFields';
import BandTagReminderField from './shared/BandTagReminderField';
import PromotionsRepsField from './shared/PromotionsRepsField';
import ContactsField from './shared/ContactsField';
import {
  DEFAULT_GUEST_LIST_REQUIREMENTS,
  NEW_CONTACT_ROWS,
  contactRowsFrom,
  contactsToSave,
  venueReps,
  guestListRequirementsFrom,
  repsLockedNote,
} from './shared/formValues';

const venueLogoUrl = (id: number) => `/api/venues/${id}/logo`;
// The backend scales uploaded logos to fit within this size (venues.py _LOGO_MAX_PX).
const LOGO_MAX_WIDTH = 800;
const LOGO_MAX_HEIGHT = 400;
// The range the backend allows (schemas/venue.py DefaultStaffPassAdjustment)
const MIN_DEFAULT_STAFF_PASS_ADJUSTMENT = -5;
const MAX_DEFAULT_STAFF_PASS_ADJUSTMENT = 10;

interface VenueFormProps {
  venue: VenueResponse | null;
  onClose: () => void;
  onSuccess: () => void;
  onDelete?: () => void;
}

const VenueForm = ({ venue, onClose, onSuccess, onDelete }: VenueFormProps) => {
  const [name, setName] = useState('');
  const [address, setAddress] = useState('');
  const [showSourcingInstructions, setShowSourcingInstructions] = useState('');
  const [passCallInstructions, setPassCallInstructions] = useState('');
  const [winFrequencyDays, setWinFrequencyDays] = useState('');
  // The venue whose win frequency limit this one shares, if any
  const [parentVenueId, setParentVenueId] = useState<number | null>(null);
  const [allVenues, setAllVenues] = useState<VenueResponse[]>([]);
  const [defaultWheelchair, setDefaultWheelchair] = useState<'' | WheelchairAccessible>('');
  const [venueType, setVenueType] = useState<VenueType>('music');
  const [defaultAgeRestriction, setDefaultAgeRestriction] = useState<'' | AgeRestriction>('');
  const [defaultMovieRating, setDefaultMovieRating] = useState<'' | MovieRating>('');
  const [defaultNumPassPairs, setDefaultNumPassPairs] = useState('');
  const [defaultStaffPassAdjustment, setDefaultStaffPassAdjustment] = useState(0);
  const [guestList, setGuestList] = useState(DEFAULT_GUEST_LIST_REQUIREMENTS);
  const [expectsBandTags, setExpectsBandTags] = useState(true);
  const [defaultLotteryEnabled, setDefaultLotteryEnabled] = useState(false);
  const [defaultLotteryWindowHours, setDefaultLotteryWindowHours] = useState('24');
  const [defaultDjPreassignProhibitionDays, setDefaultDjPreassignProhibitionDays] = useState('');
  const [defaultCloseHoursBeforeShow, setDefaultCloseHoursBeforeShow] = useState('');
  // Rare: days from the on-air show to the staff show
  const [staffPassDayOffset, setStaffPassDayOffset] = useState('');
  const [rarelyUsedOpen, setRarelyUsedOpen] = useState(false);
  const defaultPairsNumber = Number(defaultNumPassPairs.trim());
  const defaultPairs =
    defaultNumPassPairs.trim() && Number.isInteger(defaultPairsNumber) && defaultPairsNumber >= 1 && defaultPairsNumber <= 5
      ? defaultPairsNumber
      : null;
  const defaultStaffPassAdjustmentHint = (() => {
    if (defaultStaffPassAdjustment === 0) {
      return 'No adjustment: new shows get the standard one staff pass per pass pair.';
    }
    const n = Math.abs(defaultStaffPassAdjustment);
    const moreOrFewer = defaultStaffPassAdjustment > 0 ? 'more' : 'fewer';
    const base = `New shows get ${n} staff pass${n === 1 ? '' : 'es'} ${moreOrFewer} than one per pass pair`;
    if (defaultPairs == null) return `${base}, but never fewer than 0.`;
    const total = Math.max(defaultPairs + defaultStaffPassAdjustment, 0);
    return `${base}: with the default ${defaultPairs} pass pair${defaultPairs === 1 ? '' : 's'}, that's ${total} staff pass${total === 1 ? '' : 'es'}.`;
  })();
  const staffPassDayOffsetNumber = Number(staffPassDayOffset.trim());
  const staffPassDayOffsetDescription =
    Number.isInteger(staffPassDayOffsetNumber) &&
    staffPassDayOffsetNumber !== 0 &&
    Math.abs(staffPassDayOffsetNumber) <= 30
      ? `Staff passes will be for the show ${describeDayOffset(staffPassDayOffsetNumber)} the on-air pass pairs' show.`
      : null;
  const [defaultOnAirDescription, setDefaultOnAirDescription] = useState('');
  const [defaultCallerSpecialInstructions, setDefaultCallerSpecialInstructions] = useState('');
  const [defaultStaffInstructions, setDefaultStaffInstructions] = useState('');
  const descriptionCheck = useDescriptionCheck();
  const [promoterId, setPromoterId] = useState<number | null>(null);
  const [showsHaveExternalPromoter, setShowsHaveExternalPromoter] = useState(false);
  const [promotersList, setPromotersList] = useState<PromoterResponse[]>([]);
  const [ownerEmails, setOwnerEmails] = useState<string[]>([]);
  const [contacts, setContacts] = useState(NEW_CONTACT_ROWS);
  const [contactsRestricted, setContactsRestricted] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [hasLogo, setHasLogo] = useState(false);
  const [showNameWithLogo, setShowNameWithLogo] = useState(false);
  const [logoPreview, setLogoPreview] = useState<string | null>(null);
  const [pendingLogoFile, setPendingLogoFile] = useState<File | null>(null);
  const [pendingLogoDelete, setPendingLogoDelete] = useState(false);
  const [logoKey, setLogoKey] = useState(0);
  const [logoSize, setLogoSize] = useState<{ width: number; height: number } | null>(null);
  const logoInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (venue) {
      setName(venue.name);
      setAddress(venue.address);
      setShowSourcingInstructions(venue.show_sourcing_instructions || '');
      setPassCallInstructions(venue.pass_call_instructions || '');
      setDefaultOnAirDescription(venue.default_on_air_description || '');
      setDefaultCallerSpecialInstructions(venue.default_caller_special_instructions || '');
      setDefaultStaffInstructions(venue.default_staff_instructions || '');
      setWinFrequencyDays(venue.win_frequency_days != null ? String(venue.win_frequency_days) : '');
      setParentVenueId(venue.parent_venue_id ?? null);
      setDefaultWheelchair(venue.default_wheelchair_accessible ?? '');
      setVenueType(venue.venue_type ?? 'music');
      setDefaultAgeRestriction((venue.default_age_restriction ?? '') as '' | AgeRestriction);
      setDefaultMovieRating(venue.default_movie_rating ?? '');
      setDefaultNumPassPairs(venue.default_num_pass_pairs != null ? String(venue.default_num_pass_pairs) : '');
      setDefaultStaffPassAdjustment(venue.default_staff_pass_adjustment ?? 0);
      setGuestList(guestListRequirementsFrom(venue));
      setExpectsBandTags(venue.expects_band_tags ?? true);
      setDefaultLotteryEnabled(venue.default_lottery_enabled ?? false);
      setDefaultLotteryWindowHours(String(venue.default_lottery_window_hours ?? 24));
      setDefaultDjPreassignProhibitionDays(
        venue.default_dj_preassign_prohibition_days != null
          ? String(venue.default_dj_preassign_prohibition_days)
          : ''
      );
      setDefaultCloseHoursBeforeShow(
        venue.default_close_hours_before_show != null
          ? String(venue.default_close_hours_before_show)
          : ''
      );
      setStaffPassDayOffset(venue.staff_pass_day_offset ? String(venue.staff_pass_day_offset) : '');
      setRarelyUsedOpen(!!venue.staff_pass_day_offset);
      setOwnerEmails(venue.owner_emails || []);
      setContacts(contactRowsFrom(venue.contacts));
      setContactsRestricted(venue.contacts_restricted ?? false);
      setPromoterId(venue.promoter_id ?? null);
      setShowsHaveExternalPromoter(venue.shows_have_external_promoter ?? false);
      setHasLogo(venue.has_logo);
      setShowNameWithLogo(venue.show_name_with_logo ?? false);
      setLogoPreview(null);
      setPendingLogoFile(null);
      setPendingLogoDelete(false);
      setLogoSize(null);
      setLogoKey((k) => k + 1);
    }
  }, [venue]);

  useEffect(() => {
    promotersAPI.list().then(setPromotersList).catch(() => {});
    venuesAPI.list().then(setAllVenues).catch(() => {});
  }, []);

  // A venue can share the limit of a venue that doesn't share another's
  const parentOptions = allVenues.filter((v) => !v.parent_venue_id && v.id !== venue?.id);
  const parentVenue = allVenues.find((v) => v.id === parentVenueId);
  const parentVenueName = parentVenue?.name ?? venue?.parent_venue_name ?? 'The other venue';
  const childVenues = venue?.children ?? [];

  const validateForm = (): boolean => {
    const newErrors: Record<string, string> = {};
    if (!name.trim()) newErrors.name = 'Venue name is required';
    if (!address.trim()) newErrors.address = 'Address is required';
    if (parentVenueId == null && winFrequencyDays.trim() && (isNaN(Number(winFrequencyDays)) || Number(winFrequencyDays) < 1)) {
      newErrors.winFrequencyDays = 'Must be a positive number';
    }
    if (defaultNumPassPairs.trim() && (isNaN(Number(defaultNumPassPairs)) || Number(defaultNumPassPairs) < 1 || Number(defaultNumPassPairs) > 5)) {
      newErrors.defaultNumPassPairs = 'Must be between 1 and 5';
    }
    if (
      staffPassDayOffset.trim() &&
      (!Number.isInteger(Number(staffPassDayOffset)) || Math.abs(Number(staffPassDayOffset)) > 30)
    ) {
      newErrors.staff_pass_day_offset = 'Must be a whole number of days between -30 and 30';
      setRarelyUsedOpen(true);
    }
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleLogoFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPendingLogoFile(file);
    setPendingLogoDelete(false);
    setLogoSize(null);
    const url = URL.createObjectURL(file);
    setLogoPreview(url);
  };

  const handleLogoRemove = () => {
    setPendingLogoFile(null);
    setLogoPreview(null);
    setPendingLogoDelete(true);
    setLogoSize(null);
    setLogoKey((k) => k + 1);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);
    if (!validateForm()) return;
    setSubmitting(true);

    // A venue sharing another's limit has no limit of its own
    const winDays =
      parentVenueId == null && winFrequencyDays.trim() ? Number(winFrequencyDays) : null;
    const sourcingInstructions = showSourcingInstructions.trim() || null;
    const instructions = passCallInstructions.trim() || null;
    const defaultWheelchairValue = defaultWheelchair || null;
    // Keep only the default that fits the venue type
    const isMovieTheater = venueType === 'movie_theater';
    const defaultAgeValue = isMovieTheater ? null : defaultAgeRestriction || null;
    const defaultMovieRatingValue = isMovieTheater ? defaultMovieRating || null : null;
    const defaultNumPassPairsValue = defaultNumPassPairs.trim() ? Number(defaultNumPassPairs) : null;
    const defaultDjPreassignProhibitionDaysValue = defaultDjPreassignProhibitionDays.trim()
      ? Number(defaultDjPreassignProhibitionDays)
      : null;
    const defaultCloseHoursBeforeShowValue = defaultCloseHoursBeforeShow.trim()
      ? Number(defaultCloseHoursBeforeShow)
      : null;
    // 0 is the same night, the same as no offset
    const staffPassDayOffsetValue = Number(staffPassDayOffset.trim()) || null;

    try {
      let savedVenue: VenueResponse;
      if (venue) {
        const updateData: VenueUpdate = {
          name: name.trim(),
          address: address.trim(),
          show_sourcing_instructions: sourcingInstructions,
          pass_call_instructions: instructions,
          win_frequency_days: winDays,
          parent_venue_id: parentVenueId,
          venue_type: venueType,
          default_wheelchair_accessible: defaultWheelchairValue,
          default_age_restriction: defaultAgeValue,
          default_movie_rating: defaultMovieRatingValue,
          default_num_pass_pairs: defaultNumPassPairsValue,
          default_staff_pass_adjustment: defaultStaffPassAdjustment,
          ...guestList,
          expects_band_tags: expectsBandTags,
          default_lottery_enabled: defaultLotteryEnabled,
          default_lottery_window_hours: defaultLotteryEnabled ? (parseInt(defaultLotteryWindowHours) || 24) : 24,
          default_dj_preassign_prohibition_days: defaultDjPreassignProhibitionDaysValue,
          default_close_hours_before_show: defaultCloseHoursBeforeShowValue,
          staff_pass_day_offset: staffPassDayOffsetValue,
          default_on_air_description: defaultOnAirDescription.trim() || null,
          default_caller_special_instructions: defaultCallerSpecialInstructions.trim() || null,
          default_staff_instructions: defaultStaffInstructions.trim() || null,
          promoter_id: promoterId,
          shows_have_external_promoter: showsHaveExternalPromoter,
          show_name_with_logo: showNameWithLogo,
          owner_emails: ownerEmails,
          contacts_restricted: contactsRestricted,
          // Hidden contacts came back empty; leave the saved ones alone
          ...(venue.contacts_hidden ? {} : { contacts: contactsToSave(contacts) }),
        };
        savedVenue = await venuesAPI.update(venue.id, updateData);
      } else {
        const createData: VenueCreate = {
          name: name.trim(),
          address: address.trim(),
          show_sourcing_instructions: sourcingInstructions,
          pass_call_instructions: instructions,
          win_frequency_days: winDays,
          parent_venue_id: parentVenueId,
          venue_type: venueType,
          default_wheelchair_accessible: defaultWheelchairValue,
          default_age_restriction: defaultAgeValue,
          default_movie_rating: defaultMovieRatingValue,
          default_num_pass_pairs: defaultNumPassPairsValue,
          default_staff_pass_adjustment: defaultStaffPassAdjustment,
          ...guestList,
          expects_band_tags: expectsBandTags,
          default_lottery_enabled: defaultLotteryEnabled,
          default_lottery_window_hours: defaultLotteryEnabled ? (parseInt(defaultLotteryWindowHours) || 24) : 24,
          default_dj_preassign_prohibition_days: defaultDjPreassignProhibitionDaysValue,
          default_close_hours_before_show: defaultCloseHoursBeforeShowValue,
          staff_pass_day_offset: staffPassDayOffsetValue,
          default_on_air_description: defaultOnAirDescription.trim() || null,
          default_caller_special_instructions: defaultCallerSpecialInstructions.trim() || null,
          default_staff_instructions: defaultStaffInstructions.trim() || null,
          promoter_id: promoterId,
          shows_have_external_promoter: showsHaveExternalPromoter,
          owner_emails: ownerEmails,
          contacts_restricted: contactsRestricted,
          contacts: contactsToSave(contacts),
        };
        savedVenue = await venuesAPI.create(createData);
      }

      if (pendingLogoFile) {
        await venuesAPI.uploadLogo(savedVenue.id, pendingLogoFile);
      } else if (pendingLogoDelete && (venue?.has_logo)) {
        await venuesAPI.deleteLogo(savedVenue.id);
      }

      onSuccess();
    } catch (err) {
      const error = err as APIError;
      if (typeof error.detail === 'string') {
        setApiError(error.detail);
      } else if (Array.isArray(error.detail)) {
        const fieldErrors: Record<string, string> = {};
        error.detail.forEach((validationError: ValidationError) => {
          const field = validationError.loc[validationError.loc.length - 1];
          fieldErrors[field.toString()] = validationError.msg;
        });
        setErrors(fieldErrors);
      } else {
        setApiError('Failed to save venue');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <EntityFormPage
      noun="Venue"
      savedName={venue?.name ?? null}
      apiError={apiError}
      submitting={submitting}
      onSubmit={handleSubmit}
      onCancel={onClose}
      onDelete={
        venue
          ? async () => {
              await venuesAPI.delete(venue.id);
              onDelete?.();
            }
          : undefined
      }
      deleteNote={
        <p className="field-hint">
          Note: venues with published shows must have those shows closed before deletion.
        </p>
      }
    >
          <div className="form-group">
            <label htmlFor="venue-name">
              Venue Name <span className="required">*</span>
            </label>
            <input
              type="text"
              id="venue-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={errors.name ? 'input-error' : ''}
              disabled={submitting}
            />
            {errors.name && <span className="field-error">{errors.name}</span>}
          </div>

          <div className="form-group">
            <label htmlFor="venue-address">
              Address <span className="required">*</span>
            </label>
            <textarea
              id="venue-address"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className={errors.address ? 'input-error' : ''}
              disabled={submitting}
              rows={2}
            />
            {errors.address && <span className="field-error">{errors.address}</span>}
            {addressHasStateOrZip(address) && (
              <span className="field-warning">
                This address appears to include the state (such as &ldquo;CA&rdquo;) or a zip code.
                Please remove these — the DJ reads this address on air and the state and zip code aren&apos;t needed.
              </span>
            )}
          </div>

          <div className="form-group">
            <label htmlFor="venue-type">
              Venue Type <span className="required">*</span>
            </label>
            <select
              id="venue-type"
              value={venueType}
              onChange={(e) => setVenueType(e.target.value as VenueType)}
              disabled={submitting}
            >
              {(Object.keys(VENUE_TYPE_LABELS) as VenueType[]).map((type) => (
                <option key={type} value={type}>{VENUE_TYPE_LABELS[type]}</option>
              ))}
            </select>
            <span className="field-hint">
              Shows at a movie theater have a movie rating instead of an age restriction.
            </span>
          </div>

          {venueType === 'music' && (
            <BandTagReminderField
              id="venue-expects-band-tags"
              label="Shows here don't typically have taggable bands or artists"
              expectsBandTags={expectsBandTags}
              onChange={setExpectsBandTags}
              disabled={submitting}
            />
          )}

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-sourcing-instructions">Venue Show Sourcing Instructions</label>
              <Tooltip text="How the KALX promotions rep decides which of this venue's shows KALX will promote. For example, we may be free to pick any shows we like, or the venue may email the rep a month ahead with the shows they want promoted. Include when to check, where to look and who to ask." />
            </div>
            <textarea
              id="venue-sourcing-instructions"
              value={showSourcingInstructions}
              onChange={(e) => setShowSourcingInstructions(e.target.value)}
              disabled={submitting}
              rows={3}
              placeholder="e.g. We can pick any shows we want, or the venue emails us a month ahead with the shows to promote..."
            />
          </div>

          <div className="form-group">
            <div className="label-with-help">
            <label htmlFor="venue-pass-instructions">Venue Call-In Instructions</label>
            <Tooltip text="Notes for promotions staff on how to call in the guest list to this venue. Shown on the promotions page for a show at this venue once the giveaway closes." />
          </div>
            <textarea
              id="venue-pass-instructions"
              value={passCallInstructions}
              onChange={(e) => setPassCallInstructions(e.target.value)}
              disabled={submitting}
              rows={3}
              placeholder="How to call in the guest list to this venue..."
            />
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-win-limit-parent">Shares a win frequency limit with</label>
              <Tooltip text="For venues owned by the same company, which don't want the same listener winning at one of their venues and then another. Choose the venue whose Win Frequency Limit this venue shares: a caller's earlier on-air wins at either venue, or at any other venue sharing that limit, count against it. This venue then has no limit of its own." />
            </div>
            <select
              id="venue-win-limit-parent"
              value={parentVenueId ?? ''}
              onChange={(e) => setParentVenueId(e.target.value ? Number(e.target.value) : null)}
              disabled={submitting || childVenues.length > 0}
            >
              <option value="">None</option>
              {parentOptions.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
              {parentVenueId != null && !parentOptions.some((v) => v.id === parentVenueId) && (
                <option value={parentVenueId}>{parentVenueName}</option>
              )}
            </select>
            {childVenues.length > 0 && (
              <span className="field-hint">
                Other venues share this venue&apos;s limit, so it can&apos;t share another
                venue&apos;s.
              </span>
            )}
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-win-frequency">Win Frequency Limit (days)</label>
              <Tooltip text="Stops the same listener from winning on-air passes to this venue too often. When a DJ records a winner, the caller's phone number is checked against earlier on-air winners at this venue and any venues sharing its limit. If their last win was for a show fewer than this many days from this show's date, the DJ sees a warning with the earlier show, its venue and its date. The DJ can still override the warning and give the passes away, and each override is recorded in the audit log. The days count between show dates, not the days the passes were won. Staff passes don't count. A show whose promoter has its own Win Frequency Limit uses the promoter's number of days instead. Leave blank for no limit." />
            </div>
            {parentVenueId != null ? (
              <p className="field-hint" id="venue-win-frequency">
                {parentVenue?.win_frequency_days
                  ? `Uses ${parentVenueName}'s limit: ${parentVenue.win_frequency_days} days`
                  : `${parentVenueName} has no win frequency limit`}
              </p>
            ) : (
              <>
                <input
                  type="number"
                  id="venue-win-frequency"
                  value={winFrequencyDays}
                  onChange={(e) => setWinFrequencyDays(e.target.value)}
                  className={errors.winFrequencyDays ? 'input-error' : ''}
                  disabled={submitting}
                  min="1"
                  placeholder="e.g. 30 (leave blank for no limit)"
                />
                {errors.winFrequencyDays && (
                  <span className="field-error">{errors.winFrequencyDays}</span>
                )}
                <span className="field-hint">
                  Minimum days between wins for the same phone number at this venue.
                </span>
              </>
            )}
            {childVenues.length > 0 && (
              <p className="field-hint">
                Also applies to:{' '}
                {childVenues.map((c, i) => (
                  <span key={c.id}>
                    {i > 0 && ', '}
                    <a href={`/pass-giveaway/promotions/venues/${c.id}/edit`}>{c.name}</a>
                  </span>
                ))}
              </p>
            )}
          </div>

          <fieldset className="form-fieldset show-defaults-fieldset">
            <legend>New Show Defaults</legend>
            <p className="field-hint">
              These fill in the show form when someone creates a new show at this venue. When the
              new show has a promoter, the defaults set on the promoter&apos;s page replace these.
              They can still be changed on each show. Changing them here doesn&apos;t change shows
              that already exist.
            </p>

          <div className="form-group">
            <label htmlFor="venue-promoter">Default Promoter</label>
            <select
              id="venue-promoter"
              value={promoterId ?? ''}
              onChange={(e) => setPromoterId(e.target.value ? Number(e.target.value) : null)}
              disabled={submitting}
            >
              <option value="">Venue is its own promoter</option>
              {promotersList.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <span className="field-hint">
              New shows at this venue start with this promoter. A show with a promoter belongs to
              that promoter's KALX promotions reps, who get its guest list, and uses the promoter's
              guest list requirements rather than this venue's.
            </span>
          </div>

          <div className="form-group form-group-checkbox">
            <label>
              <input
                type="checkbox"
                checked={showsHaveExternalPromoter}
                onChange={(e) => setShowsHaveExternalPromoter(e.target.checked)}
                disabled={submitting}
              />
              {' '}Shows at this venue can have a promoter different from the venue
            </label>
            <span className="field-hint">
              When checked, a promoter selection field appears in the new show form whenever this
              venue is selected, allowing individual shows to be assigned a different promoter.
            </span>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="venue-default-wheelchair">Default Wheelchair Accessible</label>
              <select
                id="venue-default-wheelchair"
                value={defaultWheelchair}
                onChange={(e) => setDefaultWheelchair(e.target.value as '' | WheelchairAccessible)}
                disabled={submitting}
              >
                <option value="">No default</option>
                <option value="yes">Yes</option>
                <option value="no">No</option>
                <option value="unknown">Unknown</option>
              </select>
            </div>

            {venueType === 'movie_theater' ? (
              <div className="form-group">
                <label htmlFor="venue-default-movie-rating">Default Movie Rating</label>
                <select
                  id="venue-default-movie-rating"
                  value={defaultMovieRating}
                  onChange={(e) => setDefaultMovieRating(e.target.value as '' | MovieRating)}
                  disabled={submitting}
                >
                  <option value="">No default</option>
                  {(Object.keys(MOVIE_RATING_LABELS) as MovieRating[]).map((rating) => (
                    <option key={rating} value={rating}>{MOVIE_RATING_LABELS[rating]}</option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="form-group">
                <label htmlFor="venue-default-age">Default Age Restriction</label>
                <select
                  id="venue-default-age"
                  value={defaultAgeRestriction}
                  onChange={(e) => setDefaultAgeRestriction(e.target.value as '' | AgeRestriction)}
                  disabled={submitting}
                >
                  <option value="">No default</option>
                  <option value="all_ages">All Ages</option>
                  <option value="18+">18+</option>
                  <option value="21+">21+</option>
                </select>
              </div>
            )}

            <div className="form-group">
              <div className="label-with-help">
                <label htmlFor="venue-default-num-pass-pairs">Default On-Air Pass Pairs</label>
                <Tooltip text="How many on-air pass pairs a new show at this venue starts with. Each pair admits 2 people. A new show also gets one individual staff pass for each on-air pass pair, so this sets the number of staff passes too. Each staff pass admits 1 person." />
              </div>
              <input
                type="number"
                id="venue-default-num-pass-pairs"
                value={defaultNumPassPairs}
                onChange={(e) => setDefaultNumPassPairs(e.target.value)}
                className={errors.defaultNumPassPairs ? 'input-error' : ''}
                disabled={submitting}
                min="1"
                max="5"
                placeholder="e.g. 2 (leave blank for no default)"
              />
              {errors.defaultNumPassPairs && (
                <span className="field-error">{errors.defaultNumPassPairs}</span>
              )}
              <span className="field-hint">
                Default number of on-air pass pairs pre-filled when creating a new show at this venue (1–5).
              </span>
            </div>
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label id="venue-default-staff-pass-adjustment-label">Default Staff Pass Adjustment</label>
              <Tooltip text="Every show gets the standard one staff pass per on-air pass pair. Only change this when the venue always gives us more or fewer staff passes than that. New shows at this venue start with this Staff Pass Adjustment, and it can still be changed on each show." />
            </div>
            <div
              role="group"
              aria-labelledby="venue-default-staff-pass-adjustment-label"
              style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
            >
              <button
                type="button"
                className="btn-small btn-secondary"
                aria-label="One fewer default staff pass"
                onClick={() => setDefaultStaffPassAdjustment(defaultStaffPassAdjustment - 1)}
                disabled={submitting || defaultStaffPassAdjustment <= MIN_DEFAULT_STAFF_PASS_ADJUSTMENT}
              >
                −
              </button>
              <output
                style={{
                  minWidth: '2rem',
                  textAlign: 'center',
                  fontWeight: defaultStaffPassAdjustment === 0 ? undefined : 'bold',
                }}
              >
                {defaultStaffPassAdjustment > 0
                  ? `+${defaultStaffPassAdjustment}`
                  : defaultStaffPassAdjustment < 0
                    ? `−${-defaultStaffPassAdjustment}`
                    : '0'}
              </output>
              <button
                type="button"
                className="btn-small btn-secondary"
                aria-label="One more default staff pass"
                onClick={() => setDefaultStaffPassAdjustment(defaultStaffPassAdjustment + 1)}
                disabled={submitting || defaultStaffPassAdjustment >= MAX_DEFAULT_STAFF_PASS_ADJUSTMENT}
              >
                +
              </button>
            </div>
            <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
              {defaultStaffPassAdjustmentHint}
            </span>
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-default-on-air-description">Default On-Air Description</label>
              <Tooltip text="Pre-filled as the On-Air Description when creating a new show at this venue. Shown to DJs on the show detail page while they are on-air. Describe the show in a factual, value-neutral way. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
            </div>
            <textarea
              id="venue-default-on-air-description"
              value={defaultOnAirDescription}
              onChange={(e) => setDefaultOnAirDescription(e.target.value)}
              onBlur={() => descriptionCheck.check(defaultOnAirDescription)}
              disabled={submitting}
              rows={3}
              placeholder="Optional on-air description of the show..."
            />
            <DescriptionCheckFeedback check={descriptionCheck} savedItem="venue" />
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-default-caller-instructions">Default Caller Special Instructions</label>
              <Tooltip text="Pre-filled as the Caller Special Instructions when creating a new show at this venue. Shown to DJs on the give away page when recording a winner — e.g. age requirements, ID at door, or venue parking info. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
            </div>
            <textarea
              id="venue-default-caller-instructions"
              value={defaultCallerSpecialInstructions}
              onChange={(e) => setDefaultCallerSpecialInstructions(e.target.value)}
              disabled={submitting}
              rows={3}
              placeholder="Optional instructions for DJs when recording the winner..."
            />
          </div>

          <div className="form-group">
            <div className="label-with-help">
              <label htmlFor="venue-default-staff-instructions">Default Staff Instructions</label>
              <Tooltip text="Pre-filled as the Staff Instructions when creating a new show at this venue. Shown only to staff on the staff show page, never to DJs in the DJ view — e.g. where to pick up passes or who to ask for at the door. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
            </div>
            <textarea
              id="venue-default-staff-instructions"
              value={defaultStaffInstructions}
              onChange={(e) => setDefaultStaffInstructions(e.target.value)}
              disabled={submitting}
              rows={3}
              maxLength={2000}
              placeholder="Optional instructions only staff will see..."
            />
          </div>

          <div className="form-section">
            <h4>Lottery</h4>
            <p className="field-hint">
              When enabled, new shows at this venue will use a lottery window during which staff
              and DJ entries are held and randomly drawn instead of first-come first-served.
            </p>
            <div className="form-group form-group-checkbox">
              <label>
                <input
                  type="checkbox"
                  checked={defaultLotteryEnabled}
                  onChange={(e) => setDefaultLotteryEnabled(e.target.checked)}
                  disabled={submitting}
                />
                {' '}Enable lottery for new shows by default
              </label>
            </div>
            {defaultLotteryEnabled && (
              <div className="form-group">
                <label htmlFor="defaultLotteryWindowHours">Default lottery window (hours)</label>
                <input
                  id="defaultLotteryWindowHours"
                  type="number"
                  min="1"
                  max="168"
                  value={defaultLotteryWindowHours}
                  onChange={(e) => setDefaultLotteryWindowHours(e.target.value)}
                  disabled={submitting}
                  style={{ width: '6rem' }}
                />
                <span className="field-hint">
                  How many hours after publication the lottery window stays open (default: 24).
                </span>
              </div>
            )}
          </div>

          <div className="form-section">
            <h4>DJ Self-Assignment Restriction</h4>
            <p className="field-hint">
              Prevents DJs from reserving passes for shifts that are too close to the planned close
              date — ensuring there is enough time for another DJ to succeed if they fail.
            </p>
            <div className="form-group">
              <label htmlFor="venue-dj-preassign-prohibition-days">
                Default prohibition window (days before close date)
              </label>
              <input
                type="number"
                id="venue-dj-preassign-prohibition-days"
                value={defaultDjPreassignProhibitionDays}
                onChange={(e) => setDefaultDjPreassignProhibitionDays(e.target.value)}
                disabled={submitting}
                min="1"
                placeholder="e.g. 2 (leave blank for no restriction)"
              />
              <span className="field-hint">
                When set, DJs cannot reserve passes for shifts within this many days of the
                show's planned close date. Leave blank for no restriction.
              </span>
            </div>
          </div>

          <div className="form-section">
            <h4>Planned Close</h4>
            <p className="field-hint">
              When set, new shows at this venue will have their planned close date and time
              automatically pre-filled when the show date and time are entered.
            </p>
            <div className="form-group">
              <label htmlFor="venue-default-close-hours-before-show">
                Hours before show date/time
              </label>
              <input
                type="number"
                id="venue-default-close-hours-before-show"
                value={defaultCloseHoursBeforeShow}
                onChange={(e) => setDefaultCloseHoursBeforeShow(e.target.value)}
                disabled={submitting}
                min="1"
                placeholder="e.g. 48 (leave blank for no default)"
              />
              <span className="field-hint">
                The planned close date/time will be pre-filled this many hours before the show
                when creating a new show. Leave blank for no default.
              </span>
            </div>
          </div>

          <div className="form-section">
            <details
              open={rarelyUsedOpen}
              onToggle={(e) => setRarelyUsedOpen(e.currentTarget.open)}
            >
              <summary style={{ cursor: 'pointer', fontWeight: 500 }}>
                Rarely used: staff passes for a different date
              </summary>
              <p className="field-hint" style={{ marginTop: '0.5rem' }}>
                <strong>Leave this blank for almost every venue.</strong> Most venues give us the
                staff passes for the same show as the on-air pass pairs. Only fill it in for a venue
                that always gives staff passes for a different night, for example pass pairs for
                Friday's show and staff passes for Saturday's.
              </p>
              <div className="form-group">
                <label htmlFor="venue-staff-pass-day-offset">
                  Staff show's date, in days after the on-air show
                </label>
                <input
                  type="number"
                  id="venue-staff-pass-day-offset"
                  value={staffPassDayOffset}
                  onChange={(e) => setStaffPassDayOffset(e.target.value)}
                  disabled={submitting}
                  min="-30"
                  max="30"
                  step="1"
                  placeholder="Leave blank"
                  className={errors.staff_pass_day_offset ? 'input-error' : ''}
                  style={{ maxWidth: '10rem' }}
                />
                {errors.staff_pass_day_offset && (
                  <span className="field-error">{errors.staff_pass_day_offset}</span>
                )}
                {staffPassDayOffsetDescription && (
                  <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                    <strong>{staffPassDayOffsetDescription}</strong>
                  </span>
                )}
                <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
                  Enter 1 if the staff passes are for the night after the on-air pass pairs' show
                  (pairs Friday, staff passes Saturday), or -1 if they're for the night before
                  (staff passes Friday, pairs Saturday). Each new single-day show at this venue is
                  then created as two shows: an on-air show with the pass pairs on the date you
                  enter, and a staff show with the staff passes on the other date. The show form
                  shows both dates before you save, and you can change the staff show's date there.
                </span>
              </div>
            </details>
          </div>
          </fieldset>

          <GuestListRequirementsFields
            idPrefix="venue"
            intro={
              <>
                These settings control what information appears in the guest list when a show at this
                venue closes, unless the show has a promoter, whose own settings apply instead.
                They're all optional. Leave every box unchecked if the venue doesn't need any of them.
              </>
            }
            value={guestList}
            onChange={setGuestList}
            disabled={submitting}
          />

          <div className="form-section">
            <div className="label-with-help">
              <h4>Venue Logo</h4>
              <Tooltip text="The logo is displayed on the DJ show page in place of the venue name, unless you choose to show the name too. Use a PNG with a transparent background for best results." />
            </div>
            <p className="field-hint">
              Recommended: PNG with transparent background, landscape orientation (e.g. 400×200 px).
              Max file size: 5 MB. The image will be scaled to fit within {LOGO_MAX_WIDTH}×{LOGO_MAX_HEIGHT} px.
            </p>

            {(logoPreview || (!pendingLogoDelete && hasLogo)) && (
              <div className="venue-logo-preview">
                <img
                  src={logoPreview ?? (venue ? `${venueLogoUrl(venue.id)}?v=${logoKey}` : '')}
                  alt="Venue logo preview"
                  className="venue-logo-img"
                  onLoad={(e) =>
                    setLogoSize({
                      width: e.currentTarget.naturalWidth,
                      height: e.currentTarget.naturalHeight,
                    })
                  }
                />
                {logoSize && (
                  <span className="field-hint" data-testid="venue-logo-size">
                    {logoSize.width}×{logoSize.height} px
                    {logoPreview && (logoSize.width > LOGO_MAX_WIDTH || logoSize.height > LOGO_MAX_HEIGHT) &&
                      ` (will be scaled down to fit ${LOGO_MAX_WIDTH}×${LOGO_MAX_HEIGHT} px)`}
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleLogoRemove}
                  className="btn-danger btn-small"
                  disabled={submitting}
                >
                  Remove Logo
                </button>
              </div>
            )}

            {!logoPreview && (pendingLogoDelete || !hasLogo) && (
              <p className="field-hint">No logo uploaded.</p>
            )}

            <input
              key={logoKey}
              ref={logoInputRef}
              type="file"
              accept="image/png,image/jpeg,image/gif,image/webp"
              onChange={handleLogoFileChange}
              disabled={submitting}
              style={{ marginTop: '0.5rem' }}
            />

            {(logoPreview || (!pendingLogoDelete && hasLogo)) && (
              <div className="form-group form-group-checkbox" style={{ marginTop: '0.5rem' }}>
                <label>
                  <input
                    type="checkbox"
                    checked={showNameWithLogo}
                    onChange={(e) => setShowNameWithLogo(e.target.checked)}
                    disabled={submitting}
                  />
                  {' '}Show the venue name on the DJ show page as well as the logo
                </label>
              </div>
            )}
          </div>

          <PromotionsRepsField
            hint="Promotions staff with access to manage this venue. Type a name or email address."
            ownerEmails={ownerEmails}
            onChange={setOwnerEmails}
            disabled={submitting}
            lockedNote={repsLockedNote('venue', venue)}
          />

          <ContactsField
            noun="venue"
            title="Venue Contacts"
            hint="Contact people at this venue (for reference)."
            reps={venue ? venueReps(venue) : []}
            contacts={contacts}
            onChange={setContacts}
            restricted={contactsRestricted}
            onRestrictedChange={setContactsRestricted}
            hidden={!!venue?.contacts_hidden}
            disabled={submitting}
          />
    </EntityFormPage>
  );
};

export default VenueForm;
